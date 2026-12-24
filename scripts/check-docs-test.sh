#!/usr/bin/env bash
# Proves check-docs.py fails on each kind of broken instruction and passes a clean tree.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf 'PASS  %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf 'FAIL  %s\n' "$1"; }
CHECK="$PWD/scripts/check-docs.py"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/docs" "$T/scripts" "$T/assets"
printf '#!/usr/bin/env bash\necho ok\n' > "$T/scripts/install.sh"
printf 'import argparse\np = argparse.ArgumentParser()\np.add_argument("--files")\n' > "$T/scripts/tool.py"
printf '# Guide\n\n## First step\n\ntext\n' > "$T/docs/GUIDE.md"
: > "$T/assets/a.png"
run() { DOCS_ROOT="$T" python3 "$CHECK" 2>&1; }
expect_fail() {
  printf '%s\n' "$2" > "$T/README.md"
  OUT="$(run)"; RC=$?
  [ "$RC" -eq 1 ] && grep -q "$3" <<<"$OUT" && ok "$1" || bad "$1 (rc=$RC)"
}

printf '# T\n\n[guide](docs/GUIDE.md#first-step) and `docs/GUIDE.md`.\n\n<img src="assets/a.png" alt="a" />\n\n```\npython3 scripts/tool.py --files docs/\n```\n' > "$T/README.md"
OUT="$(run)"; RC=$?
[ "$RC" -eq 0 ] && grep -q "0 problem" <<<"$OUT" && ok "a clean tree passes" || bad "a clean tree passes (rc=$RC)"

# A Windows working tree is CRLF. The parse step must not depend on the checkout's endings.
printf '#!/usr/bin/env bash\r\ncase "${1:-x}" in\r\n  x) echo ok ;;\r\nesac\r\n' > "$T/scripts/install.sh"
OUT="$(run)"; RC=$?
[ "$RC" -eq 0 ] && grep -q "0 problem" <<<"$OUT" && ok "a CRLF install.sh with a case statement parses" || bad "a CRLF install.sh with a case statement parses (rc=$RC)"

printf '#!/usr/bin/env bash\nif true; then\necho ok\n' > "$T/scripts/install.sh"
OUT="$(run)"; RC=$?
[ "$RC" -eq 1 ] && grep -q "install.sh does not parse" <<<"$OUT" && ok "an install.sh that does not parse is still reported" || bad "an install.sh that does not parse is still reported (rc=$RC)"

# A bare CR is invalid to bash, so it must still be reported. Only CRLF is folded.
printf 'case x in\nx) true ;;\nesac\r' > "$T/scripts/install.sh"
OUT="$(run)"; RC=$?
[ "$RC" -eq 1 ] && grep -q "install.sh does not parse" <<<"$OUT" && ok "a bare CR in install.sh is still reported" || bad "a bare CR in install.sh is still reported (rc=$RC)"

# A non-UTF-8 byte in a comment is valid bash, and bash must receive it as bytes.
printf '#!/usr/bin/env bash\n# caf\351\necho ok\n' > "$T/scripts/install.sh"
OUT="$(run)"; RC=$?
[ "$RC" -eq 0 ] && grep -q "0 problem" <<<"$OUT" && ok "a non-UTF-8 comment byte in install.sh parses" || bad "a non-UTF-8 comment byte in install.sh parses (rc=$RC)"
printf '#!/usr/bin/env bash\necho ok\n' > "$T/scripts/install.sh"

# A Windows checkout may have no bash on PATH. The script must report the skip, not crash.
PY="$(command -v python3)"; NOBASH="$T/nobash"; mkdir -p "$NOBASH"; ln -s "$PY" "$NOBASH/python3"
OUT="$(PATH="$NOBASH" DOCS_ROOT="$T" "$PY" "$CHECK" 2>&1)"; RC=$?
[ "$RC" -eq 0 ] && grep -q "bash not found" <<<"$OUT" && grep -q "0 problem" <<<"$OUT" && ! grep -q Traceback <<<"$OUT" \
  && ok "no bash on PATH reports the skipped syntax check" || bad "no bash on PATH reports the skipped syntax check (rc=$RC)"
printf '[x](docs/NOPE.md)\n' > "$T/README.md"
OUT="$(PATH="$NOBASH" DOCS_ROOT="$T" "$PY" "$CHECK" 2>&1)"; RC=$?
[ "$RC" -eq 1 ] && grep -q "docs/NOPE.md" <<<"$OUT" && grep -q "1 check(s) skipped" <<<"$OUT" \
  && ok "no bash on PATH still reports the Markdown problems" || bad "no bash on PATH still reports the Markdown problems (rc=$RC)"

expect_fail "a link to a missing file fails" '[x](docs/NOPE.md)' "docs/NOPE.md"
expect_fail "a link to a missing heading fails" '[x](docs/GUIDE.md#no-such-part)' "no-such-part"
expect_fail "a missing image fails" '<img src="assets/gone.png" alt="x" />' "assets/gone.png"
expect_fail "a path named in prose that does not exist fails" 'Open `docs/MISSING.md` first.' "docs/MISSING.md"
expect_fail "a command naming a missing script fails" 'Run `python3 scripts/absent.py`.' "scripts/absent.py"
expect_fail "a flag the script does not accept fails" 'Run `python3 scripts/tool.py --nope docs/`.' "\-\-nope"

printf '# T\n\nSee https://example.org/docs/NOPE.md and `~/other/docs/x.md`.\n' > "$T/README.md"
OUT="$(run)"; RC=$?
[ "$RC" -eq 0 ] && ok "a web URL and a path outside the repo are left alone" || bad "a web URL and a path outside the repo are left alone (rc=$RC)"

printf '# T\n\n[x](<docs/GUIDE.md#first-step>) and [y][g].\n\n[g]: docs/GUIDE.md\n' > "$T/README.md"
OUT="$(run)"; RC=$?
[ "$RC" -eq 0 ] && ok "an angle-bracket link and a reference link to real files pass" || bad "an angle-bracket link and a reference link to real files pass (rc=$RC)"
expect_fail "a reference link to a missing file fails" "$(printf '[y][g]\n\n[g]: other/NOPE.md\n')" "other/NOPE.md"

printf '# T\n\n[guide](docs/GUIDE.md)\n' > "$T/README.md"
mkdir -p "$T/desktop/.build/App.app/Contents/Resources/docs"
printf '[x](../AGENTS.md) and [y](NOPE.md)\n' > "$T/desktop/.build/App.app/Contents/Resources/docs/COPY.md"
OUT="$(run)"; RC=$?
[ "$RC" -eq 0 ] && ok "a copy of the docs in a .build folder is not checked" || bad "a copy of the docs in a .build folder is not checked (rc=$RC)"
rm -rf "$T/desktop"

# The front pages state counts, the meaning of CLEAR and the maintainer. Each has to match the data.
mkdir -p "$T/data"
printf '{"patterns":[{},{}]}\n' > "$T/data/rejection-patterns.json"
printf '{"deadlines":[{}]}\n' > "$T/data/regulatory-deadlines.json"
printf '{"recipes":{"A":"x"}}\n' > "$T/data/detection-recipes.json"
printf 'authors:\n  - alias: Owner\n  - alias: Upstream\n' > "$T/CITATION.cff"
expect_fail "a stale pattern count fails" '**3 rejection patterns** here.' "says 3 patterns, the data has 2"
expect_fail "a stale deadline count fails" '9 tracked deadlines.' "says 9 deadlines, the data has 1"
expect_fail "a stale recipe count fails" 'Commands (2 of 2), generated into `x`.' "says 2 recipes, the data has 1"
expect_fail "CLEAR explained without high findings fails" '`CLEAR` means this scan found no critical findings. High ones follow.' "explains CLEAR without high"
expect_fail "another maintainer fails" 'Maintained by [Upstream](https://example.org). Forked from Owner.' "names a maintainer other than Owner"
printf '%s\n' '**2 rejection patterns**, 1 tracked deadlines, (1 of 2), generated into `x`.' '' '`CLEAR` means no critical or high findings.' '' 'Maintained by [Owner](https://example.org). Forked from Upstream.' > "$T/README.md"
OUT="$(run)"; RC=$?
[ "$RC" -eq 0 ] && ok "matching counts, meaning and maintainer pass" || bad "matching counts, meaning and maintainer pass (rc=$RC)"

# The checklist's numbers and counts are typed by hand. A box without one, a repeated one, a wrong count or a
# number that belongs to no box has to fail.
printf '# T\n' > "$T/README.md"
mkdir -p "$T/docs"
checklist() { # name, checklist text, expected message, or empty when it has to pass
  printf '%s\n' "$2" > "$T/docs/PRE-SUBMISSION-CHECKLIST.md"
  OUT="$(run)"; RC=$?
  if [ -z "$3" ]; then [ "$RC" -eq 0 ] && ok "$1" || bad "$1 (rc=$RC) $OUT"
  elif [ "$RC" -ne 0 ] && printf '%s' "$OUT" | grep -qF -- "$3"; then ok "$1"; else bad "$1 (rc=$RC) $OUT"; fi
}
GOOD='| S | S-01 to S-02 | 2 | 1 minute |

That is 2 boxes in all. Skip S-02.

- [ ] **S-01** One.
- [ ] **S-02** Two.'
checklist "a numbered checklist with matching counts passes" "$GOOD" ""
checklist "a box with no number fails" "$GOOD
- [ ] Three." "has a box with no number"
checklist "a number used twice fails" "$GOOD
- [ ] **S-02** Again." "uses S-02 twice"
checklist "a section count that is out of date fails" "$GOOD
- [ ] **S-03** Three." "has 3 S boxes"
checklist "a total that is out of date fails" "$(printf '%s' "$GOOD" | sed 's/is 2 boxes/is 9 boxes/')" "says 9 boxes, the checklist has 2"
checklist "a skip list naming no box fails" "$(printf '%s' "$GOOD" | sed 's/Skip S-02/Skip S-07/')" "names S-07"
rm -f "$T/docs/PRE-SUBMISSION-CHECKLIST.md"

OUT="$(python3 "$CHECK" 2>&1)"; RC=$?
[ "$RC" -eq 0 ] && ok "the real repository passes" || bad "the real repository passes (rc=$RC)"

echo ""
echo "check-docs-test: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
