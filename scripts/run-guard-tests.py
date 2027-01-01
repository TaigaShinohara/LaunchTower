#!/usr/bin/env python3
"""Run agent-os/hooks/launchtower-guard-test.sh in pieces at the same time. Nothing is left out.

The suite is one long script that runs about 4,500 cases one after another. This reads it as shell statements, cuts it
only where no later line needs a variable that an earlier line filled in, and runs the pieces side by side. Each piece
starts with the functions and constants that come before it in the file. The suite itself is not changed, and
`bash agent-os/hooks/launchtower-guard-test.sh` still runs all of it in order.

    python3 scripts/run-guard-tests.py                 every case, one piece per processor
    python3 scripts/run-guard-tests.py --shard 2/3     the second of three machines
    python3 scripts/run-guard-tests.py --list          the pieces, without running them

Cases that measure time run at the end, alone, so that a busy machine does not fail them.
"""
import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SUITE = Path(__file__).resolve().parent.parent / "agent-os/hooks/launchtower-guard-test.sh"
NAME = r"[A-Za-z_][A-Za-z0-9_]*"
FUNCTION = re.compile(rf"\s*({NAME})\s*\(\)\s*[{{(]")
SETS = re.compile(rf"(?:^|[;\n{{]|\*\)|\b(?:do|then|else)\b)[ \t]*({NAME})\+?=")
USES = re.compile(rf"\$\{{?[#!]?({NAME})")
COMPOUND = re.compile(r"\s*(?:if|while|until|case|\(|\[|!)")
SUMMARY = re.compile(r"^launchtower-guard-test: (\d+) passed, (\d+) failed$", re.M)
# Bash says this when a piece misses something from an earlier one. The piece is then wrong, whatever its cases say.
BROKEN = re.compile(r"^.*piece-\d+\.sh: line \d+: (?:.*unbound variable|.*syntax error.*|(.+): command not found)$", re.M)
# One bash process decides where each statement ends, so 14,000 lines take a few seconds. A line that ends in a backslash
# runs into the closing brace, so the statement stays open.
SPLITTER = r'''
chunk=""; n=0; wait=$1
while IFS= read -r line || [ -n "$line" ]; do
  n=$((n+1)); chunk="$chunk$line"$'\n'
  echo "at $n"
  [ "$n" -gt "$wait" ] || continue
  if eval "__probe() {
:
$chunk}" 2>/dev/null; then echo "end $n"; chunk=""; fi
done
'''


class Statement:
    def __init__(self, first, last, text):
        self.first, self.last, self.text = first, last, text
        code = "\n".join(line for line in text.split("\n") if not line.lstrip().startswith("#"))
        self.code = code.strip()
        found = FUNCTION.match(code)
        self.function = found.group(1) if found else None


def statements(source):
    lines = source.splitlines(keepends=True)
    out, start, wait = [], 0, 0
    while start < len(lines):
        # Bash quits on some half-read command substitutions. Then it is started again, and that line is not tried alone.
        done = subprocess.run(["bash", "-c", SPLITTER, "split", str(wait)], input="".join(lines[start:]),
                              capture_output=True, text=True)
        marks = [line.split() for line in done.stdout.splitlines()]
        base = start
        for end in (base + int(number) for word, number in marks if word == "end"):
            out.append(Statement(start + 1, end, "".join(lines[start:end]).rstrip("\n")))
            start = end
        reached = base + int(marks[-1][1])
        if start < len(lines) <= reached:
            raise ValueError(f"the statement that begins on line {start + 1} has no end")
        wait = reached - start
    return out


def visible(code):
    """The code at the same length, with a space for every character the shell would not expand: text in single quotes,
    escaped characters, comments and the body of a here-document with a quoted end word."""
    out, stack, docs = list(code), [""], []
    i, size = 0, len(code)

    def blank(start, end):
        out[start:end] = [c if c == "\n" else " " for c in out[start:end]]

    while i < size:
        char, mode = code[i], stack[-1]
        if char == "\\":
            blank(i, min(i + 2, size))
            i += 2
        elif code.startswith("$(", i):
            stack.append(")")
            i += 2
        elif char == '"':
            stack.pop() if mode == '"' else stack.append('"')
            i += 1
        elif mode == '"':
            i += 1
        elif char == "'":
            end = code.find("'", i + 1)
            if code[i - 1:i] == "$":
                end = i + 1
                while end < size and code[end] != "'":
                    end += 2 if code[end] == "\\" else 1
            end = size if end < 0 else end
            blank(i + 1, end)
            i = end + 1
        elif char == "(" or char == ")" and mode == ")":
            stack.append(")") if char == "(" else stack.pop()
            i += 1
        elif char == "#" and (i == 0 or code[i - 1] in " \t\n;("):
            end = code.find("\n", i)
            end = size if end < 0 else end
            blank(i, end)
            i = end
        elif code.startswith("<<<", i):
            i += 3
        elif code.startswith("<<", i):
            word = re.match(r"""<<-?\s*(["']?)([\w.]+)\1""", code[i:])
            if word:
                docs.append((word.group(2), bool(word.group(1))))
            i += word.end() if word else 2
        elif char == "\n" and docs:
            i += 1
            for end_word, quoted in docs:
                end = re.compile(rf"^\t*{re.escape(end_word)}$", re.M).search(code, i)
                stop = end.end() if end else size
                if quoted:
                    blank(i, stop)
                i = stop
            docs = []
        else:
            i += 1
    return "".join(out)


def word_end(code, i):
    """Where the shell word that begins at i ends. The code has been through visible()."""
    stack = []
    while i < len(code):
        char = code[i]
        if code.startswith("$(", i):
            stack.append(")")
            i += 1
        elif char == '"':
            stack.pop() if stack[-1:] == ['"'] else stack.append('"')
        elif char == "'" and stack[-1:] != ['"']:
            i = code.find("'", i + 1) if "'" in code[i + 1:] else len(code)
        elif char == "(" and stack[-1:] == [")"]:
            stack.append(")")
        elif char == ")" and stack[-1:] == [")"]:
            stack.pop()
        elif not stack and char in " \t\n;&|)":
            break
        i += 1
    return i


def assignments(code):
    """(where the value ends, name, first in a loop) for each assignment that lasts. PATH="$x" bash sets PATH for that one command only."""
    for match in SETS.finditer(code):
        end = word_end(code, match.end())
        rest = end
        while True:
            more = re.match(rf"[ \t]+{NAME}\+?=", code[rest:])
            if not more:
                break
            rest = word_end(code, rest + more.end())
        if re.match(r"[ \t]*(?:[;\n&|)}]|$)", code[rest:]):
            # The body of a loop sets its names before it reads them, also inside an if.
            yield end, match.group(1), match.group(0).startswith("do")
            at = end
            while at < rest:
                more = re.match(rf"[ \t]+({NAME})\+?=", code[at:])
                at = word_end(code, at + more.end())
                yield at, more.group(1), False


def scan(code, functions, seen=()):
    """(names read before they are set, names set for certain, every name set) for one statement or function body."""
    code = visible(code)
    # A name counts as set where its value ends: D="$D/x" still reads the earlier D.
    events = [(end, 1, "fix" if loop else "set", name) for end, name, loop in assignments(code)]
    # T0=$SECONDS starts a clock. It does not read one that an earlier line set to 0.
    events += [(m.start(1), 0, "use", m.group(1)) for m in USES.finditer(code)
               if not (m.group(1) == "SECONDS" and code[:m.start()].endswith("="))]
    # Arithmetic reads a name without a dollar sign: $((SECONDS-T0)).
    for match in re.finditer(r"\(\(([^()\n]*)\)\)", code):
        events += [(match.start(1) + m.start(), 0, "use", m.group(0)) for m in re.finditer(rf"(?<![\w$]){NAME}", match.group(1))
                   if m.group(0) != "SECONDS"]
    for match in re.finditer(rf"(?<![$\w{{/.-])({NAME})(?![\w=/.-])", code):
        if match.group(1) in functions and match.group(1) not in seen:
            events.append((match.start(1), 0, "call", match.group(1)))
    for match in re.finditer(rf"\bfor[ \t]+({NAME})[ \t]+in\b", code):
        events.append((match.start(1), 1, "fix", match.group(1)))
    local = set()
    for match in re.finditer(r"\blocal[ \t]+([^;\n]*)", code):
        local.update(re.findall(rf"(?:^|[ \t])({NAME})(?==|[ \t]|$)", match.group(1)))
    certain = not COMPOUND.match(code)
    used, fixed, changed = set(), set(), set()
    for _, _, kind, name in sorted(events):
        if kind == "call":
            inner_used, inner_fixed, inner_changed = functions[name]
            used |= inner_used - fixed
            changed |= inner_changed
            if certain:
                fixed |= inner_fixed
        elif kind == "use":
            if name not in fixed:
                used.add(name)
        else:
            changed.add(name)
            if certain or kind == "fix":
                fixed.add(name)
    return used - local, fixed - local, changed - local


def constant(code):
    """Names a statement gives a fixed value, when it does nothing else. None when it does anything more."""
    bare = re.sub(r"'[^']*'", "''", code)
    bare = re.sub(r'"(?:\\.|[^"\\])*"', lambda m: '"$(' if "$(" in m.group(0) or "`" in m.group(0) else '""', bare)
    parts = [part for part in re.split(r"[;\n]", bare) if part.strip()]
    if not parts or "$(" in bare or "`" in bare:
        return None
    names = [re.fullmatch(rf"\s*({NAME})=\S*\s*(?:#.*)?", part) for part in parts]
    return [name.group(1) for name in names] if all(names) else None


class Suite:
    def __init__(self, source, here):
        self.all = statements(source)
        names = [s.function for s in self.all]
        self.functions = {name for name in names if name}
        head = names.index("bad") + 1
        foot = next(i for i, s in enumerate(self.all) if s.code.startswith("rm -rf \"$GUARD_TEST_WORKSPACE\""))
        self.header = "\n".join(s.text for s in self.all[:head])
        self.footer = "\n".join(s.text for s in self.all[foot:])
        self.body = self.all[head:foot]
        swapped, count = re.subn(r'^HERE=.*$', lambda _: f"HERE='{here}'", self.header, flags=re.M)
        if count != 1 or "'" in str(here):
            raise ValueError("the line that sets HERE was not found")
        self.header = swapped
        self.given = scan(self.header, {})[2] | {"PASS", "FAIL"}
        self.preludes = {}
        self.cuts = self.find_cuts()

    def find_cuts(self):
        """Where a piece may begin: every name still needed there is a constant or comes from the header."""
        functions, effects = {}, []
        for statement in self.body:
            if statement.function:
                functions[statement.function] = scan(statement.text, functions, (statement.function,))
                effects.append((set(), set(), set()))
            else:
                effects.append(scan(statement.code, functions))
        # Names needed at each statement, from the end of the file back.
        needed, after = [set()] * (len(self.body) + 1), set()
        for index in range(len(self.body) - 1, -1, -1):
            used, fixed, _ = effects[index]
            after = (after - fixed) | used
            needed[index] = after
        kept, known, filled, exported, cuts = [], {}, set(), set(), []
        for index, statement in enumerate(self.body):
            waiting = (needed[index] & filled) - self.given
            if index == 0 or not (waiting or exported or self.body[index - 1].function):
                cuts.append(index)
                self.preludes[index] = "\n".join(kept)
            if statement.function:
                kept.append(statement.text)
                continue
            export = re.match(rf"export ({NAME})=", statement.code)
            unset = re.fullmatch(rf"unset ((?:{NAME}[ \t]*)+)", statement.code)
            if export:
                exported.add(export.group(1))
            elif unset:
                exported -= set(unset.group(1).split())
            names = constant(statement.code)
            reads = {m.group(1) for m in USES.finditer(statement.code)}
            if names and not reads & (filled | {"SECONDS", "RANDOM"}):
                kept.append(statement.text)
                filled -= set(names)
            else:
                filled |= effects[index][2]
        return cuts

    def pieces(self, size):
        """Consecutive pieces of about `size` lines that together hold every statement of the body once. Cases that
        measure time get a small piece of their own, since those run alone."""
        starts = [0]
        for cut, end in zip(self.cuts[1:], self.cuts[2:] + [len(self.body)]):
            if self.body[cut].first - self.body[starts[-1]].first >= size or self.timed(cut, end) or self.timed(starts[-1], cut):
                starts.append(cut)
        return list(zip(starts, starts[1:] + [len(self.body)]))

    def script(self, start, end):
        inside = "\n".join(s.text for s in self.body[start:end])
        return "\n".join([self.header, self.preludes[start], inside, self.footer]) + "\n"

    def lines(self, start, end):
        return self.body[start].first, self.body[end - 1].last

    def timed(self, start, end):
        """Whether a case here fails on a busy machine. The suite marks the slow waits that do not: BESIDE OTHERS."""
        if any("# BESIDE OTHERS" in s.text for s in self.body[start:end]):
            return False
        return any("SECONDS" in s.code or "date +%s" in s.code for s in self.body[start:end])


def run(number, script, folder):
    path = Path(folder) / f"piece-{number}.sh"
    path.write_text(script, encoding="utf-8")
    # The guard leaves out folders named like tests, so the word must not be in the path of the sample apps.
    scratch = Path(folder) / f"n{number}"
    scratch.mkdir()
    began = time.monotonic()
    done = subprocess.run(["bash", str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                          env=dict(os.environ, TMPDIR=str(scratch)))
    return done.returncode, done.stdout.decode("utf-8", "replace"), time.monotonic() - began


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--shard", default="1/1", help="which machine this is, such as 2/3")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--size", type=int, default=120, help="lines in a piece, about")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    found = re.fullmatch(r"(\d+)/(\d+)", args.shard)
    if not found or not 1 <= int(found[1]) <= int(found[2]) or args.jobs < 1:
        parser.error("--shard is N/TOTAL, with N from 1 to TOTAL, and --jobs is 1 or more")
    shard, total = int(found[1]), int(found[2])

    suite = Suite(SUITE.read_text(encoding="utf-8"), SUITE.parent)
    every = suite.pieces(args.size)
    mine = [(i, piece) for i, piece in enumerate(every, 1) if (i - 1) % total == shard - 1]
    print(f"{len(every)} pieces, {len(mine)} of them on this machine, {args.jobs} at a time", flush=True)
    if args.list:
        for number, piece in mine:
            first, last = suite.lines(*piece)
            print(f"{number}: lines {first} to {last}{' (alone)' if suite.timed(*piece) else ''}")
        return 0

    passed = failed = 0
    wrong = []
    with tempfile.TemporaryDirectory(prefix="pieces.") as folder:
        def report(number, piece, result):
            nonlocal passed, failed
            code, out, took = result
            first, last = suite.lines(*piece)
            print(f"--- piece {number}, lines {first} to {last}, {took:.0f}s", flush=True)
            sys.stdout.write(out)
            sys.stdout.flush()
            totals = SUMMARY.findall(out)
            lost = [m.group(0) for m in BROKEN.finditer(out) if not m.group(1) or m.group(1) in suite.functions]
            if len(totals) != 1 or lost or (code != 0) != (int(totals[0][1]) > 0):
                wrong.append(f"piece {number} (lines {first} to {last}) did not run to its end as written, exit {code}"
                             + "".join("\n    " + line for line in lost))
            if totals:
                passed += int(totals[-1][0])
                failed += int(totals[-1][1])
                if int(totals[-1][1]):
                    wrong.extend(line for line in out.splitlines() if line.startswith("FAIL  "))

        # The longest first, so that none of them begins when the others are done.
        together = sorted(((n, p) for n, p in mine if not suite.timed(*p)), key=lambda item: item[1][0] - item[1][1])
        alone = [(n, p) for n, p in mine if suite.timed(*p)]
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            going = {pool.submit(run, n, suite.script(*p), folder): (n, p) for n, p in together}
            for future in concurrent.futures.as_completed(going):
                report(*going[future], future.result())
        for number, piece in alone:
            report(number, piece, run(number, suite.script(*piece), folder))

    print(f"\nguard tests, shard {shard} of {total}: {passed} passed, {failed} failed")
    for line in wrong:
        print(line)
    return 1 if wrong or failed or not passed else 0


if __name__ == "__main__":
    sys.exit(main())
