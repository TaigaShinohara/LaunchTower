#!/usr/bin/env python3
"""Checks that what the docs tell a reader to do can be done. Every relative link,
heading anchor, image, repo path, script and flag named in a Markdown file must exist. On the
pages read first, the counts, the meaning of CLEAR and the maintainer must match the data."""

import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.environ.get(
    "DOCS_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
# Build output is not documentation: desktop/build.sh copies docs/ into desktop/.build/, ignored by git.
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".build"}
TOP = (
    "docs",
    "data",
    "scripts",
    "agent-os",
    "references",
    "templates",
    "assets",
    ".github",
)
PATH_RE = re.compile(
    r"(?<![\w./~-])((?:%s)/[A-Za-z0-9_./-]*[A-Za-z0-9_-]\.[a-z]{2,5})(?![\w/-])"
    % "|".join(re.escape(t) for t in TOP)
)
LINK_RE = re.compile(r"(!?)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
REF_RE = re.compile(r"\s{0,3}\[([^\]^][^\]]*)\]:\s*(\S+)")
HTML_SRC_RE = re.compile(r"<img[^>]+src=\"([^\"]+)\"")
CMD_RE = re.compile(
    r"(?:python3|bash)\s+((?:~/[\w./-]*/)?(scripts/[\w.-]+\.(?:py|sh)))((?:\s+[^\s|;&<>`]+)*)"
)
FLAG_RE = re.compile(r"(?<!\S)(--[a-z][a-z0-9-]*)")


def markdown_files():
    out = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.endswith(".md"):
                out.append(os.path.join(base, name))
    return sorted(out)


def slug(heading):
    text = re.sub(r"[`*_]|<[^>]+>", "", heading).strip().lower()
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(path, cache={}):
    if path not in cache:
        found, seen, fenced = set(), {}, False
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.lstrip().startswith("```"):
                    fenced = not fenced
                match = None if fenced else re.match(r"#{1,6}\s+(.*)", line)
                if match:
                    base = slug(match.group(1))
                    n = seen.get(base, 0)
                    seen[base] = n + 1
                    found.add(base if n == 0 else f"{base}-{n}")
        cache[path] = found
    return cache[path]


def flags_of(script, cache={}):
    if script not in cache:
        with open(os.path.join(ROOT, script), encoding="utf-8") as f:
            cache[script] = f.read()
    return cache[script]


def check_file(path):
    problems = []
    rel = os.path.relpath(path, ROOT)
    here = os.path.dirname(path)
    generated = rel.startswith("references" + os.sep)
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    for number, line in enumerate(lines, 1):
        where = f"{rel}:{number}"
        targets = [m.group(2) for m in LINK_RE.finditer(line)] + HTML_SRC_RE.findall(
            line
        )
        ref = REF_RE.match(line)
        if ref:
            targets.append(ref.group(2))
        targets = [t.strip("<>") for t in targets]
        for target in targets:
            if re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith("//"):
                continue
            file_part, _, anchor = target.partition("#")
            dest = (
                path
                if not file_part
                else os.path.normpath(os.path.join(here, file_part))
            )
            if not os.path.exists(dest):
                problems.append(f"{where} links to {target}, which does not exist")
            elif (
                anchor and dest.endswith(".md") and anchor.lower() not in anchors(dest)
            ):
                problems.append(
                    f"{where} links to #{anchor}, no such heading in {os.path.relpath(dest, ROOT)}"
                )
        if generated:
            continue
        for match in PATH_RE.finditer(line):
            named = match.group(1)
            if "*" in named or "<" in named:
                continue
            if not os.path.exists(os.path.join(ROOT, named)):
                problems.append(f"{where} names {named}, which does not exist")
        for match in CMD_RE.finditer(line):
            script = match.group(2)
            if not os.path.exists(os.path.join(ROOT, script)):
                continue
            source = flags_of(script)
            for flag in FLAG_RE.findall(match.group(3)):
                if flag not in source:
                    problems.append(
                        f"{where} runs {script} with {flag}, which the script does not accept"
                    )
    return problems


# The pages a reader meets first. A number or a verdict stated there has to be the one the tools use.
FRONT_PAGES = ("README.md", "docs/index.md", "docs/llms.txt", "docs/GO-NO-GO.md", "docs/ja.md", "docs/FIRST-STEPS.md",
               "docs/WHATS-INSIDE.md")
COUNT_RES = (
    (re.compile(r"\b(\d+)\s+(?:documented\s+|common\s+)?rejection patterns"), "patterns"),
    (re.compile(r"\b(\d+)\s+(?:tracked|regulatory)\s+deadlines"), "deadlines"),
    (re.compile(r"\((\d+) of \d+\), generated into"), "recipes"),
    (re.compile(r"\(\d+ of (\d+)\), generated into"), "patterns"),
)


def data_counts():
    """How many entries each data file holds, for the files that are there."""
    counts = {}
    for name, file, key in (
        ("patterns", "rejection-patterns.json", "patterns"),
        ("deadlines", "regulatory-deadlines.json", "deadlines"),
        ("recipes", "detection-recipes.json", "recipes"),
    ):
        path = os.path.join(ROOT, "data", file)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                counts[name] = len(json.load(f)[key])
    return counts


def maintainer():
    """The first author of CITATION.cff, who the site has to name as its maintainer."""
    path = os.path.join(ROOT, "CITATION.cff")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        found = re.search(r"^\s*- alias:\s*(\S+)", f.read(), re.M)
    return found.group(1) if found else None


def check_front_pages():
    problems = []
    counts, owner = data_counts(), maintainer()
    for rel in FRONT_PAGES:
        path = os.path.join(ROOT, *rel.split("/"))
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for number, line in enumerate(lines, 1):
            where = f"{rel}:{number}"
            for pattern, name in COUNT_RES:
                for match in pattern.finditer(line):
                    if name in counts and int(match.group(1)) != counts[name]:
                        problems.append(
                            f"{where} says {match.group(1)} {name}, the data has {counts[name]}"
                        )
            # What CLEAR stands for, up to the end of its sentence or cell.
            for match in re.finditer(r"`CLEAR\.?`(?: means| \|)([^.|]*)", line):
                meaning = match.group(1).lower()
                if "critical" in meaning and "high" not in meaning:
                    problems.append(
                        f"{where} explains CLEAR without high findings, which the guard counts too"
                    )
            if owner and line.startswith("Maintained by") and owner not in line.split(". ")[0]:
                problems.append(f"{where} names a maintainer other than {owner} (CITATION.cff)")
    return problems



CHECKLIST = "docs/PRE-SUBMISSION-CHECKLIST.md"
BOX_RE = re.compile(r"- \[[ x]\] (?:\*\*([A-Z]-\d{2})\*\* )?")
RANGE_RE = re.compile(r"\| ([A-Z])-(\d{2}) to ([A-Z])-(\d{2}) \| (\d+) \|")
BOX_ID_RE = re.compile(r"\b([A-Z])-(\d{2})(?: to |〜)([A-Z])-(\d{2})\b|\b([A-Z]-\d{2})\b")


def check_checklist():
    """Every box carries its own number, the counts stated for a reader match, and the numbers the
    pages tell a reader to skip belong to a box."""
    path = os.path.join(ROOT, *CHECKLIST.split("/"))
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        text = f.read()
    problems, ids = [], []
    for number, line in enumerate(text.splitlines(), 1):
        box = BOX_RE.match(line)
        if box and not box.group(1):
            problems.append(f"{CHECKLIST}:{number} has a box with no number")
        elif box and box.group(1) in ids:
            problems.append(f"{CHECKLIST}:{number} uses {box.group(1)} twice")
        elif box:
            ids.append(box.group(1))
    stated = {}
    for first, _, _, last, count in RANGE_RE.findall(text):
        stated[first] = (int(last), int(count))
    for letter in sorted({i[0] for i in ids} | set(stated)):
        have = [int(i[2:]) for i in ids if i[0] == letter]
        if stated.get(letter) != (max(have, default=0), len(have)):
            problems.append(f"{CHECKLIST} has {len(have)} {letter} boxes, its table says otherwise")
    for rel in (CHECKLIST, "docs/ja.md"):
        page = os.path.join(ROOT, *rel.split("/"))
        if not os.path.exists(page):
            continue
        with open(page, encoding="utf-8") as f:
            body = f.read()
        for total in re.findall(r"That is (\d+) boxes|全部で(\d+)項目", body):
            if int(total[0] or total[1]) != len(ids):
                problems.append(f"{rel} says {total[0] or total[1]} boxes, the checklist has {len(ids)}")
        for a, m, b, n, single in BOX_ID_RE.findall(body):
            for name in (single,) if single else (f"{a}-{m}", f"{b}-{n}"):
                if name not in ids:
                    problems.append(f"{rel} names {name}, which is no box in the checklist")
    return problems


def main():
    problems = check_front_pages() + check_checklist()
    files = markdown_files()
    for path in files:
        problems.extend(check_file(path))
    # Bash cannot open an absolute Windows path, so feed it the bytes on stdin. Only CRLF
    # is folded, so a bare CR or a non-UTF-8 byte reaches bash exactly as it is on disk.
    install_sh = os.path.join(ROOT, "scripts", "install.sh")
    bash = shutil.which("bash")
    skipped = []
    if os.path.exists(install_sh) and bash is None:
        skipped.append(
            "bash not found on PATH; skipped the scripts/install.sh syntax check"
        )
    elif os.path.exists(install_sh):
        with open(install_sh, "rb") as f:
            source = f.read().replace(b"\r\n", b"\n")
        syntax = subprocess.run([bash, "-n"], input=source, capture_output=True)
        if syntax.returncode != 0:
            problems.append("scripts/install.sh does not parse")
    for problem in problems:
        print(problem)
    for note in skipped:
        print(note)
    summary = f"check-docs. {len(files)} files, {len(problems)} problem(s)"
    if skipped:
        summary += f", {len(skipped)} check(s) skipped"
    print(summary)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
