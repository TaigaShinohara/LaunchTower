"""Says a text for the stores a person chose. A text written for both stores names both, so a person who chose only
Google Play would read about App Store Connect, and the other way round. Each row is a phrase as written for both
stores, then as said for the App Store alone and for Google Play alone. Nothing changes while both, or neither, are
chosen. The rows only leave out or shorten what is said about the other store: they add no claim."""

APPLE = ("ios", "macos")
# Values a person typed or a file gave are never reworded.
KEPT = ("answers", "default", "value", "repo", "repo_path", "evidence", "recommend", "answer", "example")

ONE_STORE = (
    ("App Store Connectではいつでも変更できます（公式）。Google Playで変更できるかは未確認のため、変更できない前提で選びます",
     "App Store Connectではいつでも変更できます（公式）",
     "Google Playで変更できるかは未確認のため、変更できない前提で選びます"),
    ("Google Playのパッケージ名は公式に永続・再利用不可です。AppleのBundle IDは、ビルドをアップロードした後は変更できません（公式）。",
     "AppleのBundle IDは、ビルドをアップロードした後は変更できません（公式）。",
     "Google Playのパッケージ名は公式に永続・再利用不可です。"),
    ("どちらのストアも、ポリシーのURLがないと提出できない前提で進めます",
     "ポリシーのURLがないと提出できない前提で進めます",
     "ポリシーのURLがないと提出できない前提で進めます"),
    ("クローズドテストと製品版、App Storeの配信地域の設定に使います",
     "App Storeの配信地域の設定に使います",
     "クローズドテストと製品版の国の設定に使います"),
    ("Play ConsoleとApp Store Connectの掲載情報", "App Store Connectの掲載情報", "Play Consoleの掲載情報"),
    ("（例　日本語は App Store が ja、Google Play が ja-JP）", "（例　日本語は ja）", "（例　日本語は ja-JP）"),
    ("Google Playでは ja を ja-JP として登録します。", "", "Google Playでは ja を ja-JP として登録します。"),
    ("署名確認でAppleの開発者アカウントに照会する場合があります。", "署名確認でAppleの開発者アカウントに照会する場合があります。", ""),
    ("（Google Playのサポートメールと開発者プロフィール、Appleのサポートページ）",
     "（Appleのサポートページ）", "（Google Playのサポートメールと開発者プロフィール）"),
    ("なければBundle IDの末尾から作ります", "なければBundle IDの末尾から作ります", "なければパッケージ名の末尾から作ります"),
    ("App Privacy・Data safety", "App Privacy", "Data safety"),
    ("Data safety・App Privacy", "App Privacy", "Data safety"),
    ("App Privacy、Data safety", "App Privacy", "Data safety"),
    ("Bundle ID / パッケージ名", "Bundle ID", "パッケージ名"),
)


def family(platforms):
    """'apple' or 'google' when every chosen platform belongs to one store, else None."""
    chosen = set(platforms or ())
    if not chosen:
        return None
    if chosen <= set(APPLE):
        return "apple"
    return "google" if chosen == {"android"} else None


def for_stores(value, platforms):
    """The same report with each text said for the chosen store. Typed values and evidence are left as they are."""
    store = family(platforms)
    if store is None:
        return value
    column = 1 if store == "apple" else 2

    def said(item):
        if isinstance(item, str):
            for row in ONE_STORE:
                if row[0] in item:
                    item = item.replace(row[0], row[column])
            return item
        if isinstance(item, list):
            return [said(part) for part in item]
        if isinstance(item, dict):
            return {key: part if key in KEPT else said(part) for key, part in item.items()}
        return item

    return said(value)
