"""What the first-run guide says beside each question for a person who is adding an app for the first time.

brief      one short sentence that is always shown. The full `hint` stays one click away.
check      what to look at before going on. It is always shown, never folded: these answers cost money, are a legal
           declaration, are public, or cannot be taken back.
recommend  the answer that is safe to take as it is: a value, or FOUND for whatever the app folder shows. Left out for a
           fact only the person knows and for an answer that cannot be taken back, so the mark is never a false comfort."""

FOUND = "found"
DECLARE = "ストアへの申告です。実際の動きと合っているか確かめます。"


def row(brief, check="", recommend=""):
    return {"brief": brief, **({"check": check} if check else {}), **({"recommend": recommend} if recommend else {})}


GUIDE = {
    "repo": row("アプリのソースが入ったフォルダを選びます。読むだけで、書き換えません。"),
    "platforms": row("アプリを出すストアです。", recommend=FOUND),
    "name": row("ストアに出る名前です。後から変えられます。", recommend=FOUND),
    "bundle": row("ストアがアプリを見分けるためのIDです。", "ストアに登録するか、ビルドを送った後は変えられません。"),
    "package_name": row("Google Playがアプリを見分けるためのIDです。", "ストアに登録した後は変えられず、使い回しもできません。"),
    "default_language": row("ストアの紹介文のもとになる言語です。"),
    "locales": row("ストアの紹介文を用意する言語です。後から足せます。", recommend=FOUND),
    "sku": row("App Storeで自分だけが見る管理用の名前です。", "App Storeに登録した後は変えられません。"),
    "app_type": row("Google Playでの分類です。後から変えられます。"),
    "price_type": row("アプリを手に入れるのに、お金がかかるかです。", "有料なら、契約や口座の手続きが増えます。"),
    "purchases": row("アプリの中で支払いがあるかを選びます。", "「はい」なら、契約や口座の手続きが増えます。"),
    "base_territory": row("値段の基準にする国です。日本は JPN と書きます。", "ほかの国の値段は、ここを基準にストアが決めます。"),
    "base_price": row("基準の国での値段です。例　JPY 500", "実際に請求される金額のもとになります。"),
    "products": row("アプリの中で売る商品を、1行に1つずつ書きます。", "商品のIDは、保存した後に変えられません。"),
    "distribution": row("アプリを配る国です。あとから変えられます。", "配りたくない国がないかだけ確かめます。", "easy"),
    "distribution_countries": row("配る国に印を付けます。", "印のない国では配られません。"),
    "bundle_confirm": row("確認表の値でよければ「はい」を選びます。", "IDは、ストアに登録した後は変えられない前提で決めます。"),
    "framework": row("アプリを作っている道具です。組み立て方が決まります。", recommend=FOUND),
    "pages_place": row("プライバシーポリシーとサポートのページを置く場所です。無料で作れます。", recommend="github_pages"),
    "pages_connect": row("ページを公開するときのGitHubへのつなぎ方です。", "パスワードやコードは、ここには入力しません。", "later"),
    "pages_status": row("ポリシーのページが、もう開けるかを選びます。"),
    "contact_public": row("ストアに載せる連絡先の種類です。", "ここで選ぶアドレスは、だれでも見られます。", "app"),
    "contact_private": row("ストアと審査の担当だけが見る連絡先の種類です。", recommend="same"),
    "contact_ready": row("そのアドレスでメールを受け取れるかを選びます。"),
    "listing_copy": row("ストアの紹介文をだれが書くかです。下書きを頼んでも、確認するまで使われません。", recommend="draft"),
    "listing_languages": row("紹介文の下書きの言語です。"),
    "listing_tone": row("紹介文の雰囲気です。", recommend="none"),
    "tester_plan": row("公開の前に、だれが試すかです。"),
    "tester_count": row("試す人の数です（自分も入れます）。"),
    "tester_emails": row("試す人のアドレスがそろっているかです。アドレスは入力しません。", recommend="later"),
    "version": row("使う人に見える番号です。", recommend=FOUND),
    "build": row("出し直すたびに増やす番号です。", recommend=FOUND),
    "apple_account": row("App Storeに出すための会員登録です。", "未加入なら、年会費と本人確認が必要です。"),
    "play_account": row("Google Playに出すためのアカウントです。", "個人と組織では、公開までの条件が違います。"),
    "mac": row("iPhoneやMacのアプリを組み立てるのに使います。"),
    "data": row("アプリが使う人の情報を外へ送るかです。", DECLARE + "部品（SDK）の通信も含みます。"),
    "ads": row("広告が出るかです。自分のほかのアプリの宣伝も含みます。", DECLARE),
    "age": row("だれに向けたアプリかです。", DECLARE),
    "data_types": row("外へ送る情報に、すべて印を付けます。", DECLARE + "見つかった分だけでは足りないことがあります。"),
    "tracking": row("集めた情報を、他社の情報と結びつけて広告に使うかです。", DECLARE),
    "regulated": row("当てはまる分野に、すべて印を付けます。", DECLARE + "見つかった分だけでは足りないことがあります。"),
    "sensitive_content": row("暴力、性的な内容、酒やたばこ、医療、賭け事、制限のないWeb閲覧、チャットなどがあるかです。",
                             DECLARE + "1つでもあれば「あり」。全部の種類は「くわしく」にあります。"),
    "ugc": row("使う人が書いた文や写真を、ほかの人が見られるかです。", DECLARE),
    "ai": row("文章や画像をAIが作る機能があるかです。", DECLARE),
    "account_creation": row("アプリの中で会員登録できるかです。", "登録できるなら、消す方法も必要です。"),
    "app_access": row("審査の人が、ログインなどをしないと使えないかです。", "必要なら、審査用のアカウントを用意します。"),
    "rights": row("使っている画像、音、文章を配ってよいかです。", DECLARE),
    "encryption": row("暗号を使う機能の申告です。", "法律に関わる申告です。分からなければ「未定」のままにします。"),
    "apple_category": row("App Storeで並ぶ売り場です。2つまで選べます。", recommend=FOUND),
    "copyright_holder": row("App Storeに出る権利者の名前です。例　Example Inc.", "自分か会社の名前で合っているか確かめます。"),
}

# Said instead of `check` while Google Play is one of the chosen stores.
PLAY_CHECK = {
    "default_language": "Google Playで後から変えられるかは未確認です。変えない前提で選びます。",
    "price_type": "Google Playでは、一度無料で出すと有料に変えられません。",
    "tester_plan": "Google Playの新しい個人アカウントは、12人以上での試用が必要です。",
}


def attach(fields):
    for key, words in GUIDE.items():
        fields[key].update(words)


def shown(item, platforms, found=""):
    """The question with the words for the chosen stores and the one answer that may carry the mark. `found` is the value
    the app folder gave; without it a question whose safe answer is what the folder shows carries no mark."""
    result = dict(item)
    if item["key"] in PLAY_CHECK and "android" in platforms:
        result["check"] = PLAY_CHECK[item["key"]]
    if item.get("recommend") == FOUND:
        result["recommend"] = found
    return {key: value for key, value in result.items() if key not in ("recommend", "check") or value}


# A store-screen step in plain words: (words found in the full step, title). The full step stays behind the title, so
# the official menu names are not lost. The first match wins.
STEPS = (
    ("アプリのソースのIDを", "アプリのソースのIDを、登録するIDにそろえる"),
    ("Apple Developer Program に加入", "Apple Developer Programに加入する（年会費あり）"),
    ("最新の契約に", "Appleの最新の契約に同意する"),
    ("Business の Compliance", "Apple：販売者（トレーダー）かどうかを申告する"),
    ("Paid Apps Agreement", "Apple：有料アプリの契約に同意する"),
    ("税務と銀行口座", "Apple：税と銀行口座の情報を入れる"),
    ("開発者アカウントを作成する", "Google Playの開発者アカウントを作る"),
    ("モバイルアプリで端末を確認", "Google Play：自分のAndroid端末を確認する"),
    ("本人確認（氏名", "Google Play：本人確認を済ませる"),
    ("トレーダー区分を申告する（Manage account", "Google Play：販売者（トレーダー）かどうかを申告する"),
    ("Create app の宣言", "Google Play：アプリを作る前の宣言に同意する"),
    ("お支払いプロファイルを作り", "Google：お支払いプロファイルと税率を入れる"),
    ("受取用の銀行口座", "Google：受け取り用の銀行口座を確認する"),
    ("有料にするか、アプリ内課金", "有料にするか、アプリ内課金があるかを決める"),
    ("Explicit App ID", "Apple：Bundle IDを登録する"),
    ("New App を作成", "Apple：アプリの登録ページを作る"),
    ("App Store Connect のアプリID", "Apple：できたアプリの番号をLaunch Towerに控える"),
    ("APIキー（チームキー）", "Apple：APIキーを発行する（おすすめ。無くても進めます）"),
    ("Create app を実行", "Google Play：アプリの登録ページを作る"),
    ("Play Console の開発者IDとアプリID", "Google Play：できたアプリの番号をLaunch Towerに控える"),
    ("12人のテスターを集めて", "Google Play：12人を集めてテストを始める（個人アカウントの場合）"),
    ("App pricing で", "Google Play：アプリの価格を入れる"),
    ("課金商品をストア画面に作る", "課金の商品をストアに作る"),
    ("テスター（", "テストする人のメールアドレスを、入力の直前に伝える"),
    ("メーリング リストを作る", "Google Play：テストする人の名簿を作る"),
    ("クローズドテストの国を設定", "Google Play：テストを配る国を選ぶ"),
    ("製品版の国を設定", "Google Play：公開する国を選ぶ"),
    ("App Availability で", "Apple：公開する国を選ぶ"),
    ("連絡先メールの方針", "ストアに載せる連絡先メールをどうするか決める"),
    ("メール管理画面", "連絡先用のメールの管理画面を開く"),
    ("専用のアドレスを作る", "連絡先用のメールアドレスを作る"),
    ("受信できることを確かめる", "作ったアドレスでメールが届くか確かめる"),
    ("使うアドレスをエージェントに伝える", "連絡先メールを、入力の直前に伝える"),
    ("連絡先メールのアドレスは", "連絡先メールを、入力の直前に伝える"),
    ("レーティング質問票に", "Google Play：年齢の質問票に連絡先を入れる"),
    ("Store listing contact details", "Google Play：サポート用のメールを入れる"),
    ("連絡先の氏名・メール・電話", "Apple：審査の連絡先を入れる"),
    ("審査用のアカウントを用意", "審査の担当者が使うアカウントを用意する"),
    ("Sign-in required", "Apple：審査用のアカウントを入れる"),
    ("App access の Sign-in details", "Google Play：審査用のアカウントを入れる"),
    ("下書きを、アプリのREADME", "ストアの紹介文の下書きを作る"),
    ("掲載文の下書きを読んで", "紹介文の下書きを読んで確かめる"),
    ("掲載文を下書きにするか", "ストアの紹介文を、だれが書くか決める"),
    ("審査に必要な残りの入力", "審査に必要な残りの項目を入れる"),
    ("審査への提出と公開は", "審査に出すことと公開することを、最後に承認する"),
    ("ページの置き場所を決める", "プライバシーポリシーなどのページの置き場所を決める"),
    ("つなぎ方を選ぶ", "ページを置くGitHubとのつなぎ方を選ぶ"),
    ("GitHub CLI", "GitHubにつなぐ道具を入れる"),
    ("gh auth login", "GitHubにサインインする"),
    ("ブラウザでGitHubを開く", "GitHubを開く"),
    ("GitHubのサインインと", "GitHubにサインインする"),
    ("SSHキーやgitの認証", "設定済みのGitHubの認証を使う"),
    ("今はつながない", "GitHubには、あとでつなぐ"),
    ("ページ用のリポジトリを作る", "ページを置く場所（リポジトリ）を作る"),
    ("公開の承認：", "公開するページの文面を読んで承認する"),
    ("公開するファイルをpush", "ページのファイルをGitHubに送る"),
    ("Settings > Pages", "GitHubでページの公開を有効にする"),
    ("反映まで最大10分", "ページが開くか確かめる"),
    ("公開URLを掲載原稿に書く", "公開したページのアドレスを、ストアの原稿に書く"),
    ("サポートページとプライバシーポリシーを公開する", "プライバシーポリシーとサポートページを公開する"),
)


def step_title(text):
    """The plain title of a store-screen step, or None for one this table does not know."""
    return next((title for words, title in STEPS if words in text), None)
