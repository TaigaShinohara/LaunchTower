# Contributing

Contributions are welcome and wanted. App store rules change often, and a playbook like this stays useful only when many practitioners keep it current. If you have shipped iOS or Android apps and hit a rejection this playbook does not cover, your experience is exactly what improves it.

## Ways to contribute

- Open an issue for a rejection reason that is missing, out of date, or wrong.
- Open a pull request that adds or corrects a guideline, a mistake pattern, a checklist item, or a detection rule.
- Share a real rejection and how you recovered, so the appeal playbook gets sharper.
- Improve the guard so it catches more real issues with fewer false positives.

New contributors are encouraged. Look for issues labelled good first issue. If you want to help but are not sure where to start, open an issue and say so.

## The one standard that matters

Every factual claim must trace to a live canonical source.

- Apple claims trace to the App Store Review Guidelines or Apple developer news.
- Google claims trace to the Google Play Developer Program Policy or Play Console help.
- Never invent a guideline number, a policy name, or a statistic. If you cannot confirm it on the live source, mark it unverified rather than guessing.

A pull request that adds a guideline number without a source link will be asked for the source before merge.

## Source Hierarchy and Trust Priorities

To maintain the highest level of accuracy and regulatory alignment, all references and citations within this playbook must be evaluated and verified according to the following strict hierarchy of sources.

### Trust Levels

Priority 1: Official Regulatory and Standardization Bodies
- European Commission
- EUR-Lex
- Official Journal of the European Union
- ENISA (European Union Agency for Cybersecurity)
- EDPB (European Data Protection Board)
- FTC (Federal Trade Commission)
- NIST (National Institute of Standards and Technology)
- CISA (Cybersecurity and Infrastructure Security Agency)
- ICO (Information Commissioner's Office)
- Government publications

Priority 2: Reputable News Agencies
- Reuters
- AP (Associated Press)
- Bloomberg

Priority 3: Academic Publications
- Academic papers and peer-reviewed journals

Priority 4: Industry Material
- Industry blogs and vendor publications

Priority 5: Social Media and AI Summaries
- LinkedIn
- Reddit
- Twitter
- AI generated summaries

### Core Guidelines and Pull Request Rules

- Never trust secondary sources before official sources.
- Never create compliance pull requests using Priority 4 or Priority 5 sources unless verified by a Priority 1 source. Any citation or claim sourced from Priority 4 or 5 must be traceably corroborated by an official publication from Priority 1.

## How to fix a wrong citation

1. Find the official page that states the rule (Apple, Google, or the regulator). Read it and copy the exact wording.
2. Replace the link and the claim in the doc or data file. If a deadline date changes, say what the old date was in `CHANGELOG.md`, never change it silently.
3. Run the two checks below. Both must pass.

```
python3 scripts/verify-citations.py --files <the file you changed>
python3 scripts/check-docs.py
```

## How to add a rejection pattern

1. Add the human facing entry to the matching doc in `docs/`.
2. Add a machine readable entry to `data/rejection-patterns.json` with an id, platform, guideline, severity, a concrete detection signal, and the fix.
3. If the pattern is automatable, add a check to `agent-os/hooks/launchtower-guard.sh` and a case to `agent-os/hooks/launchtower-guard-test.sh`.
4. Run `python3 scripts/pattern-dates.py --stamp`. It writes the `added` and `last_changed` day for every new or edited entry and rebuilds `docs/PATTERN-CHANGES.md`. CI fails when an entry changed and its date did not. Run `git fetch origin` first, or name the ref to compare with, such as `--base origin/main`.
5. Run `python3 scripts/generate-references.py`.
6. Run the test suite and confirm it passes (see below).

## Run the checks CI runs

These are the main checks of `.github/workflows/ci.yml`, from the root of the repository. Run the ones your change touches, and all of them before a large change. They need Python 3.12, bash, git, jq and Node.js.

```
npm install --global @babel/parser@7.29.15        # once, for the guard's JS and TS cases
python3 scripts/validate.py
python3 scripts/run-guard-tests.py                # the guard suite, in pieces at the same time
bash agent-os/hooks/launchtower-verdicts-test.sh
bash scripts/install-test.sh
bash scripts/install-harness-test.sh
bash scripts/check-docs-test.sh
python3 scripts/check-docs.py
bash scripts/metadata-audit-test.sh
bash scripts/accessibility-audit-test.sh
bash scripts/release-audit-test.sh
bash scripts/run-monitor-tests.sh
python3 scripts/run-delivery-tests.py             # the delivery tests, several files at the same time
python3 scripts/test-validate.py
python3 scripts/generate-references.py            # then commit references/ if it changed
```

`bash agent-os/hooks/launchtower-guard-test.sh` and `python3 -m unittest discover -s delivery` run the same tests one after another.

CI leaves out a long suite only when the change cannot alter its result (`.github/scripts/plan-checks.py`):

- The guard and installer suites do not run for a change that only touches the app, the delivery engine, the guides or the changelog. CI deletes those files before it runs the two suites, so a test that starts to read one of them fails.
- A merge into `main` is not tested again when its files are exactly those of a pull request head that passed.
- A new push to a pull request stops the run of the push before it.
- Everything runs once a week, and when the workflow is started by hand.

Linux and macOS differ in these ways:

- `/bin/bash` on macOS is 3.2, and CI runs the guard, the installer and the delivery tests with it. Bash 4 syntax passes on Linux and fails there.
- The Mac app needs Xcode: `bash desktop/build.sh`, then `bash desktop/build.sh --test`. On Linux, only the CI's macOS job can check a change to Swift.
- Run the tests as an ordinary user. As root, the tests that expect a file to be refused fail (an adb owned by someone else, a read-only settings file).

A macOS job marked cancelled with no steps got no runner from GitHub, and that run counts as failed. `.github/workflows/retry-unstarted.yml` runs those jobs again, up to three times, when no other job failed. The Swift source of the app is built and tested in CI, but no audit reads it there yet.

## Style

- Plain, specific writing. No hype, no filler.
- Tables for rule maps. Each row carries the requirement, the trigger, and the fix.
- Keep severity honest. Critical means a real submission would be blocked.

## Pull request checklist

- Sources linked for every new factual claim.
- The guard test suite passes if you touched the guard.
- Tests in both directions for any change to a check. A test that failed before your change and passes after it, and a control that shows the real case still fires. A change that makes a check flag less (an exclusion, a skip, a counter-signal, a narrower match) also lists in the PR what it could now miss, and why that is acceptable.
- The doc, the JSON taxonomy, and the guard stay consistent with each other.
- A short description of what changed and why.

## Cutting a release

1. Set the new version in `VERSION`, in the `version` field of every file in `data/` that has one, and in `version` of `CITATION.cff`, and add the day of the release there as `date-released`. `python3 scripts/validate.py` fails until they all agree.
2. Rename `## Unreleased` in `CHANGELOG.md` to the version and date, and start a new empty `## Unreleased` above it. When the file grows long, move the oldest versions to a file of their own and link it, as `CHANGELOG-2.4.0-AND-EARLIER.md` does.
3. After the pull request is merged, tag the merge commit `v<version>` and publish a GitHub release whose notes are that changelog section. When the section is longer than GitHub accepts (125,000 characters), write a short summary and link to it. Run the Desktop disk image workflow by hand first, so that the release does not go out without its disk image.

Use a major version when a change breaks something people rely on, such as a licence change or a new exit code.

## License

By contributing you agree that your contributions are licensed under the OpenRoots Agent License 2.3, the licence in `LICENSE`, and that the copyright notice and licence reference stay intact in every copy. If you used an AI tool to produce a contribution, say so in the pull request and name the tool, as Section 8.4 of the licence requires.
