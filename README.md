# claude-code-version-guard — Claude Code のバージョン番人

**version-guard** は、Claude Code 本体（npm CLI と VS Code 拡張）のバージョンの遅れを
見張る道具です。npm インストールは自動更新が効きにくく、気づいたら数十パッチ遅れていた——
その「気づかない」を、セッション開始時の1行警告で潰します。

Keeps your Claude Code installation honest: one table for installed CLI /
VS Code extension / npm latest / patch lag / latest release notes, plus a
SessionStart hook mode that prints one line only when you are behind
(zero output and zero tokens when current). Standard library only.
The rest of this README is in Japanese.

## しくみ（図解）

![しくみ](docs/しくみ.svg)

## 使い方

```
python version_guard.py            # 表: 使用中CLI・VS Code拡張・npm最新・遅れ・最新版の変更点
python version_guard.py --hook     # SessionStart フック用（遅れているときだけ1行。最新なら無出力）
python version_guard.py --update   # npm で更新し、前後のバージョンを突き合わせて成否を表示
```

## SessionStart フックへの登録（.claude/settings.json）

```json
{ "hooks": { "SessionStart": [ { "hooks": [ {
  "type": "command",
  "command": "python -X utf8 \"<このリポジトリ>/version_guard.py\" --hook",
  "timeout": 30 } ] } ] } }
```

- 最新確認は**キャッシュ（既定6時間）**され、毎回のセッション開始を遅くしません
- 取得失敗・オフラインでは黙って終了します（フェイルオープン。作業を止めない）
- 最新のときは**出力ゼロ＝コンテキスト消費ゼロ**です

## 遅れの数え方

「使用中より新しく、最新以下のバージョンの個数」を npm のバージョン一覧から数えます
（例: 2.1.226 使用中・2.1.251 最新なら、間のリリース数がそのまま遅れパッチ数）。

## eval（機械判定9項目）

```
python eval/test_version_guard.py
```

バージョン比較・遅れの計数・最新/先行版で警告を出さない・警告文の中身・
CHANGELOG節の切り出し・hookの無出力/1行警告・フェイルオープン、を
`VG_FAKE_*` 環境変数の注入で検証します（ネットワーク・実コマンド不使用）。

## 制限

- 遅れの検出は npm レジストリの応答に依存します（応答が無い間は警告も出ません）
- VS Code 拡張の更新は VS Code 側の自動更新に任せます（このツールは表示のみ）

## 関連ツール（Claude Code 運用ファミリー）

同じ思想（機械判定の eval 同梱・フェイルオープン・判断は人間に返す）で作った道具の家族です。

| ツール | 役割 |
|---|---|
| [claude-code-hikitsugi](https://github.com/hatohato-lab/claude-code-hikitsugi) | チャット乗り換え時の引き継ぎ（過去→未来） |
| [claude-code-rules-sync](https://github.com/hatohato-lab/claude-code-rules-sync) | ルール変更の全チャット通知（放送） |
| [claude-code-kokuban](https://github.com/hatohato-lab/claude-code-kokuban) | チャット間の黒板（双方向の連絡） |
| [claude-code-context-meter](https://github.com/hatohato-lab/claude-code-context-meter) | 各チャットの容量の見える化（乗り換えどきの判断材料） |
| **claude-code-version-guard**（本リポジトリ） | Claude Code 本体のバージョンの遅れの見張り |
| [kaizen-map](https://github.com/hatohato-lab/kaizen-map) | システムの地図と改善候補を1枚のHTMLに |

## ライセンス

MIT
