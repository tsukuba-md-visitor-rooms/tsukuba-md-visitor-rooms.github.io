# tsukuba-md-visitor-rooms.github.io

筑波大学 医学医療系の来訪研究者室（742室・331室）の案内ページ。GitHub Pages で `docs/` を公開している。

| パス | 公開される URL |
|---|---|
| `docs/742/index.html` | https://tsukuba-md-visitor-rooms.github.io/742/ |
| `docs/331/index.html` | https://tsukuba-md-visitor-rooms.github.io/331/ |
| `docs/index.html` | https://tsukuba-md-visitor-rooms.github.io/ （部屋へのリンクは置かない） |

- 検索エンジンには載せない（各ページの `noindex` と `docs/robots.txt`）
- 来訪者の名前・連絡先・鍵の記録はこのリポジトリに入れない（公開リポジトリのため）
- 各ページはひな形から作って、ここへ写している。ここで直接書き換えない

## 予約表の読み込み

- `.github/workflows/pages.yml` が30分ごとに動き、`scripts/ics2json.py` で部屋の予定表から `docs/742/bookings.json` と `docs/331/bookings.json` を作って、`docs/` と一緒に公開する
  - 部屋の予定表は、Outlook で「タイトルと場所」だけを Web に公開したもの。その ICS の URL を、このリポジトリの Secrets `ICS_742`・`ICS_331` に入れる（URL はコミットしない・人に見せない）
  - Secrets がない部屋は、ページに「予約表はまだ準備中です」と出る
  - `bookings.json` はコミットしない。予約が公開される履歴に残らないようにするため
  - 読み込みに失敗した回は公開しない。ページは前の版のまま残る
  - 公開リポジトリの定期実行は、60日コミットがないと GitHub が止める。毎月1日に同じワークフローがつけ直す
- ページの設定は「Pages の公開元：GitHub Actions」

### 予定のタイトルの書き方

Power Automate が承認の流れで付ける。手で予定を足すときも同じ形にする。

```
[仮] A | LOTUS | 三嶋 / Mishima
```

- 先頭の `[仮]` は確認待ち（予約表で「仮押さえ」）。なければ確定
- 「|」で区切り、席・区分・受入れ教員の順に書く。席は省いてよい（`区分 | 受入れ教員`）
  - 742室の席は A・B。331室は席を書いても「来訪者用の机」の段にまとめて出す
- 区分と受入れ教員は `日本語 / English` と書くと、英語の表示で後ろを使う
- **来訪者の名前は書かない。** タイトルは誰でも見られる
- 取り消した予定（キャンセル）は出さない。繰り返しの予定は最初の回だけ出す
