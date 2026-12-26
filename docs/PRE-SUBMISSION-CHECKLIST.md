# Pre Submission Checklist

Run this before any upload to App Store Connect or the Play Console. Each item is phrased as a verifiable check. Every box ends in one of two states, checked or marked not applicable. An empty box is a release blocker, except a box marked (Advice).

A word you do not know is probably in [store and legal words](STORE-TERMS.md).

Not applicable is allowed one item at a time, and only with a one-line reason written next to the box, for example "N/A. no login, so no demo account" or "N/A. no in app purchases". The answer to one of the [questions below](#which-boxes-are-yours) is reason enough. An item with no reason counts as unchecked. Two items can never be marked not applicable, because every app has them:

- The privacy declaration matches what the app really collects at runtime, every SDK included.
- A privacy policy URL is published and reachable from inside the app.

## Step 2. Two checks, about five minutes

This is step 2 of [First steps](FIRST-STEPS.md). Step 1 is the developer account, because it is the longest wait. If you have one already, start here. These two stop most rejections on both stores.

- [ ] **F-01** If the app has a login: a working demo account with a live backend is in the review notes, and the login works today. No login? You do not need to add one. Write "N/A. no login" and go on.
- [ ] **F-02** The privacy declaration (Apple privacy labels, Google Data Safety form) matches what the app really collects at runtime, every SDK included.

Then answer the questions below, so you only read the boxes that are yours.

## Which boxes are yours

Answer these eight first. Mark the boxes in the last column N/A, with the answer as the reason. If you are not sure of an answer, keep the boxes.

| Question | If the answer is | You can mark these N/A |
|---|---|---|
| 1. Which store? | App Store only | All of Google Play (G), S-15, W-12, M-08 to M-15, R-05 to R-07 |
| | Google Play only | All of Apple (A), S-14, S-30, S-31, E-01, E-08, W-03, W-11, W-14, M-01 to M-07, R-01 to R-04 |
| 2. Is this the first release? | Yes | All of Updating (U) |
| 3. Can people log in or create an account? | No | F-01, S-05, S-12, S-13, S-25, A-08, M-18 |
| 4. Does it sell digital goods or subscriptions? | No | S-06, S-35 to S-38, A-19, G-07, E-08, E-09, W-04, W-11, W-12, M-11, R-08 |
| 5. Does it use generative AI, or send data to an AI service? | No | A-10, A-14, A-15, E-02 to E-06 |
| 6. Is it made for children, or does it knowingly collect data from under-13s? | No | G-10, W-01 |
| 7. Can people post content or message each other? | No | W-10, M-16, M-17 |
| 8. Which countries? | No EU country | All of EU (E) |
| | Not the country a W or M box names | That box |

Some boxes are only for special kinds of app. Read them if one of these is you, and mark them N/A if not: health or medical (W-07, M-14, A-16, R-05), finance, VPN or government (A-16, R-05), betting or real-money games (M-07, M-15), face, fingerprint or voice recognition (W-06), card payments for real goods (M-21), a Mac app sold outside the store (M-01).

## How long it takes, and keeping your place

The times are rough estimates for reading and answering, before you skip anything. Fixing what you find is extra. Stop after any section and come back another day.

| Section | Boxes | Count | About |
|---|---|---|---|
| [First two checks](#step-2-two-checks-about-five-minutes) | F-01 to F-02 | 2 | 5 minutes |
| [Shared](#shared-both-stores) | S-01 to S-38 | 38 | 40 minutes |
| [Apple](#apple-specific) | A-01 to A-31 | 31 | 30 minutes |
| [Google Play](#google-play-specific) | G-01 to G-10 | 10 | 10 minutes |
| [EU](#eu-specific-legal-layer-if-the-app-reaches-eu-users) | E-01 to E-09 | 9 | 15 minutes |
| [Global](#global-specific-usa-and-other-markets-if-the-app-reaches-those-users) | W-01 to W-14 | 14 | 20 minutes |
| [Platform mechanics](#platform-mechanics-gate-both-stores-if-the-item-applies) | M-01 to M-21 | 21 | 20 minutes |
| [Updating](#updating-a-published-app-skip-for-a-first-release) | U-01 to U-08 | 8 | 15 minutes |
| [Account readiness](#account-and-program-readiness-added-september-2026) | R-01 to R-08 | 8 | 10 minutes |

That is 141 boxes in all. Most apps skip many of them.

**This page does not save your ticks.** Pick one way to keep your place.

- Copy the file into your app's folder, and change `[ ]` to `[x]` as you go: `cp ~/repositories/LaunchTower/docs/PRE-SUBMISSION-CHECKLIST.md "/path/to/your/app/"`. Without a terminal, [open it on GitHub](https://github.com/TaigaShinohara/LaunchTower/blob/main/docs/PRE-SUBMISSION-CHECKLIST.md) and download it from there.
- On a phone, write the numbers in a note, for example "done to S-17".
- `python3 delivery/launchtower.py start` keeps its own answers and continues where you stopped (it prints its questions as JSON and takes answers with `--answers-json`). It tracks the release, not each box here.

Never write a password in the copy, the review account's included.

**Use the number when you ask for help**, for example "I am stuck on S-11". A number stays with its box. A new box gets the next free number.

## What the marks mean

| Mark | Meaning | Blocks a release |
|---|---|---|
| No mark, in F, S, A, G, M, U and R | The store asks for it, or skipping it is a known way to be rejected, to break the app or to expose users' data | Yes |
| No mark, in E and W, or (Law) elsewhere | A law, or a store rule that follows from one | Yes, where it applies |
| (Advice) | Worth considering for some apps. Neither the stores nor the OWASP baseline asks for it | No |

## Shared (both stores)

### Stability and completeness
- [ ] **S-01** The app launches and runs without a crash on a real device, on the oldest supported OS and the newest.
- [ ] **S-02** No placeholder text, lorem ipsum, dummy images, or temporary content anywhere in the build.
- [ ] **S-03** Every link, button, and navigation path works. No dead ends, no broken URLs.
- [ ] **S-04** The production backend is live and reachable for the entire review window.
- [ ] **S-05** A working demo account is provided, or a demo mode exists, for any feature behind login.
- [ ] **S-06** All in app purchases are live, visible, and complete a real transaction in the review build.
- [ ] **S-07** The review notes give the tap path to every feature behind login, region, or payment, so the reviewer never has to search.
- [ ] **S-08** The first launch works on the oldest and smallest device you support, signed out, on a slow network. A short screen recording of that first minute attached to the review notes answers most reviewer questions before they are asked.

### Privacy and data
- [ ] **S-09** A privacy policy is published, reachable from inside the app, and accurate.
- [ ] **S-10** Every data collection has user consent before it happens.
- [ ] **S-11** Every permission has a specific reason string that names the real feature using it.
- [ ] **S-12** Account creating apps offer in app account deletion.
- [ ] **S-13** Account deletion tested on a real device. Delete the account, wait for the completion time you tell users, then check that the account and its sessions are gone, that its data is deleted except what you disclose keeping (Apple allows records the law requires, Google Play also allows security, fraud-prevention, and regulatory records), and that signing in again does not bring the old account back.
- [ ] **S-14** Apple. A custom screen before a permission alert has one button titled Continue or Next, never Allow, and no Close or Cancel, unless the screen also collects legally required consent (Apple HIG Privacy, 5.1.1(iv)).
- [ ] **S-15** Google Play. A screen that explains a permission before the request lets the user decline, and the app keeps working without it (Android permission guidance).
- [ ] **S-16** Users can withdraw consent and the app still works for non core features.
- [ ] **S-17** Every third party SDK and its data behavior is known and declared.

### Mobile Security and Best Practices

The stores ask for the result, not for a method. Apple asks for "appropriate security measures" ([guideline 1.6](https://developer.apple.com/app-store/review/guidelines/#data-security)), and Google Play asks you to handle personal data securely and send it with modern cryptography, for example over HTTPS ([User Data policy](https://support.google.com/googleplay/android-developer/answer/10144311)). To decide which methods to require, this list follows the [OWASP mobile security profiles](https://mas.owasp.org/Profiles/):

- **Every app** (S-18, S-21, S-23, S-24 and S-25). OWASP's [baseline](https://mas.owasp.org/Profiles/MAS-L1/) covers keys, encryption in transit, backups, deep links and secrets inside the app. PKCE is required for app logins by [RFC 8252](https://www.rfc-editor.org/info/rfc8252/).
- **Apps with high-risk data or actions, such as health or money** (S-19 and the last part of S-25). OWASP asks for these in its [advanced profile](https://mas.owasp.org/Profiles/MAS-L2/).
- **(Advice)**, which does not block a release (S-20 and S-22). OWASP says that [leaving out jailbreak detection](https://mas.owasp.org/Profiles/MAS-R/) does not by itself create a weakness. Its advanced profile includes pinning, but Apple says that in most cases pinning ["is not necessary and should be avoided"](https://developer.apple.com/news/?id=g9ejcf8y).

The detail is in the [mobile security guide](MOBILE-SECURITY-2026.md).

- [ ] **S-18** **Secure Storage:** Sensitive items (session tokens, passwords, keys) are stored securely (iOS Keychain, or Android storage encrypted under an Android Keystore key) and never in plaintext files, plain SharedPreferences, or unencrypted local databases.
- [ ] **S-19** **Biometrics:** If Face ID, Touch ID or a fingerprint protects money, health data or another high-risk action, passing it unlocks a key in the Keychain or Keystore, rather than only returning yes or no, which can be bypassed. Otherwise write "N/A. biometrics protect nothing high-risk".
- [ ] **S-20** (Advice) **Jailbreak and Root Detection:** The app notices a jailbroken or rooted device (on Android, backed by Google Play Integrity) and limits what it offers there. Consider it if cheating, piracy or fraud would hurt the app.
- [ ] **S-21** **HTTPS only:** SSL/TLS cleartext traffic is completely disabled.
- [ ] **S-22** (Advice) **Certificate Pinning:** Leave it out unless a rule or your own risk review asks for it. If you do pin (SPKI hashes, a fingerprint of the server's public key), there is a backup pin and a plan for changing the server's key, because a wrong pin cuts the app off from its server.
- [ ] **S-23** **Backup Exclusion:** Login tokens, keys and sensitive files are excluded from iCloud and computer backups on iOS, and from Google Drive and device-transfer backups on Android.
- [ ] **S-24** **Deep Links:** If a link can open the app, whatever the link carries is treated as untrusted and checked before use, and links that log someone in or carry private data use Universal Links (iOS) or verified App Links (Android), not a custom scheme that another app can claim. No link opens the app? Write "N/A. no deep links".
- [ ] **S-25** **Login and Session:** A login through a browser or another service (OAuth, OIDC) uses PKCE (a one-time proof that stops a stolen login code from being reused), no client secret is inside the app, and logging out removes the login tokens from the device. If the app handles money, health or other high-risk data, that data is also unreadable after logout or when the session expires.

### Metadata and listing
- [ ] **S-26** The app name, description, and screenshots match what the app actually does.
- [ ] **S-27** Screenshots show the app in use, not a splash or login screen.
- [ ] **S-28** Screenshots are captured from this build on every device family you support, iPad included if the app runs on iPad.
- [ ] **S-29** Every price shown in a screenshot, preview, or description matches the price the store and your backend charge today.
- [ ] **S-30** App previews use only screen captures of the app itself, no filmed hands and no footage from outside the app (Apple 2.3.4). Developers report rejections for previews wrapped in device frames, so leave them out.
- [ ] **S-31** Creative assets (product page header, search result art) show the app or its brand, suit all audiences, and carry no prices, discounts, unverifiable claims, or references to other apps (Apple 2.3.14, 16 October 2026).
- [ ] **S-32** No keyword stuffing in the name, subtitle, or description.
- [ ] **S-33** The age or content rating questionnaire is answered honestly.
- [ ] **S-34** No references to the other platform or to alternative marketplaces.

### Monetization
- [ ] **S-35** Digital goods use the official store billing.
- [ ] **S-36** Subscription terms, renewal, charges, and cancellation are disclosed before purchase.
- [ ] **S-37** Free trial or intro offer wording shows only to users who are still eligible (StoreKit 2 `isEligibleForIntroOffer`), and states what is charged after the trial.
- [ ] **S-38** Loot boxes or random rewards disclose odds before purchase.

## Apple specific

- [ ] **A-01** Notes for Review explains every non obvious feature and every in app purchase.
- [ ] **A-02** Every count in the listing and on the screenshots ("102 samples", "5 languages") matches the app. `python3 scripts/metadata-audit.py <dir> --claims-from <screenshot copy file>` lists them as `BOTH-LISTING-COUNT-CLAIM`; count the real number in the source and fix the text or the image.
- [ ] **A-03** Every listing language has its own text. A directory audit (`python3 scripts/metadata-audit.py <dir>`) lists a field that holds the same text as a locale of another language as `BOTH-LISTING-UNTRANSLATED` (the name, URLs and text with no letter are left out); translate it, or confirm it is meant to stay in that language.
- [ ] **A-04** For a first submission, Notes for Review covers all six sections of `templates/REVIEW-NOTES-TEMPLATE.md`: a screen recording captured on a physical device ([no device?](https://github.com/TaigaShinohara/LaunchTower/blob/main/templates/REVIEW-NOTES-TEMPLATE.md#if-you-have-no-physical-device)), the app's purpose, access steps and test credentials, external services, regional differences, and regulated industry documentation (write "not applicable" when none). `scripts/metadata-audit.py` checks that each section appears (`APPLE-2.1-REVIEW-NOTES-INCOMPLETE`); it cannot check that the recording exists or is good, so confirm that yourself.
- [ ] **A-05** No hidden, dormant, or undocumented feature, and no remote flag that turns on functionality App Review did not see (Apple 2.5.19, bait-and-switch, 16 October 2026).
- [ ] **A-06** Privacy nutrition labels match the app's real data collection and the SDKs.
- [ ] **A-07** App Tracking Transparency prompt is implemented before any cross app tracking.
- [ ] **A-08** Third party social login is paired with an equal privacy preserving alternative such as Sign in with Apple.
- [ ] **A-09** No private APIs, no deprecated frameworks, current OS support.
- [ ] **A-10** Image Playground. No call to ImageCreator. Apple is discontinuing that class, and it will no longer work in iOS 27, iPadOS 27, macOS 27, and visionOS 27 or later. Present the Image Playground sheet (ImagePlaygroundViewController or imagePlaygroundSheet), or use another image generation service ([Apple, 11 June 2026](https://developer.apple.com/news/?id=dz9wvq0r), [ImageCreator](https://developer.apple.com/documentation/imageplayground/imagecreator)).
- [ ] **A-11** No downloaded code that changes app features. Server side changes are data, not code.
- [ ] **A-12** Background modes declared match what the app actually does.
- [ ] **A-13** The new age rating questionnaire (13 plus, 16 plus, 18 plus) is answered for every app.
- [ ] **A-14** Any AI feature that can produce sensitive content has an age restriction.
- [ ] **A-15** Any personal data shared with a third party AI has a consent modal naming the provider and data types.
- [ ] **A-16** Regulated category apps are submitted under the legal entity and geo restricted where required.
- [ ] **A-17** App name is 30 characters or fewer.
- [ ] **A-18** App Review contact phone number is in international format with the country code, for example +852, not digits only.
- [ ] **A-19** The first consumable, first non-consumable, first auto-renewable subscription, and first non-renewing subscription are each submitted together with a new app version, never added on their own to an already approved version.
- [ ] **A-20** The build meets the SDK floor. the 26 SDKs today, the 27 SDKs from April 2027.
- [ ] **A-31** Deployment target. Every shipped iPhone and iPad configuration targets iOS 13 or later now, and iOS 15 or later for uploads from April 2027 ([Apple](https://developer.apple.com/app-store/submitting/)).

### Apple screenshots (only the devices your app supports)

Check the boxes for the devices your app runs on and mark the others N/A. Each device size takes 1 to 10 images. Check the sizes against the current App Store Connect specification page (read 10 December 2026). Launch Tower judges this from each image's pixel size (`required_sizes` in the screenshots check, iOS and macOS releases).

- [ ] **A-21** iPhone. At least one for iPhone with Dynamic Island (medium display).
- [ ] **A-22** iPad, if the app supports iPadOS. At least one iPad 13 inch screenshot.
- [ ] **A-23** Mac. One of the four 16:10 Mac sizes.
- [ ] **A-24** Apple TV. One Apple TV size.
- [ ] **A-25** Apple Vision Pro. The Apple Vision Pro size.
- [ ] **A-26** Apple Watch. One Apple Watch size, used consistently across every localization.

### iPhone Duo (if you build with the iOS 27.1 SDK or later)

Skip this part if you build with an older SDK, or the app does not run on iPhone. The app still runs on iPhone Duo, without using the whole screen. You do not need to own the device: the checks use the simulator in Xcode 27.1. Look again before April 2027, when Apple starts to require the screenshots ([Apple](https://developer.apple.com/news/?id=kkphp5qo)).

- [ ] **A-27** iPhone Duo (APPLE-IPHONE-DUO-LAUNCH, ships 23 October 2026). Built with Xcode 27.1 and the iOS 27.1 SDK, and checked in the Duo simulator on the outer display, the inner display open, and the inner display partially folded, in each rotation.
- [ ] **A-28** iPhone Duo screenshots uploaded in App Store Connect (accepted since 5 October 2026, they earn the optimized for iPhone Duo badge). From April 2027 they are required for any app using the iOS 27.1 SDK or later (APPLE-IPHONE-DUO-SCREENSHOTS-REQ).
- [ ] **A-29** iPhone Duo layout. Layout comes from size classes and scene bounds, never `userInterfaceIdiom`, `UIInterfaceOrientation`, or fixed screen sizes. Custom views stay clear of reserved regions (cameras and the fold).
- [ ] **A-30** iPhone Duo bars. Navigation bars, toolbars, and tab bars come from the system navigation containers, and every toolbar item has both an icon and a title so it can present vertically.

## Google Play specific

- [ ] **G-01** The Data Safety form matches the app's real runtime data behavior, including every SDK. This is the top rejection cause.
- [ ] **G-02** Every sensitive permission has a qualifying core use case and the required declaration.
- [ ] **G-03** Background location, all files access, SMS, call log, and AccessibilityService each map to a visible core feature, or are removed.
- [ ] **G-04** The app targets the current required Android API level.
- [ ] **G-05** From April 2027 the app meets adaptive Tier 3 on foldables (fills the screen, keeps state across rotation, fold, and resize, and supports multi-window) and the listing adds 3 foldable screenshots: one 1:1 unfolded inner display, one 4:3 unfolded inner display, and one 10:16 portrait folded outer screen, on top of the phone screenshots. A game supplies them in its primary orientation. Games add the screenshots from April 2027 and meet Tier 3 (Ready) from August 2027.
- [ ] **G-06** For a new personal developer account, the closed test of at least 12 testers over 14 consecutive days is complete.
- [ ] **G-07** Play Billing is used for in app digital goods.
- [ ] **G-08** The IARC content rating questionnaire is complete.
- [ ] **G-09** The listing makes no claim the app cannot deliver.
- [ ] **G-10** Apps for children follow the Families policy and use only Families certified ad SDKs.

## EU specific (legal layer, if the app reaches EU users)

**Not releasing there?** You choose the countries in App Store Connect and Play Console, and `python3 delivery/launchtower.py start` asks for them too. If no EU country is selected, mark this whole section "N/A. not released in the EU". The law of the country you work from still applies to you.

Passing App Review does not make an app EU-legal. The full hard rules and sources are in the [EU regulatory guide](EU-REGULATORY-2026.md).

- [ ] **E-01** DSA trader status is declared and verified in App Store Connect. A missing declaration removes the app from the EU App Store (Apple enforced 17 February 2025).
- [ ] **E-02** Any AI feature reaching EU users shows an in-app notice that the user is interacting with AI, at or before first interaction (EU AI Act Article 50(1), in force 2 August 2026).
- [ ] **E-03** AI-generated audio, image, video, or text carries a machine-readable and visible AI-generated marking (Article 50(2) and 50(4)).
- [ ] **E-04** A short AI-literacy record exists for the team building or operating the AI feature (Article 4, live since 2 February 2025).
- [ ] **E-05** No prohibited AI practice ships (manipulation, banned emotion inference, biometric categorisation) (Article 5, live since 2 February 2025).
- [ ] **E-06** Personal data shared with a third-party AI has a consent modal naming the provider and data types, shown before data leaves the device (Apple Guideline 5.1.2(i), 13 November 2025).
- [ ] **E-07** The app meets EN 301 549 (the European accessibility standard) and WCAG 2.1 AA and publishes its Annex V accessibility information in the terms and conditions or an equivalent document (European Accessibility Act, Directive (EU) 2019/882 Article 13(2), in force 28 June 2025). VoiceOver labels, Dynamic Type, contrast, and Reduce Motion are covered.
- [ ] **E-08** If the app offers alternative payments or out-of-app offers in the EU, the StoreKit External Purchases or Offers Entitlement is declared, the disclosure sheet is wired, In-App Purchase (when offered) is shown at the same time and at least as prominently, the chosen options stay in place for 12 months, and monthly reporting is wired (DMA, Attachment 14 terms from 1 October 2026).
- [ ] **E-09** Minors are protected on EU alternative payments. Kids category apps and users under the storefront's parental-consent age (13, or higher where set) get alternative processing only behind a parental gate. A Kids category app cannot offer an out-of-app purchase on a website, and users under that age see no out-of-app offers at all. Older minors get both only behind a parental gate.

## Global specific (USA and other markets, if the app reaches those users)

**Not releasing there?** You choose the countries in App Store Connect and Play Console, and `python3 delivery/launchtower.py start` asks for them too. Then mark the boxes for the countries you left out as N/A. The age rating box (W-03) stays, because it applies to every App Store app. The law of the country you work from still applies to you.

The full hard rules and sources are in the [global regulatory guide](GLOBAL-REGULATORY-2026.md). This is legal, on top of App Review. Several dates are under active litigation, so re-verify each against the cited source.

- [ ] **W-01** Child-directed or under-13 data. COPPA verifiable parental consent, a separate opt-in for ad or third-party disclosure, a written retention policy and a written security program (general compliance date 22 April 2026).
- [ ] **W-02** US state App Store Accountability Acts (Utah, Texas, Louisiana, Alabama). the app requests an age category from the store, confirms parental consent for a minor, and re-requests on a major change, wired through the Declared Age Range API (iOS) or the Play Age Signals API (Android, ensuring strict ToS compliance prohibiting ads, marketing, user profiling, or analytics use of age data).
- [ ] **W-03** Age rating set to 4-plus, 9-plus, 13-plus, 16-plus, or 18-plus, never Unrated, questionnaire re-answered by 31 January 2026.
- [ ] **W-04** US storefront external links are allowed with no entitlement and no disclosure sheet, no in-app alternative payment, and the commission question is treated as unsettled.
- [ ] **W-05** California and US state privacy. a privacy policy, notice at collection, know, delete, correct, "Do Not Sell or Share", "Limit Use of Sensitive PI", and honoring Global Privacy Control.
- [ ] **W-06** Biometric. written consent before capture, a public retention and destruction schedule, and no sale (Illinois BIPA, Texas CUBI).
- [ ] **W-07** Health app. the HIPAA gate, else the FTC Health Breach Notification Rule with a 60-day breach notice.
- [ ] **W-08** 18-plus download gating handled for Brazil, Australia, and Singapore for the Apple block of 24 February 2026, and Google Play's Digital ECA age-assurance rollout for Brazil via the Play Age Signals API starting 17 March 2026.
- [ ] **W-09** UK Online Safety Act Highly Effective Age Assurance and the Children's-Code defaults for a likely-child service.
- [ ] **W-10** Australia under-16 age assurance for an age-restricted social media platform.
- [ ] **W-11** South Korea, Apple. a Korea-only binary with an approved payment provider if alternative billing is used.
- [ ] **W-12** South Korea on Google Play, from 31 December 2026. Linking users to an external payment page is on Play's published schedule, and a service fee still applies. Confirm the fee tier (new or existing install, one-time or subscription, Play Billing or external link, first 1 million US dollars) and enroll in the [billing choice program](https://support.google.com/googleplay/android-developer/answer/17161464?hl=en), with its APIs, 24-hour transaction report, and a choice that includes Google Play Billing, before you ship the link ([lower service fees](https://support.google.com/googleplay/android-developer/answer/16954621?hl=en), [Korea alternative billing](https://support.google.com/googleplay/android-developer/answer/11222040?hl=en)). The commission order is in the [global regulatory guide](GLOBAL-REGULATORY-2026.md).
- [ ] **W-13** China MIIT app filing with a local entity, plus PIPL and a Banhao license for a game.
- [ ] **W-14** China mainland App Store. On App Compliance, an Account Holder or Admin answers AI-Generated or Synthetic Content and Security Assessment for every app on that storefront, including No when the feature is absent, disabled, or geoblocked. A Yes answer includes the approved filing number and registered filing name, an authorization or usage agreement when someone else's technology powers the AI feature, and, for a Security Assessment, a National Internet Security Management Service Platform screenshot showing pass plus the report with the company seal. Existing apps must be completed and verified by 31 January 2027 to remain available. The app can release in other regions while China mainland stays unavailable until verification succeeds ([Apple](https://developer.apple.com/help/app-store-connect/manage-compliance-information/view-china-mainland-compliance-information/)).

## Platform mechanics gate (both stores, if the item applies)

The full detail with dated sources is in the [platform mechanics guide](PLATFORM-MECHANICS-2026.md). These are current, common, blocking causes the base maps did not carry.

Apple.

- [ ] **M-01** macOS app distributed outside the Mac App Store is Developer ID signed with the hardened runtime, notarized with `notarytool`, and stapled with `stapler`. (Notarized means checked by Apple.)
- [ ] **M-02** Not a thin wrapper (Guideline 4.2) and not a duplicate, clone, or un-differentiated saturated-category app (Guideline 4.3, tightened June 2026).
- [ ] **M-03** Reader app using the External Link Account Entitlement meets every 3.1.3(a) condition and link rule, and offers no in-app purchase while the entitlement is used.
- [ ] **M-04** (Law) France ANSSI encryption declaration uploaded in App Store Connect if the app uses non-exempt encryption and ships on the French App Store.
- [ ] **M-05** App Store Connect content-rights question answered, with proof of rights available for any third-party content.
- [ ] **M-06** visionOS App Motion declared, and watchOS and tvOS built with the platform-26 SDK and Xcode 26 by 28 April 2026.
- [ ] **M-07** Fixed-odds betting apps distributed in Brazil provide a valid Secretariat of Prizes and Bets (SPA) license in the App Review Information, set the Brazil age rating to A18 via the questionnaire, and are submitted under a new app version for verification (since May 8, 2026).

Android.

- [ ] **M-08** Developer identity verified if the app is distributed to Brazil, Indonesia, Singapore, or Thailand (required since 30 September 2026), and every Play package name registered in Play Console. The global rollout begins in January 2027 (month only, tracked as 1 January 2027) with Google Play, Galaxy Store, Honor, Oppo, Xiaomi, Transsion, and Vivo, then expands over several months. A limited distribution account shares to 50 authorized devices.
- [ ] **M-09** Every foreground service (work that keeps running behind a notification) declares `foregroundServiceType` in the manifest with the matching permission, and each type is declared in the Play Console with a demo video.
- [ ] **M-10** No SafetyNet Attestation. attestation uses the Play Integrity API, verified server-side.
- [ ] **M-11** Play Billing Library at version 8 or later (required for new apps and updates since 31 August 2026, extension available to 1 November 2026), and digital goods route through Play Billing.
- [ ] **M-12** `targetSdkVersion` at least 36 for new apps and updates (required since 31 August 2026, extension available to 1 November 2026). Wear OS and Android Automotive OS at least 35, Android TV and Android XR at least 34.
- [ ] **M-13** No unexpected launch-time or mid-task full-screen interstitial, and every interstitial is closable by 15 seconds.
- [ ] **M-14** Health app has the Health Apps Declaration, a core-function justification per Health Connect permission, the migrated Organization Account, and the correct medical-device label or disclaimer.
- [ ] **M-15** Real-money game apps in supported countries have the required licenses or self-declarations, geo-restrictions, age-gating, and comply with any relevant Play Age Signals API terms.

Cross-cutting.

- [ ] **M-16** (Law) A US-facing UGC app has a documented NCMEC CyberTipline report path on actual knowledge and a 1-year preservation policy.
- [ ] **M-17** A UGC or social app has a content filter, in-app report and block, published contact, and 24-hour remove-and-eject (Apple 1.2), plus the Google Play Child Safety Standards items for the Social and Dating categories.
- [ ] **M-18** Account-creating app has both an in-app account-and-data deletion flow and a publicly reachable web deletion URL, declared.
- [ ] **M-19** (Law) Not on the OFAC SDN list (the US list of people and companies US persons may not deal with), and country availability excludes the embargoed territories.
- [ ] **M-20** (Law) Releasing in Syria. EAR jurisdiction, classification, and the license exception or license relied on are documented (15 CFR 746.9).
- [ ] **M-21** (Law) Non-store card payments for real goods implement PSD2 SCA and 3D Secure in the EU or UK, store no card number, and identify the correct PCI SAQ (the card industry self-assessment form that fits how the app takes payments).

## Updating a published app (skip for a first release)

`python3 delivery/launchtower.py update` tracks these per version and blocks review preparation until they are resolved. See `data/update-checks.json`.

- [ ] **U-01** Listing text, screenshots, review contact and review notes were read from the store screen and none is left over from the previous version.
- [ ] **U-02** Screenshot slots that are required today were confirmed before capturing, and the previous images were replaced slot by slot.
- [ ] **U-03** The published privacy answers and content-rights answer still match what this version sends and bundles.
- [ ] **U-04** Every unanswered age-rating question, declaration and notice on the version and app pages was found before "Add for Review", including ones the page calls optional.
- [ ] **U-05** Purpose strings, entitlements and permissions were compared with the published commit, and every removal or addition is intended.
- [ ] **U-06** A migration test from the published storage format passes, and an empty or denied read never overwrites saved data.
- [ ] **U-07** The published store version was installed on a device, given data, and updated in place without deleting it. Data survived a restart.
- [ ] **U-08** Changes an existing user will notice (onboarding shown again, renamed records) are intended.

## The two checks that prevent the most rejections

Two checks stop the majority of rejections across both stores. A working demo account with a live backend, and a privacy declaration that matches actual runtime behavior including SDKs. If you verify nothing else, verify these two.

## Account and program readiness (added September 2026)

The checks above assume the developer account can submit. In 2026 that assumption fails often enough to plan for.

- [ ] **R-01** Apple Developer Program membership shows Active, not Pending. Enrollment and identity verification are taking two to six weeks, the ID upload link has failed for some accounts, and Developer Support replies take days. Enroll six weeks before the first submission ([Apple Developer Forums](https://developer.apple.com/forums/thread/817247), [thread 816626](https://developer.apple.com/forums/thread/816626)).
- [ ] **R-02** Every Apple Developer Program License Agreement update and attachment is accepted by the Account Holder. Attachment 12 (Brazil) was due 6 July 2026, Attachment 14 (EU) before 1 October 2026.
- [ ] **R-03** Any individual-to-organization migration was started a quarter ahead (a 61-day open migration was reported on 1 September 2026).
- [ ] **R-04** The social media capability question is answered in App Store Connect before uploading a new version.
- [ ] **R-05** Google Play account type is Organization with a D-U-N-S number if the app is financial, health, VPN, or government (30 September 2026).
- [ ] **R-06** Every distributed Play package name is registered for Android developer verification (30 September 2026).
- [ ] **R-07** Play content rating questionnaire is complete and current (unrated apps are not allowed).
- [ ] **R-08** If enrolled in US alternative billing or external links, transaction reporting is wired for 1 October 2026.

