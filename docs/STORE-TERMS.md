# Store and legal words in plain language

The words this playbook and the two stores use without explaining them. Look one up here, then go back to the box you were on. Each link opens the official page.

日本語の説明も並べています。Launch Tower のMacアプリの言葉は [GLOSSARY.md](GLOSSARY.md) にあります。

## Store and account words

| Word | In plain words | 日本語 |
|---|---|---|
| App Store Connect | Apple's website where you upload an app, fill in its page and send it to review | Apple にアプリを送り、掲載文を書き、審査に出す管理画面 |
| Play Console | The same thing for Google Play | Google Play の同じ役割の管理画面 |
| Guideline 2.1, 5.1.1 and so on | The numbered rules Apple reviews against. A rejection names the number. [App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/) | Apple の審査の規則の番号。リジェクトの連絡に書かれている |
| Review notes | The box where you tell the reviewer how to use your app | 審査の担当者に、アプリの使い方を伝える欄 |
| Demo account | A login you make only for the reviewer | 審査の担当者だけに渡すログイン |
| Closed test | A Google Play test that only people you invite can join | 招待した人だけが参加できる Google Play のテスト |
| D-U-N-S number | A nine-digit company number from Dun & Bradstreet. Organizations need it to enroll. [Apple](https://developer.apple.com/help/account/membership/D-U-N-S/) | 会社を見分ける9桁の番号。組織で登録するときに要る |
| IARC questionnaire | The questions in Play Console that give your app its age rating | 年齢の区分を決めるために Play Console で答える質問 |
| Trader status | In the EU, whether you offer the app as a business. A trader's contact details are shown on the store page. [EU section 3](EU-REGULATORY-2026.md#3-eu-digital-services-act-trader-status-hard) | EUで、事業として配るかどうかの申告。事業者は連絡先がストアに載る |

## Words from code and builds

| Word | In plain words | 日本語 |
|---|---|---|
| SDK | A ready-made part from another company inside your app, such as analytics, ads or login. The same word also names Apple's and Google's own toolkits, as in "iOS 26 SDK" | アプリに組み込んだ他社の部品。Apple や Google の開発用の道具一式も SDK と呼ぶ |
| Privacy manifest | A file named `PrivacyInfo.xcprivacy` that says what data the app or SDK collects and why it uses certain Apple functions | 集めるデータと、特定の機能を使う理由を書くファイル |
| Required-reason API | An Apple function you may use only for a listed reason, for example reading a file's date. [Apple](https://developer.apple.com/documentation/bundleresources/describing-use-of-required-reason-api) | 決められた理由でだけ使える Apple の機能 |
| ITMS-91053 | Apple's message after an upload that the app uses such a function and no privacy manifest gives the reason. Add the reason, or update the SDK that uses it | 上の機能を使う理由が書かれていない、という Apple からの連絡。理由を書き足すか、使っている部品を更新する |
| Target API level | The Android version your app says it was built and tested for. Google raises the minimum every year. [Section 2.5](PLATFORM-MECHANICS-2026.md#25-target-api-level-annual-bump-hard) | アプリが対象とする Android の版。下限は毎年上がる |
| Foreground Service types | Android labels for work that keeps running while the user sees a notification, such as playing music. Each one used is named in the app and declared in Play Console. [Android](https://developer.android.com/about/versions/14/changes/fgs-types-required) | 通知を出したまま動き続ける処理（音楽の再生など）の種類。アプリと Play Console の両方に書く |
| Notarization | Apple's automatic check of a Mac app you give out yourself, outside the Mac App Store. Stapling attaches the result to the app. [Apple](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) | Mac App Store の外で配るMacアプリを、Apple が自動で点検する仕組み |

## Security words

These are in the [security part of the checklist](PRE-SUBMISSION-CHECKLIST.md#mobile-security-and-best-practices).

| Word | In plain words | 日本語 |
|---|---|---|
| Keychain, Keystore | The protected place on iPhone and on Android for passwords and keys | パスワードや鍵をしまう、端末の保護された場所 |
| TLS, HTTPS | Encryption for what the app sends over the network | 通信の暗号化 |
| Certificate pinning, SPKI hash | The app accepts only a server whose key it already knows. Most apps do not need it. The SPKI hash is a short fingerprint of that key. If the key changes and there is no backup pin, the app stops connecting | 知っている鍵のサーバーにだけつなぐ仕組みと、その鍵の指紋。予備がないと、鍵を替えたときにつながらなくなる |
| OAuth, OIDC | The standards behind "Sign in with ..." | 「〜でログイン」の仕組みの標準 |
| PKCE | A one-time proof added to that login, so a stolen login code cannot be used. [RFC 7636](https://www.rfc-editor.org/rfc/rfc7636) | そのログインに足す、1回だけの証明。盗まれたコードを使えなくする |

## Legal words

Plain explanations, not legal advice.

| Word | In plain words | 日本語 |
|---|---|---|
| Provider (EU AI Act) | Whoever develops an AI system, or has one developed, and offers it under their own name, free or paid. The law also calls you a "downstream provider" when your AI system is built on someone else's model. [Article 3(3) and (68)](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-3) | AIの仕組みを作り（または作らせ）、自分の名前で出す人や会社。有料か無料かは問わない |
| Deployer (EU AI Act) | Whoever uses an AI system under their own authority, except for personal, non-professional use. You can be both. [Article 3(4)](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-3) | AIの仕組みを仕事などで使う人や会社。個人の私用は除く。作る側と両方に当たることもある |
| EN 301 549 | The European standard for making software usable by people with disabilities. It has a chapter for apps. [ETSI, PDF](https://www.etsi.org/deliver/etsi_en/301500_301599/301549/03.02.01_60/en_301549v030201p.pdf) | 障害のある人も使えるようにするための欧州の規格 |
| WCAG | The worldwide guidelines that standard and many laws point to. AA is the level usually asked for. [W3C](https://www.w3.org/WAI/standards-guidelines/wcag/) | 使いやすさの国際的な指針。多くの法律が「AA」の段階を求める |
| COPPA | The US law on collecting data from children under 13. [Section 2.1](GLOBAL-REGULATORY-2026.md#21-coppa-and-the-amended-coppa-rule-ftc) | 13歳未満の子どものデータについての米国の法律 |
| OFAC SDN list | The US government's list of people and companies that US persons may not do business with. [OFAC](https://ofac.treasury.gov/faqs/topic/1631) | 米国の政府が取引を禁じている人や会社の一覧 |
| PCI SAQ | The self-check form for a business that takes card payments itself. There are several, and how you take payments decides which. Selling only through Apple or Google billing is not this case. [PCI Council](https://www.pcisecuritystandards.org/merchants/) | カードの支払いを自分で受ける事業者が使う自己点検の用紙 |
| UGC | User-generated content. Anything users post that others can see | 利用者が投稿し、ほかの人が見られる内容 |
| CyberTipline | The US centre where child sexual abuse material is reported. [NCMEC](https://report.cybertip.org/) | 児童の性的虐待の画像などを通報する米国の窓口 |

A word is missing? [Ask a question](https://github.com/TaigaShinohara/LaunchTower/issues/new?template=question.md), and it can be added here.
