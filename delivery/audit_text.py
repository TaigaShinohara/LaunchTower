"""A short Japanese reading of an audit's output, for the screens a person reads first.

The audits (the source guard, the build settings check, the listing audit) print English. This module counts what they
found and names each finding in Japanese where a name is listed here; the output itself is kept beside the summary and
is never changed. The names say what a finding is about. They decide nothing: the rule, its severity and its fix are
the audit's own, in the output."""
import re

FINDING = re.compile(r"^\s*\[(CRITICAL|HIGH|MEDIUM|LOW)\]\s+([A-Z][A-Z0-9.]*(?:-[A-Z0-9.]+)+)[ \t]*(.*)$", re.M)
DEADLINES = "== Regulatory Compliance Deadline Status =="
DEADLINE = re.compile(r"^\[(?:CRITICAL|HIGH|MEDIUM|LOW)\] ", re.M)
LEVEL = {"CRITICAL": "重大", "HIGH": "高", "MEDIUM": "中", "LOW": "低"}
STOPS = ("CRITICAL", "HIGH")
SHOWN = 8

# What a finding is about, by its ID. A finding not listed keeps the audit's own words.
MANUAL_CHECKS = {
    "DEMO-ACCOUNT": "審査用アカウントでのログイン",
    "LIVE-BACKEND": "本番サーバーの稼働と審査用データ",
    "REVIEW-NOTES": "審査メモにある各機能への手順",
    "SCREENSHOTS-MATCH-BUILD": "掲載画像とこのビルドの一致",
    "ACCOUNT-DELETION-DEVICE-TEST": "実機でのアカウント削除",
    "PRIVACY-LABELS-MATCH-RUNTIME": "データ収集の申告と実際の動作の一致",
    "IAP-REACHABLE-BY-REVIEWER": "審査担当者によるアプリ内購入",
}
NAMES = {
    **{f"MANUAL-{key}-{suffix}": f"{title}（{status}）"
       for key, title in MANUAL_CHECKS.items()
       for suffix, status in (("FAILED", "手動確認で問題あり"), ("INVALID", "記録形式に誤りあり"), ("UNVERIFIED", "未確認"))},
    "MANUAL-READINESS-BUILD-MISMATCH": "手動確認の版とビルド番号が対象と一致しません",
    "MANUAL-READINESS-MISSING": "手動確認の記録が必要です",
    "MANUAL-READINESS-UNREADABLE": "手動確認の記録を読み取れません",
    "MANUAL-READINESS-UNREAD": "手動確認の記録を読むにはPython 3が必要です",
    "MANUAL-READINESS-NOTES-INVALID": "対象外の理由を記録するnotesの形式を直してください",
    "MANUAL-READINESS-DUPLICATE-KEY": "手動確認の記録に重複した項目があります",
    "MANUAL-READINESS-STALE": "このビルドで手動確認をやり直し、確認日を更新してください",
    "MANUAL-READINESS-ENFORCE-INVALID": "手動確認のenforceにはtrueかfalseを指定してください",
    "MANUAL-READINESS-UNKNOWN-CHECK": "手動確認の項目名をテンプレートと照合してください",
    "BOTH-MISSING-REQUIRED-METADATA": "必須の掲載欄が空です",
    "BOTH-MISSING-PRIVACY-POLICY": "掲載情報にプライバシーポリシーのURLがありません",
    "GOOGLE-MISSING-CONTACT-EMAIL": "掲載情報に連絡先メールがありません",
    "APPLE-MISSING-SUPPORT-URL": "掲載情報にサポートURLがありません",
    "BOTH-INVALID-METADATA-URL": "掲載情報のURLの形が正しくありません",
    "BOTH-UNREACHABLE-METADATA-URL": "掲載情報のURLが開けません",
    "BOTH-PLACEHOLDER": "ソースに仮の文言が残っています",
    "BOTH-METADATA-DECORATION": "掲載文が文字数を超えているか、使えない装飾があります",
    "BOTH-LISTING-COUNT-CLAIM": "掲載文の数字を、アプリの実際の数と照らしてください",
    "BOTH-LISTING-WEAK": "掲載文に、見つけてもらいにくい点があります（審査には関わりません）",
    "BOTH-LISTING-UNTRANSLATED": "別の言語と同じ文のままの欄があります",
    "APPLE-2.3-KEYWORD-FORMAT": "キーワードの書き方を直してください",
    "APPLE-2.3-CURSE-WORD": "掲載文に不適切な語があります",
    "APPLE-2.3-CROSS-PLATFORM-REFERENCE": "掲載文が、ほかのプラットフォームやストアに触れています",
    "APPLE-2.3-FUTURE-FUNCTIONALITY": "掲載文が、この版にない機能を約束しています",
    "APPLE-2.3-NEGATIVE-APPLE-SENTIMENT": "掲載文が、iOSの不具合やAppleを否定的に書いています",
    "APPLE-3.1.2-MISLEADING-PRICING": "サブスクリプションの請求額より、月あたりの金額が目立っています",
    "APPLE-2.1-REVIEW-NOTES-INCOMPLETE": "審査メモに、必要な項目が足りません",
    "CHINA-AI-REFERENCES": "中国向けの掲載文が、外部のAIサービスに触れています",
    "GOOGLE-MISSING-PRIVACY-POLICY": "アプリの中に、プライバシーポリシーのリンクや本文が見つかりません",
    "APPLE-5.1.1-MISSING-PRIVACY-POLICY": "プライバシーポリシーが見つかりません",
    "BOTH-SECURE-STORAGE": "認証情報を、暗号化しない保存先へ書いている行があります",
    "ANDROID-R8-OPTIMIZATION-MISSING": "リリースビルドでR8（縮小・最適化）が有効になっていません",
    "GOOGLE-12-TESTER-RULE": "個人アカウントのクローズドテストの条件を確かめてください",
    "APPLE-EXPORT-COMPLIANCE-MISSING": "暗号化の申告（ITSAppUsesNonExemptEncryption）がありません",
    "GOOGLE-DATASAFETY-MISMATCH": "Data safetyの申告と、アプリの動きが合っていない可能性があります",
    "APPLE-5.1.2-MISSING-ATT": "追跡するSDKがあるのに、App Tracking Transparencyの確認がありません",
    # ここから下は data/rejection-patterns.json の題を、同じ内容のまま日本語にしたもの。題にないことは足さない。
    # Apple: 審査の準備と掲載
    "APPLE-1.2-UGC-24H-ACTION": "ユーザーが投稿する内容に、必要な管理の仕組みがありません",
    "APPLE-2.1-CLOUD-NOT-IN-PRODUCTION": "iCloudやCloudKitのスキーマが、本番環境に反映されていません",
    "APPLE-2.1-DEBUG-FEATURES": "デバッグ用やテスト用の機能が、本番ビルドに入っています",
    "APPLE-2.1-MISSING-DEMO-ACCOUNT": "アカウントが要るアプリなのに、審査用のデモアカウントがありません",
    "APPLE-2.1-PLACEHOLDER-CONTENT": "ビルドに仮の内容が残っています",
    "APPLE-2.1-STAGING-BACKEND": "接続先が、ステージング環境かlocalhostになっています",
    "APPLE-2.3-AGE-RATING-2026": "2026年の新しい年齢制限の質問に答えたかを、App Store Connectで確かめてください",
    "APPLE-2.3.4-DEVICE-FRAMES-PREVIEW": "プレビュー動画で、アプリの周りに端末の枠があります",
    "APPLE-2.3.6-SOCIAL-MEDIA-DECLARATION": "ソーシャルメディアの機能を、提出の前に申告していません",
    "APPLE-2.3.14-CREATIVE-ASSET-CONTENT": "クリエイティブ素材に、価格、確かめられない主張、誤解を招く言及のどれかがあります",
    "APPLE-2.4.5-UNUSED-ENTITLEMENTS": "宣言しているのに使っていないエンタイトルメントがあります",
    "APPLE-2.5.1-PRIVATE-API": "非公開のAPIか、非推奨のフレームワークを使っています",
    "APPLE-2.5.5-IPV4-ONLY-NETWORKING": "IPv4だけの通信は、IPv6だけの審査用ネットワークで失敗します",
    "APPLE-2.5.19-HIDDEN-OR-DORMANT-FEATURE": "隠した機能、眠らせた機能、説明のない機能があるか、審査の後で内容が入れ替わります",
    "APPLE-5.2.5-APPLE-DEVICE-IMAGE": "アイコンかスクリーンショットに、Appleの端末の画像か商標があります",
    "APPLE-5-TRAFFICKING-CHILD-EXPLOITATION": "人身取引や子どもの搾取を助けるアプリに当たらないかを確かめてください",
    "APPLE-ENROLLMENT-VERIFICATION-PENDING": "デベロッパーアカウントが有効になる前に、公開を予定しています",
    "APPLE-GAMBLING-BRAZIL-LICENSE": "ブラジルの固定オッズ賭博の免許がありません",
    # Apple: 課金とサインイン
    "APPLE-3.1.1-EXTERNAL-PAYMENT": "デジタル商品を、アプリ内課金の外で販売しています",
    "APPLE-3.1.1-EXTERNAL-LINK-REGION-GATING": "外部購入のリンクを、すべての国や地域のストアで表示しています",
    "APPLE-3.1.2-SUBSCRIPTION-TERMS-LINKS": "自動更新のサブスクリプションなのに、アプリの中に利用規約のリンクがありません",
    "APPLE-RESTORE-PURCHASES-MISSING": "非消耗型の購入があるのに、購入を復元する操作がありません",
    "APPLE-4.0-SIWA-UX": "「Appleでサインイン」の見せ方や流れが、決まりに合っていません",
    "APPLE-4.0-SIWA-RELAY-DOMAIN": "メールアドレスの検証が、「Appleでサインイン」の中継アドレス（private.icloud.com）を受け付けません",
    "APPLE-4.2-WEB-WRAPPER": "Webページを包んだだけで、加えた価値がありません",
    "APPLE-4.5.3-LIVE-ACTIVITY-SPAM": "ライブアクティビティを、宣伝や求められていない通知に使っています",
    "APPLE-4.8-SOCIAL-LOGIN-ONLY": "他社のソーシャルログインがあるのに、同等の代わりの手段がありません",
    # Apple: プライバシーとデータ
    "APPLE-5.1.1-MISSING-USAGE-DESCRIPTION": "機密性の高いフレームワークを使うのに、用途の説明文がありません",
    "APPLE-5.1.1-NO-ACCOUNT-DELETION": "アカウントを作れるのに、アプリの中で削除できません",
    "APPLE-5.1.1-UNNECESSARY-DATA": "主な機能に関係のない個人データを必須にしています",
    "APPLE-5.1.1-VAGUE-PURPOSE-STRING": "権限の用途の説明文が、一般的すぎるか空です",
    "APPLE-5.1.1-PRE-PROMPT-ALLOW-BUTTON": "権限を求める前の画面に、「許可」という名前のボタンがある可能性があります",
    "APPLE-5.1.1-RESCIND-CONSENT-UNHANDLED": "Declared Age Rangeを使うのに、RESCIND_CONSENTを処理していません",
    "APPLE-5.1.2-AI-NO-CONSENT-MODAL": "個人データを他社のAIへ渡すのに、同意の確認画面がありません",
    "APPLE-5.1.3-HEALTH-DATA-ICLOUD": "健康データがiCloudへ入る可能性があります",
    "APPLE-ACCOUNT-DELETION-WEAK": "アカウントの削除が、メールでの依頼か利用停止だけです",
    "APPLE-PRIVACY-MANIFEST-MISSING": "理由の申告が要るAPIか他社のSDKがあるのに、プライバシーマニフェストがありません",
    "APPLE-PRIVACY-NUTRITION-LABELS": "プライバシーラベルに、データの種類の申告が足りません",
    # Apple: プライバシーマニフェストの中身（scripts/validate-privacy-manifest.py とガードが出す）
    "APPLE-MANIFEST-UNREADABLE": "プライバシーマニフェストを読み取れません",
    "APPLE-MANIFEST-BAD-VALUE": "プライバシーマニフェストに、形の正しくない値があります",
    "APPLE-MANIFEST-TYPE-INCOMPLETE": "プライバシーマニフェストの収集データの種類に、足りない項目があります",
    "APPLE-MANIFEST-NO-PURPOSE": "プライバシーマニフェストの収集データに、目的がありません",
    "APPLE-MANIFEST-BAD-PURPOSE": "プライバシーマニフェストに、定義にない目的の値があります",
    "APPLE-MANIFEST-TRACKING-CONTRADICTION": "追跡に使うと記したデータがあるのに、NSPrivacyTrackingがfalseです",
    "APPLE-MANIFEST-API-TYPES-EMPTY": "NSPrivacyAccessedAPITypesが空の配列です",
    "APPLE-MANIFEST-API-TYPE-MISSING": "NSPrivacyAccessedAPITypesの項目に、APIの種類がありません",
    "APPLE-MANIFEST-API-NO-REASON": "使うAPIの申告に、理由コードがありません",
    "APPLE-MANIFEST-VALIDATOR-UNAVAILABLE": "プライバシーマニフェストの中身は検査できていません（同梱の検査かpython3がありません）",
    "APPLE-ITMS-91064-TRACKING-NO-DOMAINS": "NSPrivacyTrackingがtrueなのに、NSPrivacyTrackingDomainsが空です",
    "APPLE-ITMS-91064-DOMAINS-NO-TRACKING": "NSPrivacyTrackingDomainsに値があるのに、NSPrivacyTrackingがfalseです",
    # Apple: 今後の変更と対応OS
    "APPLE-ODR-DEPRECATED-27": "On-Demand Resourcesをまだ使っています",
    "APPLE-IMAGEPLAYGROUND-IMAGECREATOR-DISCONTINUED": "ImageCreatorの呼び出しは、iOS 27で動かなくなります",
    "APPLE-ASCAPI-AGERATING-ENDPOINT-REMOVED": "CIが、App Store Connect APIの削除された年齢制限のエンドポイントを呼んでいます",
    "APPLE-MACOS-ROSETTA-SUNSET": "Intel専用のmacOSバイナリです（RosettaはmacOS 26か27の後で終わります）",
    "APPLE-MIN-DEPLOYMENT-TARGET-IOS13": "iOSの最低対応バージョンが、iOS 13より前です",
    # Apple: アクセシビリティ
    "APPLE-ACCESSIBILITY-VOICEOVER": "VoiceOverへの対応がないか、足りません",
    "APPLE-ACCESSIBILITY-DYNAMICTYPE": "Dynamic Typeに対応していないか、上書きしています",
    "APPLE-ACCESSIBILITY-COLORCONTRAST": "色のコントラストと、システムの表示設定に対応していません",
    "APPLE-ACCESSIBILITY-REDUCEMOTION": "「視差効果を減らす」の設定に対応していません",
    "APPLE-ACCESSIBILITY-KEYBOARD": "キーボードでの操作と、フォーカスの表示に対応していません",
    "APPLE-ACCESSIBILITY-HAPTICS": "触覚フィードバックについての助言です（審査の要件ではありません）",
    # Google Play と Android: 権限
    "ANDROID-RUNTIME-PERMISSIONS": "機密性の高い権限を、理由の説明なしで求めています",
    "ANDROID-USER-DATA-DISCLOSURE": "機密性の高いユーザーデータについて、目立つ開示がありません",
    "ANDROID-HEALTH-PERMISSIONS": "健康やフィットネスのデータを使うのに、Health Connectの申告がありません",
    "ANDROID-QUERY-ALL-PACKAGES": "QUERY_ALL_PACKAGESを、認められた用途なしで使っています",
    "ANDROID-OVERLAY-TAPJACKING": "ほかのアプリの上に重ねて表示する権限があります（タップジャッキングやマルウェアの兆候とみなされます）",
    "ANDROID-LOCAL-NETWORK-PERMISSION": "実行時の権限ACCESS_LOCAL_NETWORKなしで、ローカルネットワークへアクセスしています",
    "GOOGLE-PERM-ACCESSIBILITY-MISUSE": "AccessibilityServiceを、アクセシビリティ以外の目的で使っています",
    "GOOGLE-PERM-ALL-FILES": "すべてのファイルへのアクセスを、条件に合う用途なしで使っています",
    "GOOGLE-PERM-BACKGROUND-LOCATION": "バックグラウンドの位置情報を、条件に合う主な機能なしで使っています",
    "GOOGLE-PERM-SMS-CALLLOG": "SMSか通話履歴を、承認された主な用途なしで使っています",
    "GOOGLE-PHOTO-VIDEO-PERMISSIONS-DECLARATION": "Androidの写真選択ツールを使わずに、READ_MEDIA_IMAGESかREAD_MEDIA_VIDEOを宣言しています",
    "GOOGLE-CONTACTS-PICKER-REQUIRED": "連絡先の選択ツールで足りる場面で、READ_CONTACTSを求めています",
    "GOOGLE-LOCATION-BUTTON-SCOPE": "Androidの位置情報ボタンの指定なしで、位置情報を求めています",
    "GOOGLE-FGS-GEOFENCE-REMOVED": "フォアグラウンドサービスを、ジオフェンスに使っています",
    "ANDROID-FGS-SPECIAL-USE-UNDECLARED": "specialUseのフォアグラウンドサービスに、サブタイプの指定がありません",
    # Google Play と Android: データ、広告、アカウント
    "ANDROID-ADVERTISING-ID": "広告IDを使っているのに、開示か無効にする手段がありません",
    "ANDROID-ACCOUNT-DELETION-URL": "アカウントを作れるのに、アプリの中での削除とデータ削除のURLがありません",
    "ANDROID-INSECURE-BACKUP": "バックアップが有効で、機密データを除外していません",
    "ANDROID-RESTORE-CREDENTIALS-REQUIRED": "新しい端末で、サインインの状態が引き継がれません",
    "GOOGLE-FAMILIES-AD-SDK": "子ども向けのアプリに、要件に合わない広告SDKがあります",
    "GOOGLE-PLAY-AGE-SIGNALS-MISUSE": "Play Age Signals APIが、広告か分析のSDKと一緒に入っています",
    # Google Play と Android: 課金
    "GOOGLE-PLAY-BILLING": "デジタル商品を、Play Billingを使わずに販売しています",
    "GOOGLE-PLAY-BILLING-V8-REQUIRED": "Play Billing Libraryが、バージョン8より古いです",
    "GOOGLE-PAYMENTS-DONATION-LINK": "アプリの中の寄付のリンクが、Playの課金の外の支払いページへ向いています",
    "GOOGLE-PLAY-CHARGEBACK-LIABILITY": "Playの課金を使うのに、チャージバックの異議への対応がありません（費用は開発者の負担になりました）",
    "GOOGLE-AGENTIC-DIGITAL-PURCHASE": "AIやエージェントを通したデジタル商品の購入が、Play Billingを通っていません",
    # Google Play と Android: ビルドと配布
    "GOOGLE-TARGET-API": "対象のAPIレベルが、いま求められる水準に届いていません",
    "GOOGLE-TARGET-API-UNCHECKED": "リリースビルドの対象SDKを、確かめられませんでした",
    "ANDROID-DEBUGGABLE-RELEASE": "Playへ出すビルドが、デバッグ可能になっています",
    "ANDROID-64BIT-ABI-MISSING": "32ビットのネイティブABIがあるのに、64ビットのビルドがありません",
    "ANDROID-DYNAMIC-CODE-LOADING": "実行時にコードを読み込んでいます",
    "GOOGLE-ADAPTIVE-TIER3-ORIENTATION-LOCK": "折りたたみ端末で、画面の向きを固定しているか、サイズの変更を受け付けません",
    "GOOGLE-ORG-REGISTRATION-REQUIRED": "規制のある分野のアプリを、個人のデベロッパーアカウントから公開しています",
    "GOOGLE-PLAY-APP-REGISTRATION-MISSING": "Playのアプリのパッケージ名が、デベロッパーの確認に登録されていません",
    "GOOGLE-UNRATED-APP-BANNED": "コンテンツのレーティングがないまま、公開か更新をしています",
    "GOOGLE-MISLEADING-LISTING": "掲載文が、アプリにない機能をうたっています",
    # Google Play: 生成AIとチャット
    "GOOGLE-GENAI-NCII-CONTROLS": "画像や動画を生成するアプリに、NCII（同意のない性的コンテンツ）への対策と、すべての機能を使えるテストアカウントがありません",
    "GOOGLE-ANON-CHAT-MINOR-BLOCK": "ランダムや匿名のチャットアプリに、未成年を止める仕組みと子どもの安全の基準がありません",
    # Android: アクセシビリティ
    "ANDROID-ACCESSIBILITY-TALKBACK": "TalkBackへの対応がないか、無効になっています",
    "ANDROID-ACCESSIBILITY-FONTSCALING": "文字の大きさをdpで指定していて、文字サイズの設定が効きません",
    "ANDROID-ACCESSIBILITY-HIGHCONTRAST": "色を直接指定していて、ハイコントラストの設定が効きません",
    "ANDROID-ACCESSIBILITY-SCANNER": "タップできる範囲が48dpより小さい箇所があります",
    # 両ストア
    "BOTH-AI-GENERATED-CONTENT": "生成AIの出力に、モデレーションや安全対策がありません",
    "BOTH-FINGERPRINTING": "端末のフィンガープリントで、ユーザーを追跡しています",
    "BOTH-SDK-SUPPLY-CHAIN": "同梱した他社のSDKが、このアプリの名義でポリシーに違反しています",
    "BOTH-UNSAFE-DEEPLINK": "重要な操作に、検証していない独自のディープリンクを使っています",
    "BOTH-LOOTBOX-ODDS": "ランダムに報酬が出る仕組みで、確率を開示していません",
    "BOTH-SUBSCRIPTION-HARD-CANCEL": "登録は1タップなのに、サブスクリプションの解約には電話、郵送、来店のどれかが要ります",
    "BOTH-WITHDRAWAL-BUTTON-MISSING": "EUの消費者との契約に要る、目立つ撤回のボタンか機能がありません",
    "BOTH-GPSR-COMPLIANCE-MISSING": "EUのGPSRが求める、製造者の情報か製品安全の警告の表示がありません",
    "BOTH-E-EVIDENCE-COMPLIANCE-MISSING": "EUのe-Evidenceパッケージに向けた、法定代理人か緊急のデータ提出の手順がありません",
    "BOTH-US-ASAA-AGE-SIGNALS-MISSING": "米国の州のASAAの義務に向けた、ストアの年齢シグナルとの連携がありません",
    # Flutter、React Native、Ionic
    "FLUTTER-PRIVACY-MANIFEST-MISSING": "Flutterのプラグインが理由の申告が要るAPIを使うのに、PrivacyInfo.xcprivacyがありません",
    "FLUTTER-NO-IOS-RUNNER-FOUND": "pubspec.yamlの隣に、ios/Runnerが見つかりません",
    "RN-PRIVACY-MANIFEST-MISSING": "React Nativeのネイティブモジュールが理由の申告が要るAPIを使うのに、PrivacyInfo.xcprivacyがありません",
    "RN-OTA-UNDECLARED": "JSバンドルを配信後に更新する仕組みを、開示していません",
    "IONIC-4.2-THIN-WRAPPER": "WebViewを包んだだけで、ネイティブの機能が足りません",
    "IONIC-UIWEBVIEW-DEPRECATED": "ソースに、廃止されたUIWebViewという語があります",
    "IONIC-PRIVACY-MANIFEST-MISSING": "CapacitorやCordovaのプラグインがネイティブSDKを包んでいるのに、PrivacyInfo.xcprivacyがありません",
    # Web
    "WEB-COOKIE-CONSENT": "同意を得る前に、必須でないCookieを設定しています",
    "WEB-GDPR-COMPLIANCE": "GDPRに沿った管理なしで、Webの個人データを処理しています",
    "WEB-TRACKING-TECHNOLOGIES": "同意を得ずに、他社の追跡の仕組みを読み込んでいます",
    "WEB-LOCAL-STORAGE": "機密性の高い個人データを、暗号化せずにlocalStorageへ保存しています",
    "WEB-SESSION-STORAGE": "セッションの機密情報を、保護なしでsessionStorageへ保存しています",
    "WEB-INDEXEDDB": "構造化した個人データを、保護の仕組みなしでIndexedDBへ保存しています",
}

# The same ID, reported by the listing audit. Its line names the field in brackets, so the place to fix is the listing.
LISTING_NAMES = {
    "BOTH-PLACEHOLDER": "掲載文に仮の文言が残っています",
}


def findings(output):
    """Each finding the output lists, in its order: severity, ID and the words that follow the ID on its line."""
    listed = (output or "").split(DEADLINES)[0]
    return [{"severity": level, "id": name, "text": text.strip()} for level, name, text in FINDING.findall(listed)]


def summary(output, check=None):
    """The findings counted and named in Japanese, or None when the output lists none (a message, not an audit)."""
    if check and check.get("name") == "source" and check.get("audit_complete") and check.get("findings"):
        # Keep the original report for inspection, but count only the findings still open on this build.
        found = [{"severity": row["severity"].upper(), "id": row["id"], "text": row["title"]}
                 for row in check["findings"] if "resolution" not in row]
    else:
        found = findings(output)
    if not found:
        return None
    count = {level: sum(1 for row in found if row["severity"] == level) for level in LEVEL}
    stops = count["CRITICAL"] + count["HIGH"]
    others = count["MEDIUM"] + count["LOW"]
    lines = [(f"提出の前に、直すか当てはまらないと確かめる指摘が{stops}件あります（重大{count['CRITICAL']}件・高{count['HIGH']}件）。" if stops else
              "提出を止める指摘はありません。")
             + (f"ほかに、確かめる指摘が{others}件あります（中{count['MEDIUM']}件・低{count['LOW']}件）。" if others else "")]
    ordered = sorted(found, key=lambda row: list(LEVEL).index(row["severity"]))
    for row in ordered[:SHOWN]:
        # 監査の行に続く語は、対象の欄や言語（かっこ書き）か、英語の題。日本語の名前があれば、題は繰り返さない。
        scope = row["text"] if row["text"].startswith("(") else ""
        name = (LISTING_NAMES.get(row["id"]) if scope else None) or NAMES.get(row["id"]) or (row["text"] if not scope else "")
        lines.append(f"・［{LEVEL[row['severity']]}］" + "　".join(part for part in (name, scope, row["id"]) if part))
    if len(ordered) > SHOWN:
        lines.append(f"・ほか{len(ordered) - SHOWN}件")
    deadlines = len(DEADLINE.findall(output.split(DEADLINES)[1])) if DEADLINES in output else 0
    if deadlines:
        lines.append(f"規制の期限が{deadlines}件挙がっています。このアプリに当てはまるとは限りません。監査の出力で確かめてください。")
    return "\n".join(lines)
