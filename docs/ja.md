---
title: 日本語の案内
description: App Store・Google Play への初めての提出と、リジェクトされた直後の手順。
---

# 日本語の案内

App Store と Google Play に出す前の確認と、リジェクトされた後の手順です。ここだけ読めば最初の一歩に進めます。リンク先の詳しい文書は英語です。

## 初めて提出する方

次の順に進めます。1日で終わらせる必要はありません。手順1の待ち時間のあいだに、2から先を進められます。

### 手順1. 開発者アカウントを作る（今日のうちに）

一番長い待ち時間は、アプリの外にあります。アプリが未完成でも、先に始めてください。

| | App Store（Apple） | Google Play |
|---|---|---|
| 登録するところ | [Apple Developer Program](https://developer.apple.com/jp/programs/enroll/) | [Play Console の始め方](https://support.google.com/googleplay/android-developer/answer/6112435?hl=ja) |
| 費用 | 年99米ドル（登録の画面では現地の通貨で表示） | 25米ドル（最初の1回だけ） |
| 個人で用意するもの | 2ファクタ認証を有効にした Apple Account、本名、電話番号、私書箱でない住所。成年であること | Google アカウント、本人名義のクレジットカードかデビットカード、求められたときの公的な身分証、Android の端末。18歳以上であること |
| 組織で加わるもの | D-U-N-S 番号、公開中のウェブサイト、そのドメインの仕事用メール、契約する権限 | アカウントの種類で組織を選ぶと、必要な書類が表示されます |
| 公開できるまでの待ち | Apple は日数を示していません。開発者の投稿では、登録に2〜6週間かかった例があります（[フォーラム](https://developer.apple.com/forums/thread/817247)） | 2023年11月13日より後に作った個人アカウントは、12人以上が14日続けて参加する[クローズドテスト](https://support.google.com/googleplay/android-developer/answer/14151465?hl=ja)が必要です。その後の申請の審査は、通常7日以内です |

費用と条件は、2026年12月23日に公式ページで確かめました。変わることがあるので、登録の前に公式ページを見てください。Google Play の新しい個人アカウントなら、12人目が参加した日から、少なくとも3週間ほど見ておくと安全です（上の日数を足した目安で、約束ではありません）。

### 手順2. アプリと申告を確かめる

ターミナルは要りません。最初の2つが、よくあるリジェクトの原因です。

1. **審査の担当者が、アプリを最後まで使えますか。** ログインが要るアプリなら、審査用のアカウントを審査メモに書き、今日そのアカウントで入れることを確かめます。審査のあいだ、サーバーを止めないでください。
2. **プライバシーの申告が、実際の動きと合っていますか。** App Store の「アプリのプライバシー」と Google Play の「データ セーフティ」に、組み込んだ他社の部品（SDK）が集めるデータも含めて書きます。
3. プライバシーポリシーを公開し、アプリの中から開けるようにします。
4. アカウントを作れるアプリなら、アプリの中でアカウントを削除できるようにします。
5. 仮の文章や画像、開けないリンクを残さないようにします。
6. カメラや位置情報などの許可を求めるときは、何の機能に使うかを具体的に書きます。

全部の項目は[提出前チェックリスト（英語）](PRE-SUBMISSION-CHECKLIST.md)にあります。約100項目あるので、1日で終わらせず、分けて進めて構いません。

スマホしかない方は、ここまで進められます。次の点検にはパソコンが要ります。

### 手順3. ソースを点検する

git・bash・Python 3 を使います。`git --version`、`bash --version`、`python3 --version` で、それぞれ版が表示されれば準備ができています。Windows の方は、先に [Git for Windows](https://gitforwindows.org/) を入れて、一緒に入る Git Bash で実行してください（[Windows の手順（英語）](FIRST-STEPS.md#on-windows)）。

`/path/to/your/app` を、アプリのフォルダに置き換えます。

```bash
git clone https://github.com/TaigaShinohara/LaunchTower ~/repositories/LaunchTower
bash ~/repositories/LaunchTower/agent-os/hooks/launchtower-guard.sh "/path/to/your/app"
```

`command not found` や `No such file or directory` と出たら、点検はまだ始まっていません。アプリの問題ではないので、[始まらないときの表（英語）](FIRST-STEPS.md#if-the-first-command-does-not-start)で直し方を確かめてください。途中に警告が並ぶのは正常です。[実行例（英語）](FIRST-STEPS.md#what-a-normal-run-looks-like)もあります。

最後の行の読み方です。

| 表示 | 意味 | 次にすること |
|---|---|---|
| `BLOCKED.` | 重大な指摘がある | `[CRITICAL]` の行を直して、もう一度実行する |
| `REVIEW.` | 重大な指摘はないが、高い指摘が残っている。まだ提出しない | `[HIGH]` の行を直すか、自分のアプリに当てはまらないことを確かめる |
| `CLEAR.` | ソースの点検で、重大な指摘も高い指摘も見つからなかった（critical も high もない）。審査に通るという意味ではない | チェックリストで、アカウントと掲載情報を確かめる |
| `NOT CHECKED.` | 必要な点検を終えられなかった | 表示された理由を読み、アプリのフォルダを指定し直す |

### 手順4. 残りを進める

チェックリストの残りを進めます。提出してよいかの基準は [Go/No-Go（英語）](GO-NO-GO.md)にあります。

配信の準備を記録しながら進めたいときは、Mac か Linux で、`LaunchTower` のフォルダから `python3 delivery/launchtower.py start` を実行します（使わなくても構いません）。途中でやめても、同じコマンドで続きから始まります。登録が済んだアプリは、`python3 delivery/launchtower.py resume` で、今の状態と残りの作業が出ます。

### ChatGPT などのチャットだけを使っている方

入れるものはありません。README の [One time check](https://github.com/TaigaShinohara/LaunchTower#one-time-check-no-install) の文を貼り付けてください。チャットが見られるのは、渡したファイルだけです。パスワードや鍵は渡さないでください。

## リジェクトされた直後の方

急いで同じものを出し直さないでください。1回で必要なことをまとめて返すほうが、早く進みます。

1. **届いた通知を読み、番号か規則の名前を書き写します。** App Store は「Guideline 2.1」のような番号、Google Play はポリシーの名前が書かれています。
2. **どちらに当たるかを分けます。**
   - 本当に問題があった: 直して、どこをどう変えたかを書きます。
   - 誤解されている: アプリの動きを、画面の写真か録画と、審査用アカウントでの操作の順番で示します。
3. **指摘された規則にだけ答えます。** 規則そのものへの不満は書きません。
4. **返す場所を確かめます。**
   - App Store: App Store Connect の審査のメッセージ（Resolution Center）で返信します。規則の当てはめが誤っていると考え、証拠もあるときは、App Review Board へ申し立てられます。
   - Google Play: 届いたメールにある、申し立ての案内から進みます。データ セーフティ、権限、SDK が理由なら、反論より先に申告かアプリを直します。同じビルドを並行して出し直さないでください。
5. アカウントの停止など、アプリ単位でない処分のときは、申し立てが唯一の窓口になることがあります。事実をそろえてから、一度で出してください。

番号や名前から原因を探すとき（英語）: [App Store の一覧](APPLE.md)、[Google Play の一覧](GOOGLE-PLAY.md)、[申し立ての手順](MISTAKE-PATTERNS.md#the-appeal-playbook)

## Macアプリ（Launch Tower Desktop）

準備の状況を日本語の画面で進めるMacアプリがありますが、ダウンロードできる配布物はまだありません。公開した後の手順は[入れ方](https://github.com/TaigaShinohara/LaunchTower/blob/main/desktop/INSTALL.md)に、画面の言葉は[用語集](GLOSSARY.md)にあります。

## 困ったとき

[Issue](https://github.com/TaigaShinohara/LaunchTower/issues) に日本語で書いて構いません。公開の場なので、パスワードや審査用アカウント、個人の連絡先は書かないでください。
