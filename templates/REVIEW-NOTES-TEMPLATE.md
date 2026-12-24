# Review Notes Template

Most recoverable App Store rejections come down to incomplete review notes. Copy the block below into the App Review Information notes field in App Store Connect, or into `metadata/review_information/notes.txt` for fastlane, and fill every section before you submit. All six sections matter for a new submission.

Adopted from the open source app-store-preflight-skills project (MIT), credited in `docs/CREDITS.md`.

## Before you fill it in

- **Make an account only for the review.** Do not use your own account or a customer's. Give it a new password that you use nowhere else, and put sample data in it, not real people's data.
- **Do not put the filled-in copy where others can see it.** No public repository, issue or chat. If you use `metadata/review_information/`, keep the password out of Git, for example by adding that folder to `.gitignore`. If a password was ever committed, change it. Deleting the file leaves it in the history.
- **Keep the login working until the review ends**, then change the password or close the account. [Apple](https://developer.apple.com/help/app-review/before-submitting-for-review/complete-review/) says a login that expires or changes before the review starts may be rejected. [Google Play](https://support.google.com/googleplay/android-developer/answer/15748846?hl=en) asks for reusable login details that need no one-time code.

### If you have no physical device

Section 1 asks for a recording made on a real phone or tablet. In this order:

1. Borrow one, or ask a tester who has one to install the test build (TestFlight, or a Google Play test) and record the screen.
2. If you cannot, record the simulator or emulator, and say so in section 1, for example "Recorded in the iOS Simulator. We tested on <device> through a tester." Write only what is true.

A simulator recording is weaker. It does not show the camera, notifications or real purchases as a user gets them, and the reviewer can still ask for a real device. We found no Apple page that says a simulator recording is enough, or that it is refused. One case is clear: an app that needs its own hardware must have a video, not a screen recording, of it working with a physical Apple device ([Apple](https://developer.apple.com/help/app-review/before-submitting-for-review/complete-review/)). The app itself still has to be tried on a real device before release (S-01 in the checklist).

## The template

```text
1. SCREEN RECORDING
Demo video URL: <paste link to a screen recording captured on a physical device, or say what it was recorded on>
The recording shows:
- App launch and onboarding
- Core feature 1
- Core feature 2
- Account registration, login, and account deletion (if the app has accounts)
- Purchase or subscription flow (if the app sells anything)
- User generated content posting, reporting, and blocking (if the app has UGC)
- Every permission prompt the app shows (location, camera, microphone, contacts)

2. APP PURPOSE
Problem it solves: <one or two sentences>
Value it provides: <who it is for and why it helps>

3. ACCESS INSTRUCTIONS AND TEST CREDENTIALS
Steps to reach the core features: <numbered steps>
Test account username: <demo_username>
Test account password: <demo_password>
Note: this account stays active and free of 2FA until <date at least two weeks out>.

4. EXTERNAL SERVICES
Service / Purpose
<e.g. Firebase Auth / user authentication>
<e.g. Stripe / payment processing>
<e.g. OpenAI API / AI feature>
<e.g. AWS S3 / media storage>

5. REGIONAL DIFFERENCES
<Either> This app works the same in every region.
<Or> These features vary by region: <list region and difference>

6. REGULATED INDUSTRY DOCUMENTATION (only if applicable)
<For health, finance, gambling, insurance, or legal apps, attach or link the licenses, permissions, or authorizations that let you operate.>
```

## For an app update

An update needs less, but it needs the right thing. State exactly what changed, and attach a screenshot of any new feature, any new purchase or restore or delete account control, and anything a reviewer must see to clear compliance. Keep the What's New text accurate per localization.
