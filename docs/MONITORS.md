# Watch for rule changes

Commands that compare an app, or this playbook, with what the stores and regulators publish. Run them from the playbook folder. None of them submits anything or changes your app.

## Apple Developer Requirements Monitor

Keep your projects in sync with Apple's continuously evolving requirements. The monitor tracks changes to 25 critical areas including App Store guidelines, privacy manifests, alternative payments, and child safety.

Run a requirements check on your repository against the live Apple Developer RSS news feed. A long result opens with a count per track and shows the first 10 items. Add `--full` for every item. If the feed cannot be reached, the monitor says its items are samples.

```
cd ~/repositories/LaunchTower
python3 scripts/monitor.py --project /path/to/your/app
```

You can simulate specific tracking updates to generate concrete migration tasks, draft pull requests, and estimate release impact:

```
# Simulate an update for Privacy Manifests
python3 scripts/monitor.py --project /path/to/your/app --simulate "Privacy Manifests"

# Simulate updates across all 25 tracks
python3 scripts/monitor.py --project /path/to/your/app --simulate "all"
```

To integrate with CI/CD or automated pipelines, request JSON output:

```
python3 scripts/monitor.py --project /path/to/your/app --simulate "In-App Purchase policies" --json
```

## Other continuous monitors

Eight more commands cover other tracks. Run them from the playbook folder. Start with the one that matches your platform.

**Most of these print samples, not news.** Look at the last column before you act on what you read. A sample shows what a migration task looks like. It does not mean that a rule changed. Every monitor also prints one `Data.` line that says whether its items are live or sample.

| Command | What it covers | What you see |
|---|---|---|
| `python3 scripts/monitor-android.py --dir /path/to/your/app` | Android and Google Play requirements | Sample. Add `--live` for real announcements |
| `python3 scripts/monitor-ai-policy.py --dir /path/to/your/app` | Generative AI policy, Apple and Google | Sample. Add `--live` for real announcements |
| `python3 scripts/monitor-privacy.py --dir /path/to/your/app` | Mobile and web privacy requirements | Sample. Add `--live` for real announcements |
| `python3 scripts/monitor-regulatory.py --project /path/to/your/app` | EU, UK, US, Canada, Australia and Singapore, source-trust classified | Sample only. No live feed |
| `python3 scripts/monitor-security.py --dir /path/to/your/app` | 17 mobile security requirements | Sample only. No live feed |
| `python3 scripts/release-audit.py /path/to/your/app --metadata ./metadata` | Release readiness | Your own app |
| `python3 scripts/accessibility-audit.py /path/to/your/app` | Accessibility | Your own app |
| `python3 scripts/generate-timeline.py` | Regulatory deadlines in date order | The deadlines recorded in this playbook |

What to expect, measured on 30 September 2026.

| Command | Output and time | Writes a file |
|---|---|---|
| `monitor.py` | A count per track and the first 10 items. `--full` prints every item | No |
| `monitor-regulatory.py` | About 95 lines | No |
| `monitor-android.py`, `monitor-ai-policy.py` | About 205 and 95 lines | Only with `--output-docs <path>` or `--pr-output <path>` |
| `monitor-privacy.py`, `monitor-security.py` | About 27 lines each | Only with `--output-docs <path>` or `--pr-output <path>` |
| `release-audit.py` | It checks your app and the full listing passed with `--metadata <dir>`. `--self-check` first runs the playbook's own validation and tests, which takes about ten minutes in a full checkout. Exit 2 is blocked on a critical or high finding; otherwise exit 3 means manual verification remains. It cannot approve a submission because it does not receive runtime, account or legal evidence | `RELEASE-READINESS-REPORT.md` in your app folder |
| `generate-timeline.py` | The open deadlines, then one completion line | Rewrites `docs/REGULATORY-TIMELINE.md` in the playbook folder |
| `deadline-checker.py` | Several lines for each deadline in the window, about 360 in late December 2026. Add `--brief` for one line per open deadline | No |

## Citation integrity

Every rule in this playbook is only as good as the source behind it, so the
citations are machine-verified rather than trusted.

```
python3 scripts/verify-citations.py --files docs/ data/ references/ scripts/
```

An HTTP 200 is not proof of a real page. Apple serves a byte-identical news
index for any unknown article id, so an invented link returns 200 while being
fabricated. The verifier fetches a deliberately bogus control id per host and
flags any citation whose content fingerprint matches that control. It separates
bot-blocked 4xx and host-fault 5xx from genuine fabrication, so the gate stays
signal rather than noise.

The regulatory deadline check runs on every guard invocation automatically, and can also be run standalone:

```
python3 scripts/deadline-checker.py
```
