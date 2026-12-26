# Rules. Export and build

1 rules in this category. Generated from data/rejection-patterns.json. Each rule names the guideline, the severity, what triggers it, and the fix.

## APPLE-EXPORT-COMPLIANCE-MISSING

- Title. Missing encryption declaration leaves the build in Missing Compliance
- Platform. apple
- Guideline or policy. Export compliance
- Severity. high
- Dates. Added 2026-06-06, last changed 2026-06-06
- What triggers it. ITSAppUsesNonExemptEncryption is not set in Info.plist, so each submission stalls in Missing Compliance and never reaches review.
- How to fix it. Set ITSAppUsesNonExemptEncryption in Info.plist. The exempt answer applies to a standard HTTPS only app.
- Present means handled. ITSAppUsesNonExemptEncryption
- Source. https://developer.apple.com/documentation/security/complying-with-encryption-export-regulations, read 2026-12-24. The page says to set ITSAppUsesNonExemptEncryption, with NO for an app that uses no encryption or only exempt encryption. Without the key App Store Connect asks the questions for each version. HTTPS through URLSession is typically exempt.

How to detect.

```bash
grep -rn --exclude-dir={node_modules,Pods,.git,.build,build,.gradle,DerivedData} 'ITSAppUsesNonExemptEncryption' */Info.plist || echo 'MISSING ITSAppUsesNonExemptEncryption, build will stall in Missing Compliance'
```
