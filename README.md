# タスク管理

ローカルで動くタスク管理ツール。Python 3.11以上、追加インストール不要。

## 起動

1. start-app.bat をダブルクリックする(サーバーが起動し、ブラウザが開く)
2. 終了は、開いた黒い画面を閉じる

手動の場合は、このフォルダで `python server.py` を実行し、ブラウザで http://127.0.0.1:8765 を開く。終了は Ctrl+C。

## ファイル

- data/tasks.json : データの正本
- data/tasks.json.bak : 直前の保存内容(1世代)
- store.py : データの読み書き
- server.py : Webサーバー
- web/index.html : 画面

## データ形式(AI向け)

tasks.json はUTF-8のJSON配列。1件が1タスク。

- id : 整数。重複させない
- title : タスク名
- due : 期限。YYYY-MM-DD または null
- status : 未着手 / 進行中 / 完了
- memo : メモ。空なら ""
- created : 作成日。YYYY-MM-DD
- completed : 完了日。YYYY-MM-DD または null

例

    {"id": 1, "title": "見積書を送る", "due": "2026-12-25", "status": "未着手",
     "memo": "", "created": "2026-12-23", "completed": null}

## 直接編集するとき

タスク名やメモの修正、削除は画面からできないので、tasks.json を直接編集する。

1. 追加する id は、今ある最大値+1
2. 7項目すべてを書く
3. status を完了にしたら completed に日付を入れ、戻したら null にする
4. 画面の操作と同時に編集しない
5. 編集後は画面を再読み込みする

画面にエラーが出たら、tasks.json を直すか、tasks.json.bak の内容で戻す。
