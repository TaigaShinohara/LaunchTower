# Rules. Metadata and store listing

12 rules in this category. Generated from data/rejection-patterns.json. Each rule names the guideline, the severity, what triggers it, and the fix.

## APPLE-2.3.6-SOCIAL-MEDIA-DECLARATION

- Title. Social media capability not declared before submission
- Platform. apple
- Guideline or policy. 2.3.6 and the App Store Connect social media capability declaration (Apple Developer news 0d2gpmml, 8 June 2026)
- Severity. critical
- Dates. Added 2026-09-05, last changed 2026-09-05
- What triggers it. Since September 2026 every new version or update, and every notarization for alternative marketplaces, requires answering whether the app includes social media capabilities. An app with feeds, followers, chat rooms, direct messages, or live streams that has not answered the question cannot be submitted. Declaring social media places the app in the Time Allowance category for Social Media with a minimum 13+ rating, and serving under-13 users requires the Declared Age Range API.
- How to fix it. Answer the social media capability question in App Store Connect (or set socialMedia and socialMediaAgeRestricted through the App Store Connect API age-rating declaration), accept the 13+ minimum, and adopt the Declared Age Range API if you need under-13 users.
- Detection signals. newsFeed, NewsFeed, followers, chatRoom, ChatRoom, DirectMessage, liveStream, LiveStream, socialMedia
- Present means handled. socialMediaAgeRestricted, DeclaredAgeRange
- Source. https://developer.apple.com/news/?id=0d2gpmml, read 2026-12-24. The notice of 8 June 2026 says the social media question must be answered to submit from September 2026, and sets a minimum rating of 13+ unless the features are disabled for under-13 users with the Declared Age Range API.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'newsFeed\|NewsFeed\|followers\|chatRoom\|ChatRoom\|DirectMessage\|liveStream\|LiveStream' --include='*.swift' --include='*.m' --include='*.plist' --include='*.entitlements' --include='*.pbxproj' .   # then confirm the social media capability question is answered in App Store Connect
```

## APPLE-2.3-AGE-RATING-2026

- Title. New 2026 age rating questionnaire not answered
- Platform. apple
- Guideline or policy. 2.3.6
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Manual check. The updated age rating questions (13 plus, 16 plus, 18 plus) must be answered by 31 January 2026 to submit updates.
- How to fix it. Answer the updated age rating questionnaire in App Store Connect for every app.
- Source. https://developer.apple.com/support/upcoming-requirements/, read 2026-12-24. The page asks for responses to the updated age rating questions by 31 January 2026 to avoid an interruption when submitting updates. It does not list the new ratings, which are in App Store Connect Help.

## APPLE-5.2.5-APPLE-DEVICE-IMAGE

- Title. Apple device image or Apple trademark in the icon or screenshots
- Platform. apple
- Guideline or policy. 5.2.5
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Manual metadata check. The app icon or screenshots show an Apple device, the Apple logo, or imply Apple endorsement.
- How to fix it. Remove Apple device images and Apple marks from the icon and screenshots. Source. truongduy2611 apple_trademark rule.
- Source. https://developer.apple.com/app-store/marketing/guidelines/, read 2026-12-24. The page says to show Apple product images unmodified, never to make a button or icon from one, and not to use the standalone Apple logo. It covers marketing and does not speak of app icons or store screenshots. Guideline 5.2.5 bars confusing similarity to Apple products and does not name device images.

## BOTH-PLACEHOLDER

- Title. Placeholder text left in the sources or the listing
- Platform. both
- Guideline or policy. Apple 2.1(a), Google Metadata
- Severity. high
- Dates. Added 2026-12-23, last changed 2026-12-23
- What triggers it. Automated in two places. The guard flags markers a reviewer would see in the app's sources (lorem ipsum, example.com, YOUR_..._KEY, INSERT_..._HERE, dummy text). scripts/metadata-audit.py flags placeholder words in listing fields and names the field. The words placeholder, TODO and FIXME alone are not flagged in sources, because they are ordinary code.
- How to fix it. Replace the placeholder text and assets with the real content. In sources, a documentation address used only in a test or a comment can stay; confirm it never reaches a screen.
- Detection signals. lorem ipsum, example.com, example.org, dummy text
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-23. Read on 2026-12-23. Guideline 2.1(a) says placeholder text, empty websites and other temporary content should be scrubbed before submission. For Google, the Metadata section of the Developer Program Policy (https://support.google.com/googleplay/android-developer/answer/18977446) does not allow misleading, improperly formatted or non-descriptive metadata; it does not name placeholder text, so the Google side is this playbook's reading for listings only.

How to detect.

```bash
grep -rnEi --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'lorem ipsum|example\.(com|org)|YOUR_[A-Z_]+_(KEY|HERE)|INSERT_[A-Z_]+_HERE|dummy (text|content|data)' --include='*.swift' --include='*.kt' --include='*.java' --include='*.dart' --include='*.ts' --include='*.tsx' --include='*.js' --include='*.xml' --include='*.strings' .   # sources. the listing: python3 scripts/metadata-audit.py ./metadata
```

## BOTH-UNREACHABLE-METADATA-URL

- Title. Broken support, marketing, or privacy URL in the listing
- Platform. both
- Guideline or policy. Apple 1.5 and 2.1, Google User Data
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. A support URL, marketing URL, or privacy policy URL in the listing does not load. Mirrors the fastlane precheck unreachable_urls rule.
- How to fix it. Confirm every listing URL is public and loads during the entire review window.
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.1 asks for fully functional URLs and 1.5 asks that the Support URL include an easy way to contact the developer. It is Apple's page. The Google side was not read for this entry.

How to detect.

```bash
python3 scripts/metadata-audit.py ./metadata --check-urls
```

## CHINA-AI-REFERENCES

- Title. External AI service references in a China storefront
- Platform. apple
- Guideline or policy. 5
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Manual storefront check. References to ChatGPT, Gemini, OpenAI, or similar external AI services in an app distributed on the China storefront can trigger a regional rejection.
- How to fix it. Remove or localize external AI service references for the China storefront. Source. truongduy2611 china_storefront rule.
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Section 5 requires an app to comply with all legal requirements in every location where it is available. The page names neither China nor external AI services. The rejection itself is a developer report collected by this playbook.

## APPLE-2.3-CROSS-PLATFORM-REFERENCE

- Title. Reference to other platform or marketplace
- Platform. apple
- Guideline or policy. 2.3.10
- Severity. medium
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Strings such as Android, Google Play, or alternative marketplace names found in app facing copy or metadata.
- How to fix it. Remove references to other platforms and marketplaces from the app and metadata.
- Detection signals. Google Play, available on Android, download on the Play Store
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.3.10 bars names, icons and imagery of other mobile platforms or alternative app marketplaces in the app or its metadata, unless there is specific, approved interactive functionality.

How to detect.

```bash
python3 scripts/metadata-audit.py ./metadata
```

## APPLE-2.3-FUTURE-FUNCTIONALITY

- Title. Metadata promises features that do not ship in this build
- Platform. apple
- Guideline or policy. 2.3.1
- Severity. medium
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Listing or in app copy uses coming soon, beta, or a promised feature not present in the build. Mirrors the fastlane precheck future_functionality rule.
- How to fix it. Describe only what the build does today. Remove coming soon and future feature promises from the listing.
- Detection signals. coming soon, coming-soon, beta, will be available, in a future update, stay tuned
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.3.1(a) bars promoting content or services that the app does not actually offer. It does not name the words coming soon or beta.

How to detect.

```bash
python3 scripts/metadata-audit.py ./metadata
```

## APPLE-2.3-NEGATIVE-APPLE-SENTIMENT

- Title. Metadata names an iOS bug or references Apple negatively
- Platform. apple
- Guideline or policy. 2.3.1
- Severity. medium
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Listing copy mentions an iOS bug or makes a negative or insensitive reference to Apple. Mirrors the fastlane precheck negative_apple_sentiment rule.
- How to fix it. Remove negative references to Apple and iOS bugs from the listing copy.
- Detection signals. iOS bug, apple bug, broken on iOS, fix for ios bug
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. No guideline on this page names criticism of Apple or a mention of an iOS bug. The nearest is 2.3.10, which asks for metadata focused on the app and without irrelevant information. The check itself mirrors fastlane precheck, which is not an Apple source.

How to detect.

```bash
python3 scripts/metadata-audit.py ./metadata
```

## APPLE-2.3.4-DEVICE-FRAMES-PREVIEW

- Title. Device frames around the app in a preview video
- Platform. apple
- Guideline or policy. 2.3.4
- Severity. medium
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Manual metadata check. The app preview video wraps the app in a device frame instead of showing the app full screen.
- How to fix it. Capture the preview video full screen from the device, without a device frame overlay.
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.3.4 says previews may only use video screen captures of the app itself, with narration and overlays allowed. It does not name device frames, so that part is this playbook's reading.

## BOTH-METADATA-DECORATION

- Title. Metadata field overflow or banned decoration
- Platform. both
- Guideline or policy. Apple 2.3.7, Google Store Listing
- Severity. medium
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. App name over the limit (Apple 30, Google 30), emoji in the title, all caps, or ranking and price claims such as number one, best, top, or free in the title or icon.
- How to fix it. Keep each metadata field within its limit and remove emoji, all caps, and ranking or price claims from the title and icon.
- Source. https://support.google.com/googleplay/android-developer/answer/9898842, read 2026-12-24. The Google Play page limits the title to 30 characters and bars emoji, all caps outside a brand name, and text on ranking, price or promotion in the title, icon and developer name. Apple's 30 character limit and price rule are in guideline 2.3.7.

How to detect.

```bash
python3 scripts/metadata-audit.py ./metadata
```

## APPLE-2.3.14-CREATIVE-ASSET-CONTENT

- Title. Creative asset with pricing, unverifiable claims, or misleading references
- Platform. apple
- Guideline or policy. 2.3.14
- Severity. medium
- Dates. Added 2026-10-17, last changed 2026-12-23
- What triggers it. Manual check. A creative asset (the App Store product page header or search result artwork, new in guideline 2.3.14 on 16 October 2026) shows specific or discounted pricing, an unverifiable product claim, a reference to another app meant to mislead, content not suitable for all audiences, or art unrelated to the app's content, functionality, or brand. Checked by hand, creative assets live in App Store Connect, not in the project.
- How to fix it. Keep creative assets about the app or its brand, appropriate for all audiences, with no prices, discounts, ranking or unverifiable claims, and no references to other apps. Follow Apple's asset guidelines. Source. https://developer.apple.com/news/?id=92th7e5i
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.3.14 bars inappropriate content, misleading references to other apps, unverifiable claims, and specific or discounted pricing in creative assets.
