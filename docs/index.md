---
title: App Store and Google Play rejection playbook
description: How to avoid common App Store and Google Play rejections. Rejection maps, a pre-submission checklist, privacy manifest and Data safety checks, app regulation deadlines, and a guard that runs before you submit.
---

# App Store and Google Play rejection playbook

**The short answer.** Many rejections trace back to a few documented causes. A demo account that does not work, a privacy declaration that does not match what the app and its SDKs really collect, missing in-app account deletion, digital goods sold outside in-app purchase, and an incomplete or placeholder build. This playbook maps documented rejection patterns to the rule behind each one and the fix, and ships a guard that flags selected risks in your project before you submit.

- **129 rejection patterns** with the guideline, how to detect it in your code, and the fix.
- **121 tracked deadlines** across 35 jurisdictions and platform scopes, including the EU AI Act, the Digital Services Act, COPPA and US state age laws.
- **A pre-submission guard** that runs locally or inside AI coding tools like Claude Code, Codex and Cursor.
- Free to read. Source on [GitHub](https://github.com/TaigaShinohara/LaunchTower).

## Start here

日本語で読む方は、[日本語の案内](ja.md)から始めてください。初めての提出と、リジェクトされた直後の手順があります。

First release? Follow [First steps](FIRST-STEPS.md), in order. It starts with the developer account, because that is the longest wait: enrollment can take weeks, and a new personal Google Play account needs 12 testers for 14 days in a row. If you stopped halfway, it also shows [how to pick up again](FIRST-STEPS.md#come-back-after-a-break).

| You are | Read this |
|---|---|
| Releasing for the first time | [First steps](FIRST-STEPS.md) |
| About to submit | [Pre-submission checklist](PRE-SUBMISSION-CHECKLIST.md) |
| Deciding whether to submit | [Go/No-Go criteria](GO-NO-GO.md) |
| Rejected on the App Store | [Apple rejection map](APPLE.md) |
| Rejected on Google Play | [Google Play rejection map](GOOGLE-PLAY.md) |
| Want to appeal | [Root causes and the appeal playbook](MISTAKE-PATTERNS.md) |
| Building a specific kind of app | [Rejection map by app type](BY-APP-TYPE.md) |
| Using Expo, React Native or Flutter | [Cross-platform frameworks](CROSS-PLATFORM-FRAMEWORKS.md) |

## Laws and deadlines

- [Accessibility for App Store and Google Play apps](ACCESSIBILITY.md). Nutrition Labels, TalkBack and VoiceOver, ADA Title II, the static scan.
- [EU rules for apps in 2026](EU-REGULATORY-2026.md). EU AI Act, Digital Services Act trader status, European Accessibility Act, DMA.
- [USA and worldwide rules](GLOBAL-REGULATORY-2026.md). COPPA, state app store accountability acts, UK, Australia, Brazil and more.
- [Regulatory timeline](REGULATORY-TIMELINE.md) and [ruling register](RULING-REGISTER.md).
- [Rule changes by date](PATTERN-CHANGES.md).
- [Platform mechanics](PLATFORM-MECHANICS-2026.md). Notarization, Android developer verification, target API level, Play Billing.

## Privacy, security and payments

- [Mobile privacy guide](MOBILE-PRIVACY-MONITOR-2026.md). Privacy manifests, App Tracking Transparency, Google Data safety.
- [Mobile security requirements](MOBILE-SECURITY-2026.md).
- [Loot boxes and gambling by country](GAMBLING-MATRIX.md).
- [Other app stores](OTHER-STORES.md).

## Frequently asked questions

**Why was my app rejected under Apple guideline 2.1?** The reviewer could not fully use the app. Usually a broken demo account, a backend that was down, placeholder content or an in-app purchase that did not load.

**Do I need a privacy manifest?** Yes, for iOS apps that call required-reason APIs. SDKs on Apple's list of commonly used SDKs must ship their own manifest, and signatures when used as binary dependencies. A missing API declaration triggers ITMS-91053 on upload, which is Apple's message that the app uses one of those APIs without giving a reason.

**Do I need in-app account deletion?** Yes. Apple requires deletion to start inside the app. Google requires an in-app path plus a web page where users can request deletion.

**Can I use Stripe instead of in-app purchase?** For physical goods and real-world services, yes. For digital goods it depends on the storefront. In-app purchase is the default, the EU allows alternative payment processing, and US link-out rules loosened in 2025.

**How many testers does a new Google Play account need?** Personal accounts created after 13 November 2023 need a closed test with at least 12 testers opted in for 14 days in a row before they can apply for production access.

**Does the EU AI Act affect my app?** Possibly. Article 50 transparency duties apply from 2 August 2026, and which ones bind you depends on whether you are a provider (you develop an AI system, or have one developed, and offer it under your own name) or a deployer (you use one under your own authority, other than privately). You can be both. The definitions are in [Article 3](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-3).

**A word you do not know?** See [store and legal words in plain language](STORE-TERMS.md).

**Still stuck?** [Ask a question here](https://github.com/TaigaShinohara/LaunchTower/issues/new?template=question.md), in English or Japanese. It is public, so leave out passwords and the review account. To look for an answer someone already got, search the [question index](questions.md). It points to the discussions of the upstream project, mjmirza/app-store-compliance, which Launch Tower is forked from.

## Run the guard

```bash
git clone https://github.com/TaigaShinohara/LaunchTower ~/repositories/LaunchTower
bash ~/repositories/LaunchTower/agent-os/hooks/launchtower-guard.sh "/path/to/your/app"
```

On Windows, or if a command does not start, see [First steps](FIRST-STEPS.md#step-3-scan-your-app), which also shows a sample run.

Replace `/path/to/your/app` with your app's folder. The scan does not install hooks or change your app. `BLOCKED` names critical findings to fix; `REVIEW` means high findings remain and the app is not ready to submit; `NOT CHECKED` means required checks did not finish; `CLEAR` means this static scan found no critical or high findings. After `CLEAR`, complete the [pre-submission checklist](PRE-SUBMISSION-CHECKLIST.md) for the listing, runtime and account checks. A clean code scan does not approve a submission.

For repeat scans before submit commands, optionally [install the hook for your AI coding tool](https://github.com/TaigaShinohara/LaunchTower#install-it-into-your-ai-coding-tool).

Maintained by [TaigaShinohara](https://github.com/TaigaShinohara). Forked from [mjmirza/app-store-compliance](https://github.com/mjmirza/app-store-compliance) by Mirza Iqbal, under the OpenRoots Agent License 2.3. Not affiliated with Apple or Google. App Store is a trademark of Apple Inc. Google Play is a trademark of Google LLC.

<script type="application/ld+json">
{"@context":"https://schema.org","@type":"SoftwareSourceCode","name":"Launch Tower","description":"Open playbook and pre-submission guard to stop App Store and Google Play rejections.","codeRepository":"https://github.com/TaigaShinohara/LaunchTower","programmingLanguage":["Shell","Python"],"author":{"@type":"Person","name":"Taiga Shinohara","url":"https://github.com/TaigaShinohara"},"license":"https://openroots.org/licenses/ora/2.3","isBasedOn":{"@type":"SoftwareSourceCode","name":"App Store Compliance Playbook","codeRepository":"https://github.com/mjmirza/app-store-compliance","author":{"@type":"Person","name":"Mirza Iqbal","url":"https://github.com/mjmirza"}},"keywords":"App Store rejection, Google Play rejection, app review guidelines, privacy manifest, Data safety, account deletion, EU AI Act, COPPA"}
</script>
