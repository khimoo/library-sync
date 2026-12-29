# library-sync

Linux の 2 台の PC で、指定フォルダの通常ファイルを相対パスごとに共有します。PDF や訳文を直接置けます。資料ごとのフォルダや管理ファイルは作りません。空フォルダ、隠しファイル、隠しフォルダ、シンボリックリンクは PC 間同期の対象外です。

## 初回の設定

両 PC で同じ専用 restic リポジトリと同じパスワードを使い、PC ごとに異なる固定名を付けます。旧 Reading の同期記録は引き継ぎません。稼働中の Reading と同じ資料フォルダで同時に動かさないでください。

```sh
export LIBRARY_ROOT="$HOME/Library"
export LIBRARY_NODE=desktop
export LIBRARY_REPOSITORY=rclone:drive:Library
export LIBRARY_PASSWORD_FILE="$HOME/.config/library-sync/password"
mkdir -p "$LIBRARY_ROOT"
library-sync backup-init
library-sync sync
```

新規の保存先でだけ `backup-init` を 1 回実行します。パスワードファイルがなければ生成されます。別の安全な場所にも保管してください。2 台目は空の資料フォルダから `sync` を実行します。同期記録の `.Library-sync/` は資料フォルダの隣に置かれます。PC 間でコピーしないでください。

## 日常の操作

- `library-sync sync` で送受信します。`library-sync status` で最終確認時刻と保留件数を表示します。
- 削除は相手の PC に自動適用しません。改名は新しいパスの追加と古いパスの削除として扱います。保留されたパスは両方の内容を確認し、残す版に揃えて再同期してください。
- 同時編集した PDF は、任意の `LIBRARY_INK_MERGER` に quaderno-sync の `merge-ink` 実行ファイルの絶対パスを設定すると、共通の同期情報がある手書きを統合できます。PC 名の辞書順で先の PC が統合します。統合できない変更は保留します。
- `library-sync backup` は隠しファイルを含む資料フォルダ全体を別のタグで保存します。`backup-check` で検査し、`snapshots` で世代を表示します。
- `library-sync restore --target /未使用の復元先` は最新のバックアップを復元します。世代は `--snapshot ID` で選べます。`recover --target /未使用の復元先` はこの PC が最後に送信した同期用の世代から資料と同期記録を復元します。

Home Manager では `homeModules.default` を読み込み、`services.library-sync` に `enable`、`directory`、`node`、`repository`、`passwordFile` を指定します。任意で `inkMerger`、5 分間隔の `autoSync`、毎日の `dailyBackup` を設定できます。

## 添付ファイルも同期する

`services.library-sync.collections.assets` に `directory` と `repository` を指定すると、`assets-sync sync`、`assets-sync status`、`assets-sync restore` などを使えます。PC 名・復旧鍵・タイマーの設定は共通です。各フォルダは互いの外に置き、restic の保存先も分けてください。同期記録はそれぞれのフォルダの隣に作られます。

## Git と同じ作業フォルダで使う

既存の Git リポジトリ内の専用フォルダを指定し、別の保存先を用意します。
Home Manager のコレクションで `gitExtensions = [ ".png" ".pdf" ".csv" ];` を指定します。
CLI では `LIBRARY_GIT_EXTENSIONS=".png .pdf .csv"` です。空なら従来どおりフォルダ全体を扱います。

対象フォルダ直下の `.gitignore` に次のように書きます。

```gitignore
*
!*/
!.gitignore
!.bookmap.json
!*.md
!*.py
private.csv
```

このファイルの `*` で無視された未追跡ファイルのうち、指定拡張子だけを送受信・バックアップします。
上の例では Markdown と Python は Git 用、画像や PDF は同期用、`private.csv` はローカル専用です。
隠しファイル、リンク、入れ子の Git リポジトリ、target・node_modules・build・dist などは除外します。
機密ファイルは対象外の場所に置いてください。

### 管理方法を変える

`git add -f`、`git rm --cached`、`.gitignore` の編集で管理方法を変えるときは、次の順に行います。

1. 両 PC で同期して内容を揃え、定期同期を止めます。`git pull` は、無視されたファイルを新しく追跡されたファイルで警告なく上書きします。
2. 片方の PC で変更して push し、もう片方で pull します。
3. 両 PC で同期してから、定期同期を再開します。次に管理方法を変えるのは、この同期の後にします。

- 対象から外れたファイルは同期しません。相手での削除ともみなしません。
- 対象に戻したファイルは、外れる前の版より新しい版として送ります。その間に相手でも変わっていれば、両方を残して保留します。
- 外れている間にこの PC から消えたファイルは、相手が古い版を共有していても復元せず、保留します。残すなら相手と同じ内容のファイルを置き、不要なら相手でも削除して、両 PC で再同期します。

復元と recover は空の別フォルダに行い、Git の履歴は別途取得します。
