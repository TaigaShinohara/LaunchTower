# Rules. Performance and completeness

36 rules in this category. Generated from data/rejection-patterns.json. Each rule names the guideline, the severity, what triggers it, and the fix.

## APPLE-2.1-CLOUD-NOT-IN-PRODUCTION

- Title. iCloud or CloudKit schema not deployed to production
- Platform. apple
- Guideline or policy. 2.1
- Severity. critical
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. The app uses CloudKit or iCloud but the schema and containers are only in the development environment, so the feature fails for the reviewer on the production build.
- How to fix it. Deploy the CloudKit schema and containers to production before submitting. Source. lukylab checklist.
- Detection signals. CKContainer, CloudKit, NSUbiquitousKeyValueStore, iCloud
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.1(a) asks for a final version that was tested on a device, with the back-end service turned on. It does not name CloudKit, so the schema check is this playbook's reading.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'CKContainer\|CloudKit\|NSUbiquitousKeyValueStore' --include='*.swift' .   # then confirm the CloudKit schema is deployed to production in the CloudKit console
```

## APPLE-2.1-MISSING-DEMO-ACCOUNT

- Title. Account based app without demo credentials
- Platform. apple
- Guideline or policy. 2.1
- Severity. critical
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Login or auth code present (SignInWithApple, OAuth, Auth, login view) but no demo account note found in review metadata or fastlane review_information.
- How to fix it. Add a working demo account and a live test path to the Notes for Review field before submission.
- Detection signals. LoginView, signIn, AuthService, OAuth, Firebase Auth
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.1(a) asks for demo account info and a running back-end service when the app includes a login. A built-in demo mode needs prior approval by Apple.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'signIn\|LoginView\|OAuth\|FirebaseAuth' --include='*.swift' .   # then confirm a demo account is in the review notes
```

## APPLE-2.1-STAGING-BACKEND

- Title. Backend points at staging or localhost
- Platform. apple
- Guideline or policy. 2.1
- Severity. critical
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. API base URL in the release config contains localhost, 127.0.0.1, staging, dev, or ngrok.
- How to fix it. Point the release build at the live production backend and confirm it stays up during review.
- Detection signals. localhost, 127.0.0.1, staging., dev., ngrok, http://
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.1(a) asks for fully functional URLs and a back-end service that is turned on. It does not name staging or localhost addresses, which App Review may be unable to reach.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'localhost\|127.0.0.1\|staging\.\|ngrok\|http://' --include='*.swift' --include='*.plist' . | grep -v https
```

## APPLE-GAMBLING-BRAZIL-LICENSE

- Title. Missing Brazilian fixed-odds betting license
- Platform. apple
- Guideline or policy. 5.3.4
- Severity. critical
- Dates. Added 2026-07-26, last changed 2026-12-25
- What triggers it. An app that indicates gambling/betting features but does not provide a valid fixed-odds betting license from the Secretariat of Prizes and Bets (SPA) in its App Review Information section when distributing on the Brazil storefront.
- How to fix it. Select 'Yes' to the gambling question in the age rating questionnaire (which automatically sets the Brazil age rating to A18), provide a valid fixed-odds betting license from the Secretariat of Prizes and Bets (SPA) in the App Review Information field, and submit a new app version for verification. A new app version must be submitted to start licence verification, editing App Review Information alone does not (Apple Developer news x4eyetnp, 8 May 2026).
- Detection signals. gambling, fixed-odds betting, Secretariat of Prizes and Bets, SPA license
- Source. https://developer.apple.com/news/?id=x4eyetnp, read 2026-12-24. The notice of 8 May 2026 asks for the SPA license in App Review Information with a new app version, and says answering Yes sets A18 in Brazil. It names no guideline number. Guideline 5.3.4 asks for licensing wherever real money gaming is offered.

How to detect.

```bash
grep -rni --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'gambling\|fixed-odds\|betting' --include='*.swift' .   # then verify the SPA license is provided in App Review Information for Brazil storefront
```

## IONIC-UIWEBVIEW-DEPRECATED

- Title. Deprecated UIWebView symbol statically linked
- Platform. apple
- Guideline or policy. 2.5.1
- Severity. critical
- Dates. Added 2026-08-05, last changed 2026-08-05
- What triggers it. The literal UIWebView symbol appears anywhere in the built sources, often pulled in transitively by a stale Capacitor or Cordova plugin.
- How to fix it. Apple auto-rejects (ITMS-90809) any binary statically linking UIWebView. Update every plugin to a WKWebView-based version.
- Detection signals. UIWebView
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.5.1 asks developers to phase out deprecated features, frameworks and technologies. It does not name UIWebView.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'UIWebView' --include='*.swift' --include='*.m' . 2>/dev/null
```

## WEB-GDPR-COMPLIANCE

- Title. Processing web personal data without GDPR compliance controls
- Platform. web
- Guideline or policy. GDPR
- Severity. critical
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Collecting or processing personal web data without explicit opt-in controls, privacy policy links, or right to be forgotten (delete) options.
- How to fix it. Integrate standard GDPR compliance gates including explicit opt-in for data processing and a mechanism for data deletion.
- Detection signals. processData, personalData, submitForm, registerWeb, webForm
- Present means handled. GDPR, opt-in, privacyConsent, deletePersonalData, exportData
- Source. https://eur-lex.europa.eu/eli/reg/2016/679/oj, read 2026-12-24. Article 6 requires a legal basis, of which consent is one of several, and Article 17 gives a right to erasure. An opt-in is not required for every processing.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'processData\|personalData\|submitForm\|registerWeb\|webForm' --include='*.js' --include='*.ts' --include='*.html' . && ! grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'GDPR\|opt-in\|privacyConsent\|deletePersonalData\|exportData' .
```

## APPLE-2.5.19-HIDDEN-OR-DORMANT-FEATURE

- Title. Hidden, dormant, or undocumented feature, or bait-and-switch after review
- Platform. apple
- Guideline or policy. 2.5.19
- Severity. critical
- Dates. Added 2026-10-17, last changed 2026-12-23
- What triggers it. Manual check. The binary carries functionality App Review cannot see or that the user is not told about, such as a server flag that turns on a different app after approval, a secret gesture or menu, or code obfuscated to hide a feature. Guideline 2.5.19, added 16 October 2026, moves this policy out of 2.3.1 and names bait-and-switch (misrepresenting functionality during review, then adding features after approval). Checked by hand, a remote flag alone is not a violation.
- How to fix it. Ship every feature visible to review, describe each one in Notes for Review, keep remote configuration to tuning and staged rollout of reviewed features, and never obfuscate code to hide functionality. A violation is grounds for removal from the App Store and termination of the developer account. Sources. https://developer.apple.com/news/?id=92th7e5i, https://developer.apple.com/news/?id=vvzx6cul
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.5.19 bars hidden, dormant or undocumented features and names removal of the app and termination of the developer account.

## ANDROID-DEBUGGABLE-RELEASE

- Title. Debuggable build uploaded to Play
- Platform. google
- Guideline or policy. Play Console upload validation
- Severity. critical
- Dates. Added 2026-11-15, last changed 2026-11-15
- What triggers it. Play Console refuses an APK or app bundle marked debuggable. Hardcoding android:debuggable="true" in the manifest ships it in the release build.
- How to fix it. Remove android:debuggable from the manifest and let the release build type keep it false.
- Detection signals. android:debuggable="true"
- Source. https://developer.android.com/studio/publish/preparing, read 2026-12-24. The page says to turn off debugging for release. It does not say that Play Console refuses a debuggable upload, which was not found on a Google page for this entry.

How to detect.

```bash
grep -rnE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} "android:debuggable *= *[\"']true" --include='AndroidManifest.xml' . | grep -vE '/src/(debug|test|androidTest)'
```

## APPLE-2.1-DEBUG-FEATURES

- Title. Debug or test features shipped in the production build
- Platform. apple
- Guideline or policy. 2.1
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Debug menus, test logins, or developer backdoors left visible in the release build rather than gated behind a debug only flag.
- How to fix it. Hide debug and test features behind a debug only compile flag so they never ship in production. Source. lukylab checklist.
- Detection signals. debug menu, debugMenu, test login, skip login, bypass auth, DEBUG_BYPASS
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.1(a) asks for a final version, and 2.5.19 bars hidden, dormant or undocumented features. Neither names debug menus, so this is the playbook's reading of both.

How to detect.

```bash
grep -rni --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'debug menu\|debugMenu\|skip login\|bypass auth\|DEBUG_BYPASS' --include='*.swift' .
```

## APPLE-2.1-PLACEHOLDER-CONTENT

- Title. Placeholder content in the build
- Platform. apple
- Guideline or policy. 2.1
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. Strings such as lorem ipsum, TODO, FIXME, placeholder, dummy, test data, example.com found in shipped resources.
- How to fix it. Replace all placeholder text and assets with real content before submission.
- Detection signals. lorem ipsum, placeholder, TODO, FIXME, dummy, example.com
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.1(a) says placeholder text, empty websites and other temporary content should be scrubbed before submission.

How to detect.

```bash
grep -rni --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'lorem ipsum\|placeholder\|TODO\|FIXME\|example.com' --include='*.swift' --include='*.strings' .
```

## APPLE-2.1-REVIEW-NOTES-INCOMPLETE

- Title. Review notes missing a required section for a new submission
- Platform. apple
- Guideline or policy. 2.1
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. New submission review notes omit one of the six sections. Screen recording on a physical device, app purpose, access instructions and test credentials, external services list, regional differences, and regulated industry documentation.
- How to fix it. Fill all six review notes sections using templates/REVIEW-NOTES-TEMPLATE.md. Source. truongduy2611 review_notes rules.
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.1 asks for final metadata, a demo account or demo mode where there is a login, and an explanation in the review notes for in-app purchases the reviewer cannot reach. It does not list six sections. The six come from this playbook's template.

How to detect.

```bash
use templates/REVIEW-NOTES-TEMPLATE.md and fill all six sections
```

## APPLE-2.5.1-PRIVATE-API

- Title. Private API or deprecated framework use
- Platform. apple
- Guideline or policy. 2.5.1
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. References to known private API selectors or deprecated frameworks found in the binary or code.
- How to fix it. Use only documented public APIs and current frameworks.
- Detection signals. respondsToSelector private, UIWebView, performSelector hidden
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.5.1 says apps may only use public APIs, and asks developers to phase out deprecated features, frameworks and technologies.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'UIWebView\|performSelector\|valueForKey' --include='*.swift' --include='*.m' .   # review any reflection or deprecated framework use
```

## BOTH-E-EVIDENCE-COMPLIANCE-MISSING

- Title. Missing legal representative or emergency data-production response procedures for the EU e-Evidence Package
- Platform. both
- Guideline or policy. Regulation (EU) 2023/1543 & Directive (EU) 2023/1544 (EU e-Evidence Package)
- Severity. high
- Dates. Added 2026-08-02, last changed 2026-08-02
- What triggers it. Apps/services processing user data in the EU that fail to designate a legal representative or lack internal procedures to respond to European Production/Preservation Orders within 10 days (or 8 hours for emergencies).
- How to fix it. Designate an establishment or appoint a legal representative in the EU, notify contact details by August 18, 2026, and establish internal protocols to deliver user data securely within 8 hours in emergency situations.
- Detection signals. e-Evidence, European Production Order, European Preservation Order, emergency data production, law enforcement request, legal representative
- Source. https://eur-lex.europa.eu/eli/reg/2023/1543/oj, read 2026-12-24. The Regulation applies from 18 August 2026. A production order is answered within 10 days, or within eight hours in an emergency. The duty to name a representative is in Directive (EU) 2023/1544, which was not read for this entry. No store policy names either act.

How to detect.

```bash
grep -rniE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'e-evidence|european production order|european preservation order|emergency data production' . 2>/dev/null
```

## BOTH-SDK-SUPPLY-CHAIN

- Title. Third party SDK violates policy on the developer's behalf
- Platform. both
- Guideline or policy. SDK responsibility
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-12-23
- What triggers it. Manual check. A bundled SDK requests permissions, tracks users, or behaves in ways the app does not declare. The developer is responsible for SDK behavior.
- How to fix it. Vet every SDK, keep them current, and remove any that collect or share data the app does not declare.
- Source. https://developer.apple.com/support/third-party-SDK-requirements/, read 2026-12-24. The Apple page says the developer is responsible for all the code that an SDK includes in the app. Google says the same about third-party code in its User Data policy.

## BOTH-SECURE-STORAGE

- Title. Sensitive tokens or credentials stored in insecure unencrypted formats
- Platform. both
- Guideline or policy. Data Security
- Severity. high
- Dates. Added 2026-07-26, last changed 2026-12-25
- What triggers it. Sensitive session credentials or tokens are saved directly to unencrypted plist, UserDefaults, or SharedPreferences instead of the Keychain or encryption under an Android Keystore key.
- How to fix it. On iOS, store tokens in the Keychain. On Android, encrypt them with an AEAD key held in Android Keystore, for example with Tink, and keep only the ciphertext in DataStore. EncryptedSharedPreferences still encrypts existing data but has been deprecated since security-crypto 1.1.0, so do not start new code on it.
- Detection signals. UserDefaults.standard.set, getSharedPreferences
- Source. https://developer.android.com/agents/skills/migration/ios-to-android/references/preferences-datastore, read 2026-12-24. The page says never to store tokens in plain UserDefaults or SharedPreferences, not to use the deprecated EncryptedSharedPreferences, and to encrypt with Tink under an Android Keystore key before writing to DataStore. For iOS, https://developer.apple.com/documentation/security/storing-keys-in-the-keychain calls the keychain the best place for small secrets. Neither page is a rejection rule.

How to detect.

```bash
grep -rnE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'getSharedPreferences *\(|put(String|StringSet) *\(|\.set(Value)? *\(.*forKey *:|@AppStorage *\(' . | grep -i 'token\|password\|credential\|secret\|jwt' && ! grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'Keychain\|SecItemAdd\|SecItemUpdate\|EncryptedSharedPreferences\|KeyStore\|SQLCipher\|AndroidKeysetManager\|android-keystore://' .   # approximates the guard: a sensitive word on the line that writes to the plain store or names it, and no secure-storage API. the guard also needs getSharedPreferences or UserDefaults.standard in the project and reads the source with its comments removed
```

## BOTH-UNSAFE-DEEPLINK

- Title. Unsafe or unvalidated custom deep link URL schemes used for sensitive operations
- Platform. both
- Guideline or policy. Data Security
- Severity. high
- Dates. Added 2026-07-26, last changed 2026-11-28
- What triggers it. Relying on custom URL schemes for sensitive routing, navigation, or passing tokens, without strict input validation.
- How to fix it. Use Universal Links (iOS) and App Links (Android) for secure domain-validated link routing, and sanitize all deep link parameters.
- Detection signals. CFBundleURLSchemes, android:scheme
- Present means handled. apple-app-site-association, applinks: in the associated domains entitlement that the Release build of the iOS app target owning the scheme Info.plist signs with, assetlinks.json
- Source. https://developer.android.com/privacy-and-security/risks/unsafe-use-of-deeplinks, read 2026-12-24. The page recommends verified App Links with android:autoVerify and checking every parameter against an allowlist. It is Android security guidance, covers no iOS links, and is not a Google Play rejection rule.

How to detect.

```bash
{ grep -rln --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'CFBundleURLSchemes' . && ! grep -rlq --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'apple-app-site-association' . && ! { find . -name project.pbxproj -not -path '*/Pods/*' -not -path '*/node_modules/*' | while IFS= read -r p; do r="$(dirname "$(dirname "$p")")"; { cat "$p"; find "$r" -name '*.xcconfig' -not -path '*/Pods/*' -exec cat {} +; } | grep -oE '"?CODE_SIGN_ENTITLEMENTS(\[sdk=iphoneos\*\])?"? *= *[^;]+' | grep -iv debug | sed -E 's/^"?CODE_SIGN_ENTITLEMENTS(\[[^]]*\])?"? *= *"?//; s/ *\/\/.*$//; s/"? *$//; s/^\$.(PROJECT_DIR|SRCROOT|SOURCE_ROOT).\///' | while IFS= read -r e; do case "$e" in /*) echo "$e" ;; *) echo "$r/$e" ;; esac; done; done | sort -u | while IFS= read -r e; do /usr/libexec/PlistBuddy -c 'Print :com.apple.developer.associated-domains' "$e" 2>/dev/null; done | grep -E '^ *applinks:' | grep -qv 'mode=developer'; }; } || { grep -rln --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'android:scheme' . && ! grep -rlq --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'assetlinks.json' .; }   # approximates the guard. paths resolve against the folder holding each .xcodeproj (SRCROOT). the guard also matches the app target that owns the scheme Info.plist, follows the xcconfig chain, and requires every Release-like configuration
```

## BOTH-WITHDRAWAL-BUTTON-MISSING

- Title. Prominent contract withdrawal button or function missing for EU consumer contracts
- Platform. both
- Guideline or policy. Directive 2011/83/EU Article 11a, added by Directive (EU) 2023/2673
- Severity. high
- Dates. Added 2026-08-02, last changed 2026-12-25
- What triggers it. Apps offering digital subscriptions or distance contracts to EU consumers that fail to provide a prominent, easily accessible 'withdrawal button' or 'withdrawal function' on their online user interface to cancel/withdraw within 14 days.
- How to fix it. Add a prominent, dedicated, and easily accessible withdrawal button or function on the user interface, allowing consumers to withdraw from contracts/subscriptions without undue friction.
- Detection signals. withdrawal button, withdrawal function, withdraw from contract, distance contract withdrawal, revoke contract, cancel subscription
- Source. https://eur-lex.europa.eu/eli/dir/2023/2673/oj, read 2026-12-24. The Directive adds Article 11a to Directive 2011/83/EU. A distance contract made through an online interface needs a withdrawal function, labelled withdraw from contract here or an unambiguous equivalent, for the whole withdrawal period. Member States apply it from 19 June 2026. No store policy names it, and whether the right exists for a given digital purchase has to be checked.

How to detect.

```bash
grep -rniE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'withdrawal button|withdrawal function|withdraw from contract|distance contract' . 2>/dev/null
```

## WEB-INDEXEDDB

- Title. Structured personal data stored in IndexedDB without security controls
- Platform. web
- Guideline or policy. GDPR
- Severity. high
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Storing user records in IndexedDB without user consent, encryption, or proper deletion lifecycles.
- How to fix it. Use encrypted IndexedDB wrappers for structured sensitive records, check user consent, and clear databases upon logout.
- Detection signals. indexedDB.open, indexedDB, createObjectStore
- Present means handled. encryptDatabase, deleteDatabase, consentIndexedDB
- Source. https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html, read 2026-12-24. OWASP says not to assume IndexedDB keeps data confidential, to avoid storing session tokens or credentials there, and that one cross-site scripting flaw can read all of it. This is security guidance, not a store rule or the text of the GDPR.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'indexedDB.open\|indexedDB\|createObjectStore' --include='*.js' --include='*.ts' --include='*.html' . && ! grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'encryptDatabase\|deleteDatabase\|consentIndexedDB' .
```

## WEB-LOCAL-STORAGE

- Title. Unencrypted sensitive personal data stored in localStorage
- Platform. web
- Guideline or policy. GDPR
- Severity. high
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Storing sensitive details or JWT tokens in plain text in localStorage without encryption or user consent check.
- How to fix it. Avoid storing plain sensitive personal info in localStorage, encrypt any stored tokens, and respect storage preferences.
- Detection signals. localStorage.setItem, localStorage
- Present means handled. encryptedStorage, encryptToken, consentLocalStorage, clearLocalStorage
- Source. https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html, read 2026-12-24. OWASP says not to store sensitive information or session identifiers in local storage, because any script on the page can read it. This is security guidance, not a store rule or the text of the GDPR.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'localStorage.setItem\|localStorage' --include='*.js' --include='*.ts' --include='*.html' . && ! grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'encryptedStorage\|encryptToken\|consentLocalStorage\|clearLocalStorage' .
```

## WEB-SESSION-STORAGE

- Title. Sensitive session details stored in sessionStorage without protection
- Platform. web
- Guideline or policy. GDPR
- Severity. high
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Storing raw authentication or session keys in sessionStorage without encryption or clean-up logic.
- How to fix it. Limit and secure the data written to sessionStorage, apply encryption, and ensure data is deleted at session end.
- Detection signals. sessionStorage.setItem, sessionStorage
- Present means handled. encryptedSession, clearSessionStorage
- Source. https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html, read 2026-12-24. OWASP offers sessionStorage where persistence is not needed and warns that one cross-site scripting flaw can steal everything in these objects. It does not say to encrypt them. This is security guidance, not a store rule or the text of the GDPR.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'sessionStorage.setItem\|sessionStorage' --include='*.js' --include='*.ts' --include='*.html' . && ! grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'encryptedSession\|clearSessionStorage' .
```

## WEB-TRACKING-TECHNOLOGIES

- Title. Third-party tracking technologies loaded without consent
- Platform. web
- Guideline or policy. GDPR
- Severity. high
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Integrating analytic pixels or tracking scripts (Google Analytics, Facebook Pixel, Hotjar) without consent validation.
- How to fix it. Load third-party tracking scripts and pixels conditionally only after receiving explicit user cookie consent.
- Detection signals. gtag, fbq, google-analytics, trackingPixel, analytics.js, hotjar
- Present means handled. consentTracking, disableTracking, optOutTracking, trackingPreferences
- Source. https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02002L0058-20091219, read 2026-12-24. Article 5(3) requires consent before information is stored on or read from a device, except where strictly necessary for the service the user asked for. It names no analytics product.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'gtag\|fbq\|google-analytics\|trackingPixel\|analytics.js\|hotjar' --include='*.js' --include='*.ts' --include='*.html' . && ! grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'consentTracking\|disableTracking\|optOutTracking\|trackingPreferences' .
```

## BOTH-US-ASAA-AGE-SIGNALS-MISSING

- Title. Missing store age-signal integration for US state ASAA duties
- Platform. both
- Guideline or policy. US state App Store Accountability Acts (Utah SB 142, Texas SB 2420, and successor state acts). See docs/GLOBAL-REGULATORY-2026.md section 2.2
- Severity. high
- Dates. Added 2026-08-29, last changed 2026-12-25
- What triggers it. Heuristic, not a certification. An app with accounts or age-gated features shows no integration with the store age signal surfaces (Declared Age Range on iOS, Play Age Signals API on Android) and no verifiable parental consent handling for minor accounts. Texas is in force. Utah's duties begin 6 May 2027. The states and their sources are in docs/GLOBAL-REGULATORY-2026.md section 2.2.
- How to fix it. Integrate the store age signal APIs, confirm verifiable parental consent for minor accounts before use, re-request consent on significant changes, and delete raw age verification data after verification.
- Detection signals. ageCategory, minorUser, parentalConsent, DeclaredAgeRange, age-signals
- Present means handled. verifyParentalConsent, handleAgeCategorySignal, rescindConsent, deleteAgeVerificationData
- Source. https://developer.apple.com/support/age-assurance, read 2026-12-24. Apple lists Texas as in scope for accounts created from 4 June 2026 and gives age categories through the Declared Age Range API. Google's page https://developer.android.com/distribute/age-appropriate-experiences/regional-protections lists Texas now, California from January 2027 and Alabama later. Neither page calls a missing integration a reason for rejection.

How to detect.

```bash
grep -rnE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'ageCategory|minorUser|parentalConsent|DeclaredAgeRange|age-signals' . && ! grep -rqE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'verifyParentalConsent|handleAgeCategorySignal|rescindConsent|deleteAgeVerificationData' .
```

## APPLE-4.5.3-LIVE-ACTIVITY-SPAM

- Title. Live Activities used for promotional or unsolicited messages
- Platform. apple
- Guideline or policy. 4.5.3 Apple Services (revised 8 June 2026)
- Severity. high
- Dates. Added 2026-09-05, last changed 2026-09-05
- What triggers it. Guideline 4.5.3 now names Live Activities alongside Game Center and Push Notifications as surfaces that may not be used to spam, phish, or send unsolicited messages. A Live Activity that carries marketing, upsells, or content unrelated to the ongoing activity is rejected.
- How to fix it. Keep every Live Activity tied to a real, user-initiated, time-bound activity. No promotions, no engagement bait, no unrelated content in the Dynamic Island or Lock Screen presentation.
- Detection signals. ActivityKit, Activity.request, LiveActivity
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 4.5.3 bars using Apple Services, including Live Activities and Push Notifications, to spam, phish or send unsolicited messages.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'ActivityKit\|Activity\.request\|LiveActivity' --include='*.swift' .   # then review every Live Activity for promotional content
```

## APPLE-ODR-DEPRECATED-27

- Title. On-Demand Resources still in use
- Platform. apple
- Guideline or policy. On-Demand Resources deprecation (WWDC26 App Store guide)
- Severity. high
- Dates. Added 2026-09-05, last changed 2026-11-15
- What triggers it. Apple deprecated On-Demand Resources starting in iOS 27, iPadOS 27, tvOS 27, and visionOS 27. Apps that rely on NSBundleResourceRequest tags will lose the download path in a future release and should migrate to Background Assets. From early 2027 App Store Connect will no longer accept uploads containing On-Demand Resources from new apps or apps that have never used this feature (release notes, 12 November 2026).
- How to fix it. Migrate tagged resources to the Background Assets framework before the iOS 27 family becomes the submission floor.
- Detection signals. NSBundleResourceRequest, OnDemandResources, on-demand-resource
- Present means handled. BackgroundAssets, BAManagedDownloader
- Source. https://developer.apple.com/wwdc26/guides/app-store/, read 2026-12-24. The guide says On-Demand Resources are deprecated from the iOS 27 family, keep working in the near term, and are replaced by Apple-Hosted Background Assets. It gives no removal date. The upload limit from early 2027 comes from the release notes named in the detection text.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'NSBundleResourceRequest\|OnDemandResources\|on-demand-resource' --include='*.swift' --include='*.m' --include='*.plist' --include='*.entitlements' --include='*.pbxproj' .
```

## APPLE-IMAGEPLAYGROUND-IMAGECREATOR-DISCONTINUED

- Title. ImageCreator call will stop working on iOS 27
- Platform. apple
- Guideline or policy. ImageCreator discontinuation (Apple Developer news dz9wvq0r, 11 June 2026)
- Severity. high
- Dates. Added 2026-11-26, last changed 2026-11-26
- What triggers it. Apple is discontinuing the ImageCreator class. It will no longer work in iOS 27, iPadOS 27, macOS 27, and visionOS 27 or later (Apple Developer news, 11 June 2026, https://developer.apple.com/news/?id=dz9wvq0r). Apple included the class so an app could generate images programmatically with the on-device image generation model. On a beta OS the code still compiles and Xcode warns, TestFlight builds do not function, and the call causes a runtime error. On a public OS the code does not compile, and features that use ImageCreator do not work. The class page marks ImageCreator Deprecated on iOS 18.4-27.0, iPadOS 18.4-27.0, Mac Catalyst 18.4-27.0, macOS 15.4-27.0, and visionOS 2.4-27.0, and says to use ImagePlaygroundViewController or imagePlaygroundSheet (https://developer.apple.com/documentation/imageplayground/imagecreator). Apple also says to present the Image Playground sheet, or to integrate another image generation service. ImageCreator is a Swift-only API, so the guard reports ImageCreator( and ImageCreator. only in a Swift file that imports ImagePlayground, or in any Swift file when the app re-exports it with @_exported. A comment, a string, only the sheet, an app type of the same name, or code that only runs below version 27 (under #unavailable(iOS 27) or in the else of #available(iOS 27)) does not match. Code after if #available(iOS 27) { return } counts as running below 27 too. A file that uses both the call and the sheet still matches.
- How to fix it. Before the public release of iOS 27, iPadOS 27, macOS 27, and visionOS 27, stop calling ImageCreator. Present the Image Playground sheet with ImagePlaygroundViewController or imagePlaygroundSheet, or integrate another image generation service.
- Detection signals. ImageCreator(, ImageCreator.
- Source. https://developer.apple.com/news/?id=dz9wvq0r, read 2026-12-24. The notice says ImageCreator no longer works in iOS 27, iPadOS 27, macOS 27 and visionOS 27 or later, and offers the Image Playground sheet or another service instead.

How to detect.

```bash
grep -rlE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} '(^|;)[[:space:]]*((@[A-Za-z_]+|public|internal|package|private|fileprivate)[[:space:]]+)*import[[:space:]]+ImagePlayground' --include='*.swift' --null . | xargs -0 grep -HnE '(^|[^A-Za-z0-9_])ImageCreator[[:space:]]*[(.]'   # ImageCreator is Swift-only, so only a Swift file that imports ImagePlayground can call it. The guard also skips comments, strings, app types of the same name, code that only runs below version 27, and the DEBUG branch of an #if. A branch under a custom build flag it cannot evaluate, such as #if PRO, is reported
```

## APPLE-MACOS-ROSETTA-SUNSET

- Title. Intel-only macOS binary with Rosetta ending after macOS 26 or macOS 27
- Platform. apple
- Guideline or policy. Rosetta sunset (Apple Developer news w5ngl9k2, 1 September 2026, and k1mtkt1k, 9 September 2026)
- Severity. high
- Dates. Added 2026-09-05, last changed 2026-09-13
- What triggers it. Apple's two notices disagree. The 1 September 2026 notice says macOS 27 is the final release to support Rosetta and that Intel-only apps stop running on Apple silicon after that update. The 9 September 2026 submissions notice says macOS 26 is the final release supporting Intel Mac computers and Rosetta, and that macOS 27 will be Apple silicon only. Plan for the earlier reading. an Intel-only (x86_64) macOS app must run natively on Apple silicon before macOS 27 ships. Detection is manual. check the build architectures and any x86_64-only dependencies.
- How to fix it. Ship a universal or arm64 binary, replace x86_64-only dependencies, and test on Apple silicon without Rosetta installed.
- Detection signals. x86_64, ONLY_ACTIVE_ARCH, VALID_ARCHS
- Present means handled. arm64
- Source. https://developer.apple.com/news/?id=w5ngl9k2, read 2026-12-24. The notice of 1 September 2026 calls macOS 27 the final release to support Rosetta. The notice of 9 September 2026, https://developer.apple.com/news/?id=k1mtkt1k, calls macOS 26 the final one. Both were read and still disagree.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'VALID_ARCHS\|ONLY_ACTIVE_ARCH\|x86_64' --include='*.pbxproj' --include='*.xcconfig' . && ! grep -rqn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'arm64' --include='*.pbxproj' --include='*.xcconfig' .
```

## APPLE-ENROLLMENT-VERIFICATION-PENDING

- Title. Launch planned before the developer account is active
- Platform. apple
- Guideline or policy. Apple Developer Program enrollment and identity verification (Apple Developer Forums threads 817247, 816626, 816864, 817185, 813667, 821680, 814930, January to September 2026)
- Severity. high
- Dates. Added 2026-09-05, last changed 2026-09-05
- What triggers it. Not a review rejection, a launch blocker that sits before review. Developers report enrollment stuck in Pending for two to six weeks after payment, identity-verification upload links that fail with an access error, no reply from Developer Support for weeks, and an individual-to-organization migration open for 61 days. A release date that assumes the account is active on day one slips by weeks. Detection is manual. check the membership status, the agreement acceptance state, and any pending migration before scheduling a submission.
- How to fix it. Enroll and complete identity verification at least six weeks before the planned first submission, keep the government ID upload ready, accept every ADPLA update and attachment as it lands (Attachment 12 Brazil by 6 July 2026, Attachment 14 EU before 1 October 2026), and start an individual-to-organization migration a quarter ahead. Track the support case number and escalate through Developer Support phone, not only email.
- Detection signals. enrollment, identity verification, Pending
- Source. https://developer.apple.com/help/account/membership/program-enrollment/, read 2026-12-24. The page lists what enrollment needs, such as two-factor authentication, identity verification and a D-U-N-S number for an organization. It gives no processing time. The delays are developer reports from the forum threads named above, and six weeks is this playbook's margin.

How to detect.

```bash
echo 'manual. open developer.apple.com/account, confirm Membership is Active, every agreement and attachment is accepted, and no migration is pending, at least six weeks before the first submission'
```

## APPLE-MIN-DEPLOYMENT-TARGET-IOS13

- Title. iOS deployment target below iOS 13
- Platform. apple
- Guideline or policy. App Store Connect upload requirement (Upcoming Requirements)
- Severity. high
- Dates. Added 2026-11-15, last changed 2026-11-15
- What triggers it. Apple's Upcoming Requirements page states that iOS and iPadOS apps uploaded to App Store Connect must target iOS 13 or later. An IPHONEOS_DEPLOYMENT_TARGET or Podfile platform below 13 is refused at upload. A dependency or test target below 13 does not block the upload on its own, so the guard reports this as high rather than blocking.
- How to fix it. Raise the deployment target to iOS 13.0 or later in the project, the app target and the Podfile.
- Detection signals. IPHONEOS_DEPLOYMENT_TARGET = 12, platform :ios, '12
- Present means handled. IPHONEOS_DEPLOYMENT_TARGET = 13, IPHONEOS_DEPLOYMENT_TARGET = 1[4-9]
- Source. https://developer.apple.com/support/upcoming-requirements/, read 2026-12-24. The page says that since 9 September 2026 iOS and iPadOS apps uploaded to App Store Connect must target iOS 13 or later.

How to detect.

```bash
grep -rnE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'IPHONEOS_DEPLOYMENT_TARGET *= *"?(8|9|10|11|12)[.;]|platform :ios, .(8|9|10|11|12)[.\x27]' --include='*.pbxproj' --include='*.xcconfig' --include='Podfile' .
```

## APPLE-ACCESSIBILITY-COLORCONTRAST

- Title. Color Contrast and system settings ignored
- Platform. apple
- Guideline or policy. Design - Accessibility
- Severity. medium
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Hardcoded custom colors used without supporting dark/light mode, high-contrast settings, or checking isDarkerSystemColorsEnabled.
- How to fix it. Use dynamic or system colors that automatically adapt, or monitor isDarkerSystemColorsEnabled to adjust contrast dynamically.
- Detection signals. isDarkerSystemColorsEnabled, darkerSystemColors
- Source. https://developer.apple.com/design/human-interface-guidelines/accessibility, read 2026-12-24. The page gives minimum contrast ratios, asks for more contrast when Increase Contrast is on, and prefers system colors, which adapt. This is design guidance. The page does not call it a reason for rejection.

How to detect.

```bash
python3 scripts/accessibility-audit.py . --rule APPLE-ACCESSIBILITY-COLORCONTRAST
```

## APPLE-ACCESSIBILITY-DYNAMICTYPE

- Title. Dynamic Type support missing or overridden
- Platform. apple
- Guideline or policy. Design - Accessibility
- Severity. medium
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Hardcoded font sizes or styles used without matching scaling or preferredFont APIs, or adjustsFontForContentSizeCategory set to false.
- How to fix it. Use preferredFont(forTextStyle:) in UIKit and system/relative font styles in SwiftUI, ensuring adjustsFontForContentSizeCategory is enabled.
- Detection signals. UIFont.systemFont, preferredFont, adjustsFontForContentSizeCategory
- Source. https://developer.apple.com/design/human-interface-guidelines/accessibility, read 2026-12-24. The page asks that people can enlarge text by at least 200 percent and names Dynamic Type as a way to do it. This is design guidance. The page does not call it a reason for rejection.

How to detect.

```bash
python3 scripts/accessibility-audit.py . --rule APPLE-ACCESSIBILITY-DYNAMICTYPE
```

## APPLE-ACCESSIBILITY-KEYBOARD

- Title. Keyboard navigation and focus state support missing
- Platform. apple
- Guideline or policy. Design - Accessibility
- Severity. medium
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Custom text editors or complex navigation flows missing keyCommands, focusState, or focusable modifiers.
- How to fix it. Support physical keyboard navigation by utilizing keyCommands in UIKit or focusable() and @FocusState in SwiftUI.
- Detection signals. keyCommands, UIKeyCommand, FocusState, focusable
- Source. https://developer.apple.com/design/human-interface-guidelines/accessibility, read 2026-12-24. The page asks that people can use the app with the keyboard alone and names Full Keyboard Access. This is design guidance. The page does not call it a reason for rejection.

How to detect.

```bash
python3 scripts/accessibility-audit.py . --rule APPLE-ACCESSIBILITY-KEYBOARD
```

## APPLE-ACCESSIBILITY-REDUCEMOTION

- Title. Reduce Motion accessibility setting ignored
- Platform. apple
- Guideline or policy. Design - Accessibility
- Severity. medium
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Custom animations or transitions without checks for UIAccessibility.isReduceMotionEnabled or environment accessibilityReduceMotion.
- How to fix it. Check the Reduce Motion system status and disable or simplify non-essential animations when requested by the user.
- Detection signals. isReduceMotionEnabled, accessibilityReduceMotion
- Source. https://developer.apple.com/design/human-interface-guidelines/accessibility, read 2026-12-24. The page asks an app to respond to Reduce Motion by cutting back automatic and repeated animation. This is design guidance. The page does not call it a reason for rejection.

How to detect.

```bash
python3 scripts/accessibility-audit.py . --rule APPLE-ACCESSIBILITY-REDUCEMOTION
```

## APPLE-ACCESSIBILITY-VOICEOVER

- Title. VoiceOver support missing or incomplete
- Platform. apple
- Guideline or policy. Design - Accessibility
- Severity. medium
- Dates. Added 2026-07-26, last changed 2026-07-26
- What triggers it. Interactive views or images without accessibilityLabel, accessibilityIdentifier, isAccessibilityElement, or accessibilityElement(children:) properties.
- How to fix it. Ensure all interactive components and decorative or informative images have correct accessibility labels, hints, and traits assigned.
- Detection signals. UIAccessibility, accessibilityLabel, accessibilityIdentifier, isAccessibilityElement
- Source. https://developer.apple.com/design/human-interface-guidelines/accessibility, read 2026-12-24. The page asks an app to describe its interface and content for VoiceOver. This is design guidance. The page does not call it a reason for rejection.

How to detect.

```bash
python3 scripts/accessibility-audit.py . --rule APPLE-ACCESSIBILITY-VOICEOVER
```

## APPLE-2.5.5-IPV4-ONLY-NETWORKING

- Title. IPv4-only networking fails on the IPv6-only review network
- Platform. apple
- Guideline or policy. 2.5.5
- Severity. medium
- Dates. Added 2026-11-15, last changed 2026-11-15
- What triggers it. App Review tests on an IPv6-only NAT64 network. Code that resolves or connects with inet_addr, inet_aton or gethostbyname works on IPv4 and fails during review, so the app looks broken (2.5.5, apps must be fully functional on IPv6-only networks).
- How to fix it. Use getaddrinfo, Network.framework or URLSession, avoid hardcoded IPv4 literals, and test on a NAT64 network created with Mac Internet Sharing.
- Detection signals. inet_addr(, inet_aton(, gethostbyname(
- Present means handled. getaddrinfo, NWConnection, URLSession
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 2.5.5 says apps must be fully functional on IPv6-only networks. The review network itself is not described on this page.

How to detect.

```bash
grep -rnE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} '(inet_addr|inet_aton|gethostbyname)[[:space:]]*\(' --include='*.swift' --include='*.m' --include='*.mm' --include='*.c' --include='*.h' .
```

## APPLE-5.1.3-HEALTH-DATA-ICLOUD

- Title. Health data may reach iCloud
- Platform. apple
- Guideline or policy. 5.1.3(ii)
- Severity. medium
- Dates. Added 2026-11-15, last changed 2026-11-15
- What triggers it. Guideline 5.1.3(ii) bars storing personal health information in iCloud. An app that reads HealthKit and also writes to CloudKit, NSUbiquitousKeyValueStore or an NSPersistentCloudKitContainer needs a check that no health data takes that path.
- How to fix it. Keep HealthKit and other health data on device or in a backend you control, and exclude it from any CloudKit or iCloud key-value sync.
- Detection signals. HKHealthStore, CKContainer, NSUbiquitousKeyValueStore, NSPersistentCloudKitContainer
- Source. https://developer.apple.com/app-store/review/guidelines/, read 2026-12-24. Guideline 5.1.3(ii) says apps may not store personal health information in iCloud.

How to detect.

```bash
grep -rqE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'HKHealthStore' --include='*.swift' --include='*.m' . && grep -rnE --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'CKContainer|CKDatabase|NSUbiquitousKeyValueStore|NSPersistentCloudKitContainer' --include='*.swift' --include='*.m' .
```

## APPLE-ACCESSIBILITY-HAPTICS

- Title. Haptic feedback advisory, not an App Review requirement
- Platform. apple
- Guideline or policy. Design - Accessibility
- Severity. low
- Dates. Added 2026-07-26, last changed 2026-12-10
- What triggers it. Advisory only. scripts/accessibility-audit.py lists interactive controls in a file with no feedback generator or CoreHaptics call; the pre-submission guard does not report it. Apple's HIG asks apps to make haptics optional and not to overuse them, pairs haptics with audio cues for accessibility, and names no tap or button that needs one. The App Review Guidelines name no haptics requirement.
- How to fix it. Optional. Where a haptic adds meaning (a confirmed action, a selection change), play it with UIImpactFeedbackGenerator, UISelectionFeedbackGenerator or CoreHaptics, keep it consistent with the system, and let people turn it off.
- Detection signals. UIImpactFeedbackGenerator, UINotificationFeedbackGenerator, UISelectionFeedbackGenerator, CHHapticEngine
- Source. https://developer.apple.com/design/human-interface-guidelines/playing-haptics, read 2026-12-10. Apple's own design guidance, the primary source for this store's expectations only. Read on 2026-12-10 with https://developer.apple.com/design/human-interface-guidelines/accessibility and https://developer.apple.com/app-store/review/guidelines/. Severity lowered from medium to low and the guard check removed: nothing read makes haptics a requirement.

How to detect.

```bash
python3 scripts/accessibility-audit.py . --rule APPLE-ACCESSIBILITY-HAPTICS
```
