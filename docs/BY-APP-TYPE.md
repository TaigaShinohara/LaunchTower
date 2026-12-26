# Rejection Map by App Type

A games app and a finance app fail review for very different reasons. This doc routes each app type to the guidelines that actually hit it, so you check the right things instead of all things. Adopted from the structure of the most popular open source preflight skill. Run the universal set for every app, then the set that matches your app type. The other sections are not yours, so skip them.

### Find your kind of app

Every app reads [Universal](#universal-every-app). Then read the sections in your row. If your app fits two rows, read both.

| Your app | Read these sections | Also check |
|---|---|---|
| Dating | [Social](#social-and-user-generated-content), [Subscriptions](#subscriptions-and-in-app-purchase) if you sell a plan | Apple 4.3(b) names dating as a well established kind of app and does not accept a new one unless it offers a meaningfully different or improved experience. Google Play asks Social and Dating apps for [child safety standards](PLATFORM-MECHANICS-2026.md#32-ugc-minimum-requirements-and-child-safety-standards-store) |
| Shopping, food delivery, booking, rides | Universal is enough unless you also sell digital items | Physical goods, and services used outside the app, are paid by card or Apple Pay, not in app purchase. Apple 3.1.3(e). Reviews and chat between users bring in [Social](#social-and-user-generated-content) |
| Video, music, books, news | [Subscriptions](#subscriptions-and-in-app-purchase) | [Reader app rules](PLATFORM-MECHANICS-2026.md#13-reader-apps-the-external-link-account-entitlement-guideline-313a) if people open content they bought elsewhere. You need the rights to what you stream, and authorization to save media from services such as YouTube. Apple 5.2.3 |
| Education, language learning | [Subscriptions](#subscriptions-and-in-app-purchase) if you sell lessons, [Kids](#kids-category-and-families) if children use it | A live lesson between two people may be paid outside in app purchase. One teacher to several students may not. Apple 3.1.3(d) |
| Productivity, notes, calendar, tools | [Subscriptions](#subscriptions-and-in-app-purchase) if you sell a plan | A simple app is at risk under Apple 4.2 and 4.3. See [minimum functionality](PLATFORM-MECHANICS-2026.md#12-guideline-42-minimum-functionality-and-43-spam-or-duplicate-hard-top-rejection-bucket) |
| Chat, community, photo or video sharing | [Social](#social-and-user-generated-content) | |
| A chatbot, or an image or text generator | [AI](#ai-and-generative-apps), and [Social](#social-and-user-generated-content) because the output needs moderation | [Which EU AI Act duties are yours](EU-REGULATORY-2026.md#15-provider-versus-deployer-scope-the-obligation-correctly) |
| Fitness, diet, sleep, medical | [Health](#health-fitness-and-medical) | |
| Bank, budget, loans, trading, crypto | [Finance](#crypto-finance-and-trading) | |
| Game | [Games](#games), and [Kids](#kids-category-and-families) if it is made for children | |
| Anything for children | [Kids](#kids-category-and-families) | |
| Mac app | [macOS](#macos-and-the-mac-app-store) | |
| VPN, ad blocker, network tool | [VPN](#vpn-and-networking) | |

Your kind is not here? Read Universal, then add a section for each thing your app does: sells something, lets people post, uses AI, handles health or money. The Apple rules in this table were read in the [App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/) on 24 December 2026.

## Universal. Every app

- Stability. No crashes, broken links, or placeholder content. Apple 2.1, Google spam and minimum functionality.
- Demo account and live backend. A working demo account, no 2FA the reviewer cannot pass, a backend that stays up. Apple 2.1.
- Review notes. A screen recording or path for every non obvious feature, the app purpose, test credentials, external services, regional notes, and any regulatory document. Apple 2.1.
- Privacy policy. Published, reachable in the app, accurate. Apple 5.1.1, Google User Data.
- Permissions. Each sensitive permission traces to a visible core feature with a specific reason string. Apple 5.1.1, Google permissions policy.
- Privacy manifest. iOS PrivacyInfo.xcprivacy with approved reason codes, and every SDK ships its signed manifest. Apple upload enforcement.
- Data declaration. Apple privacy labels and Google Data Safety match real runtime behavior including SDKs.
- Metadata. Accurate name, screenshots of the app in use, no other platform mentions, no Apple device images in the icon, no device frames in the preview video. Apple 2.3, 5.2.5.
- Account deletion. Genuine in app deletion for any account creating app, not a deactivate or a web form. Apple 5.1.1(v), Google account deletion.
- Export compliance. ITSAppUsesNonExemptEncryption set so the build does not stall.

## Subscriptions and in app purchase

- All digital goods through Apple in app purchase and Google Play Billing. Apple 3.1.1.
- Subscriptions show real ongoing value, clear terms, and the actual billed amount at least as prominent as the per month figure. Apple 3.1.2.
- Terms of Use or EULA and Privacy Policy links present in the app and the metadata. Apple 3.1.2.
- Restore Purchases control for non consumables. Apple 3.1.1.
- Loot boxes and random rewards disclose odds before purchase. Apple 3.1.1, Google random items disclosure.
- Physical goods use external payment, not in app purchase. Apple 3.1.3(e).

## Social and user generated content

- A EULA with zero tolerance for objectionable content, that users must agree to.
- Content filtering, a report mechanism, and the ability to block abusive users.
- The developer acts on an objectionable content report within 24 hours by removing the content and ejecting the user. Apple 1.2.
- Published contact information.
- For AI generated output, the same moderation applies. The model is a content source. Apple 1.2 and Google AI Generated Content.
- China mainland App Store. An app that enables end-to-end encrypted instant messaging there answers the Security Assessment declaration on App Compliance, including No when that feature is absent, disabled, or geoblocked. The evidence, the failure mode, and the 31 January 2027 date for existing apps are in the AI and generative apps section and in docs/GLOBAL-REGULATORY-2026.md section 3.9.

## Kids category and families

- COPPA, GDPR, and local child law. Under 13 is the COPPA threshold. Persistent identifiers are personal information for a child.
- No third party analytics or behavioral ads. Use only a self certified ads SDK in the families program.
- A valid parental gate for links and purchases, and a neutral age screen for a mixed audience.
- Verifiable Parental Consent where data is collected, which is more than a parental gate. Apple 5.1.4, Google Families.

## Health, fitness, and medical

- Validated health claims only. No unproven measurement from device sensors. Apple 1.4.1.
- Health data never used for advertising, marketing, or data mining. Apple 5.1.2(vi), 5.1.3.
- Informed consent and an ethics review for research apps.
- Special category data under GDPR Article 9 needs explicit consent.
- A medical or regulated entity submits, not an individual. Apple 5.1.1(ix).

## Games

- In app purchase for all digital goods and currency. No external funding of real money play. Apple 3.1.
- Loot boxes and gacha disclose odds before purchase. Google requires a random items disclosure.
- Real money gaming is licensed, geo restricted, free to download, with official rules. Apple 5.3.
- Simulated gambling and social casino is a separate category with its own rating.
- Accurate age rating for the content and any chance mechanics.
- For the per country loot box and gambling rules, see docs/GAMBLING-MATRIX.md.

## macOS and the Mac App Store

- Proper sandboxing and the macOS file system rules. Apple 2.4.5(i).
- Packaged with Xcode, self contained, no third party installer. Apple 2.4.5(ii).
- No auto launch, no Dock icon added without consent, no desktop shortcut left behind. Apple 2.4.5(iii).
- No downloading standalone apps, kexts, or code that adds features. Apple 2.4.5(iv).
- No root escalation or setuid. No custom license key or copy protection screen. No non App Store update mechanism. Apple 2.4.5(v) through (vii).
- Runs on the current shipping OS. Apple 2.4.5(viii).

## AI and generative apps

- AI generated content counts toward the age rating, and a model that can produce sensitive content needs an age restriction. Apple 2026 rules.
- EU AI Act Article 111(4). A system that generates synthetic audio, image, video or text and was placed on the market before 2 August 2026 complies with Article 50(2) machine-readable marking by 2 December 2026.
- EU AI Act Article 5(1)(ba), (bb), (1a) and (1b), from 2 December 2026. Placing on the market or putting into service is prohibited only where generation or manipulation of non-consensual intimate material, or of child sexual abuse material or performance within Directive 2011/93/EU Article 2(c) and (e), is the intended purpose, or is a reasonably foreseeable and reproducible outcome and the system lacks reasonable and adequate safeguards to reliably prevent it and to correct observed or reported misuse. Use is prohibited only where the deployer uses the system for that purpose. A change that does not increase the exposure of depicted intimate parts or alter the nature of depicted sexually explicit activities is not manipulation under point (ba).
- EU AI Act Article 4, replaced 27 July 2026. Providers and deployers take measures to support the development of AI literacy of the people who operate or use the system on their behalf. The duty does not require guaranteeing any specific level of AI literacy of any individual.
- A consent modal naming the AI provider and the data types before any personal data is sent to a third party AI. Apple 5.1.2, enforced since late 2025.
- Moderation, reporting, and blocking on AI output, the same as user content. No NSFW, deepfake, face swap, or undress generation.
- Self harm and crisis safeguards for a companion or character AI.
- Colorado HB26-1263, from 1 January 2027. It covers an operator, meaning a person or entity that develops and makes publicly available, or offers to a consumer, an artificial intelligence system that is accessible to the general public and primarily simulates human conversation. There is no size threshold. It excludes, among others, tools primarily designed for shopping or customer support, tools primarily designed and marketed for commercial use by business entities for business operations, video game features limited to dialogue about the game, and a feature inside another app, where neither the app nor the feature is itself such a service, that is not designed to simulate emotional companionship or encourage emotionally dependent interaction. For every user, estimate age by a commercially reasonable or generally accepted method, disclose that the service is artificial intelligence at the start of the first interaction each day, at least every three hours or persistently, and when asked, keep a self-harm protocol with a crisis referral and escalation procedures, and do not present an output as a listed licensed professional's. For a known minor, which includes a user whose estimated age is under 18, add the minor's own disclosure, the sexual-content and emotional-dependence limits, no rewards at unpredictable intervals to encourage engagement, Colorado Privacy Act compliance, and privacy and account tools for the minor and a parent or guardian. Report to the Attorney General every year, first on or before 1 July 2027. The rules, 4 CCR 904-6, take effect on 14 January 2027. The Attorney General enforces, with a civil penalty of up to 20,000 dollars per violation, or 50,000 dollars where the person is 60 or older. Section 6-1-1710 from 1 January 2027. Full list in docs/GLOBAL-REGULATORY-2026.md section 2.5. Source. [HB26-1263](https://leg.colorado.gov/bills/hb26-1263).
- Not a thin wrapper over a third party model with no added value. Apple 4.2 and 4.3.
- In a China storefront, references to external AI services such as ChatGPT or Gemini can trigger a regional rejection.
- China mainland App Store. Every app on that storefront answers both App Compliance declarations, including an app that selects No because the feature is absent, disabled, or geoblocked there. The role is Account Holder or Admin, under General. AI-Generated or Synthetic Content covers services such as AI chatbots, image or video generation, and voice and face alteration. A Yes answer needs the approved filing number and registered filing name. If someone else's technology powers the feature, the authorization or usage agreement names the registered foundation model or algorithm and its filing number, names you or your organization as the authorized party, and names an authorizing entity that matches the Cyberspace Administration of China approval registry. Security Assessment covers features such as distributing that content or end-to-end encrypted instant messaging. A Yes answer needs a National Internet Security Management Service Platform screenshot showing the app name, the provider name, and pass or passed review, plus the report with the app name, the provider name, and the company seal or chop. Statuses are Missing Info, Pending Verification, Verification Failed, and Active. If verification fails, the app ships in other selected regions and stays off the China mainland store until a corrected declaration is reviewed with the next version and accepted. Existing apps must be completed and verified by 31 January 2027 to stay available. Source. [Apple, China mainland compliance](https://developer.apple.com/help/app-store-connect/manage-compliance-information/view-china-mainland-compliance-information/).
- A reviewer demo account needs a high or unlimited quota so the feature can be exercised.

## Crypto, finance, and trading

- A finance app is submitted by the company legal entity, not an individual account. Apple 5.1.1(ix) and PLA 1.2.
- Licensing where required, and geo restriction to licensed regions.
- No personal loans over 36 percent APR or under 60 day terms. Apple 3.2.2(ix).
- No binary options, and CFD or FOREX needs proper licensing. Apple 3.2.2(viii).
- NFT purchases through in app purchase, no external buttons or links to buy NFTs.
- Crypto exchange apps come from a licensed exchange in the regions offered.

### Google Play

- Declare the app under App Content, in the Financial Features Declaration, as a cryptocurrency exchange, a software wallet, or both.
- Google Play lists the licence or registration it requires for 14 countries and regions, including the United States, the European Union, Japan and the United Kingdom.
- Without the licence for a listed place, pick the matching Additional Option on the declaration, or do not offer the app there.
- The country table, the options and the documents Google Play may ask for are in [Google Play crypto rules by country](https://github.com/TaigaShinohara/LaunchTower/blob/main/docs/CRYPTO-PLAY-COUNTRIES.md).

## VPN and networking

- The NEVPNManager API, and the developer enrolled as an organization. Apple 5.4.
- Declared data use, and no selling or sharing of any data.
- License information in the review notes where a territory requires it.
- Android, no misuse of the VPN service for tracking or ad injection.
