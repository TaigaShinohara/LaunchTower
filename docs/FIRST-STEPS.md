---
title: First steps
description: The order to do things in for a first App Store or Google Play release. Accounts and waiting times first, then two checks, a scan, and release tracking.
---

# First steps

This is the one order to follow for a first release. The other documents are the detail behind each step.

| Step | What you do | Needs a computer | Your time | Then you wait |
|---|---|---|---|---|
| 1 | [Open your developer account](#step-1-open-your-developer-account), today, even if the app is not finished | No | About an hour, once the documents are ready | Days to weeks |
| 2 | [Do the first two checks](PRE-SUBMISSION-CHECKLIST.md#step-2-two-checks-about-five-minutes) of the checklist | No | 5 minutes | No |
| 3 | [Scan your app](#step-3-scan-your-app) | Yes | 2 minutes, more if you have to install git | No |
| 4 | [Work through the rest](#step-4-work-through-the-rest) of the checklist, and track the release if you like | Partly | An hour or two for a first pass, in parts | Store review |

You do not have to finish in one day. Step 1 runs by itself while you do the others.

## Step 1. Open your developer account

The longest wait is outside your app, so start it before you check any code.

| | Apple App Store | Google Play |
|---|---|---|
| Where to sign up | [Become a member](https://developer.apple.com/programs/enroll/) | [Get started with Play Console](https://support.google.com/googleplay/android-developer/answer/6112435) |
| Cost | 99 USD per membership year, shown in your local currency | 25 USD, once |
| An individual needs | An Apple Account with two-factor authentication, your legal name, and a phone number and address that are not a P.O. box. You must be the legal age of majority where you live | A Google Account, a credit or debit card, and possibly a government ID, both in your legal name. You must be 18 or older, and you verify that you have an Android device |
| An organization also needs | A D-U-N-S Number, a public website, a work email on that domain, and the authority to sign for the organization | Play Console names the documents when you choose the organization account type |
| Wait before you can publish | Apple states no number. Developers on Apple's forum have reported two to six weeks for enrollment ([thread](https://developer.apple.com/forums/thread/817247)) | A personal account created after 13 November 2023 runs a [closed test](https://support.google.com/googleplay/android-developer/answer/14151465) with at least 12 testers opted in for 14 days in a row. The review of the request that follows usually takes seven days or less |

Fees and account requirements were read from the linked official pages on 23 December 2026. The store may change them, so trust the page over this table.

**The shortest date to expect.** On Google Play with a new personal account, plan for at least three weeks from the day your 12th tester joins: 14 days of testing plus up to about a week of review. That is an estimate from the two numbers above, not a promise. On the App Store, wait until the membership shows Active before you promise anyone a date.

## Step 2. Do the first two checks

Open [the checklist](PRE-SUBMISSION-CHECKLIST.md#step-2-two-checks-about-five-minutes) and do its first two. No terminal is needed.

## Step 3. Scan your app

You need git, bash and Python 3. Check first. Each line should print a version.

```
git --version
bash --version
python3 --version
```

If one says `command not found`, see [If the first command does not start](#if-the-first-command-does-not-start). Then run the two commands. The scan changes nothing in your app.

```
git clone https://github.com/TaigaShinohara/LaunchTower ~/repositories/LaunchTower
bash ~/repositories/LaunchTower/agent-os/hooks/launchtower-guard.sh "/path/to/your/app"
```

### On Windows

The commands need Git Bash. They do not work in Command Prompt or PowerShell as written.

1. Install [Git for Windows](https://gitforwindows.org/). It includes Git Bash.
2. Install Python 3 from [python.org](https://www.python.org/downloads/), then open a new Git Bash window and run `python3 --version`.
3. Run the `git clone` line above in Git Bash.
4. In Explorer, right-click your app's folder and open Git Bash there. Then run this as it is. `"$PWD"` means the folder you are in, so there is no path to type.

```
bash ~/repositories/LaunchTower/agent-os/hooks/launchtower-guard.sh "$PWD"
```

To type a path yourself, write `C:\Users\you\MyApp` as `/c/Users/you/MyApp`.

This project has no automated test on Windows. If the scan fails there, [open an issue](https://github.com/TaigaShinohara/LaunchTower/issues) with the message. An iOS app is still built and uploaded from a Mac or a cloud build service.

### What a normal run looks like

This is a real run on a two-file sample iPhone app that uses the camera, shortened where marked. Warnings in the middle are normal. The run is over when you see the last lines. The verdict is the line that starts with `BLOCKED.`, `REVIEW.`, `CLEAR.`, `WEB ONLY.` or `NOT CHECKED.`; a `Next.` line may follow it with what to do.

```
== Launch Tower Guard ==
Project. /path/to/SampleApp
Platforms. iOS=1 Android=0 Web=0

  [CRITICAL] APPLE-5.1.1-MISSING-USAGE-DESCRIPTION  Camera used without NSCameraUsageDescription
      file. Sample/SampleApp.swift:4
      fix. Add NSCameraUsageDescription with a specific reason.
  [CRITICAL] APPLE-PRIVACY-MANIFEST-MISSING  Required reason APIs or SDKs present but no PrivacyInfo.xcprivacy
      file. Sample/SampleApp.swift:5
      fix. Add a privacy manifest with approved reason codes and tracking domains, and confirm each SDK ships its signed manifest.
  [HIGH]     APPLE-5.1.1-MISSING-PRIVACY-POLICY  No privacy policy reference found in sources
      fix. Publish a privacy policy, link it in App Store Connect, and reach it from inside the app.
  (more findings)

== Regulatory Compliance Deadline Status ==
  (a list of upcoming laws. It does not change the verdict)

Summary. critical=2 high=2 medium=1
Coverage. complete ios=1 android=0 web=0
Scan time. 1s

BLOCKED. 2 critical rejection risk(s) above. Fix them, or set APP_STORE_GUARD_OK=1 to override.
Next. Fix each [CRITICAL] line using its fix. line, then run the same command again.
```

How to read it. The app uses the camera but never says why, and it has no privacy manifest. After both were added, the same app ended like this:

```
Summary. critical=0 high=2 medium=1

REVIEW. 0 critical, but 2 high rejection risk(s) above. Do not submit until each is fixed or confirmed not to apply, (shortened)
```

Do not use `APP_STORE_GUARD_OK=1` to get past a finding you have not read. What each last line means is in [the README table](https://github.com/TaigaShinohara/LaunchTower#start-here).

A scan can stay silent for up to a minute on a large project. `scripts/verify-citations.py`, which checks this playbook's own links and is not needed for your app, takes a few minutes and prints at the end.

### If the first command does not start

These messages mean the scan never began. Nothing is wrong with your app.

| You see | What happened | Do this |
|---|---|---|
| `git: command not found` | git is not installed | Mac: run `xcode-select --install`. Windows: install [Git for Windows](https://gitforwindows.org/) and use Git Bash. Linux: install `git` with your package manager |
| `'bash' is not recognized` | You are in Command Prompt or PowerShell | Open Git Bash instead |
| `python3: command not found`, or `NOT CHECKED.` with `Python 3 is not available` or `working python3 unavailable` | Python 3 is missing. The scan runs, but some checks are skipped, so the result is incomplete | Install it from [python.org](https://www.python.org/downloads/), open a new terminal window, and run the scan again |
| `No such file or directory` for `launchtower-guard.sh` | The `git clone` line did not finish, or it saved to another folder | Run the `git clone` line again and read its last line |
| `is not a directory. Nothing was scanned.` | The path to your app is misspelled, or points at a file. Inside quotes, `~` and a backslash before a space (a dragged path has them) are not expanded, and a space at the end counts | Give the folder that holds your project, in quotes, as the whole path. When the guard prints `Write it this way:`, use the path it shows |
| `Could not resolve host` or `Failed to connect` during the clone | The network did not reach GitHub | Check the connection, or a company proxy, then run it again |
| `already exists and is not an empty directory` | You downloaded it before, or a download stopped halfway | Go on to the second command. If that file is missing, rename the `LaunchTower` folder and clone again |

## Step 4. Work through the rest

Answer [eight questions](PRE-SUBMISSION-CHECKLIST.md#which-boxes-are-yours) to see which boxes of the checklist are yours, then do those. [Go/No-Go criteria](GO-NO-GO.md) says when the result is good enough to submit.

To have Launch Tower keep track of a release, run this from the `LaunchTower` folder on a Mac or Linux. It is optional, and it sends nothing to a store. It does not ask on the screen: it prints one line of JSON with the next round of questions, and you answer by running it again with `--answers-json`. The first question is your app's folder; after that it suggests answers from what it finds there. Each reply ends with a `next` line that says what to run. Most people let an AI coding tool run it and read the questions back to them, or use the Mac app, which shows the same questions as a form.

```
python3 delivery/launchtower.py start
python3 delivery/launchtower.py start --answers-json '{"repo": "/path/to/your/app"}'
```

### Come back after a break

Nothing is lost when you stop halfway.

| You stopped | Run this, or do this |
|---|---|
| While answering `start` | `python3 delivery/launchtower.py start` again. It prints the round you stopped at, with the saved answers kept; answer it with `--answers-json` as before. `python3 delivery/launchtower.py list` shows unfinished ones under `start_drafts` |
| After registering an app | `python3 delivery/launchtower.py resume`. It shows where each release stands and what is left |
| In the middle of the scan | Run the same scan again. It keeps no partial result |
| In the middle of the checklist | The page does not save your ticks. [Three ways to keep your place](PRE-SUBMISSION-CHECKLIST.md#how-long-it-takes-and-keeping-your-place) |

## If your situation is different

### You only have a phone

You can do steps 1 and 2, and read the whole checklist. The scan reads your app's source files with a terminal, so it needs a computer. If an online service built your app, ask it for the source code, or whether it uploads to the stores for you, and run the scan when you can borrow a computer.

### You use ChatGPT or another chat, not a coding tool

There is nothing to install in a chat. Use the [one time check](https://github.com/TaigaShinohara/LaunchTower#one-time-check-no-install) text. A chat that cannot open your files sees only what you attach, so its answer covers only that. Never attach passwords, API keys or signing keys.

### You were already rejected

Go straight to [the appeal playbook](MISTAKE-PATTERNS.md#the-appeal-playbook). It has [replies you can copy](MISTAKE-PATTERNS.md#replies-you-can-copy).

### You do not know a word, or you are stuck

Look the word up in [store and legal words](STORE-TERMS.md). For anything else, [ask a question](https://github.com/TaigaShinohara/LaunchTower/issues/new?template=question.md) in English or Japanese. It is public, so leave out passwords and the review account.
