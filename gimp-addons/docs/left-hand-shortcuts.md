# GIMP 3.2.8 / PhotoGIMP 左手ショートカット変更

作業日: 2026-12-05（日本時間）

## 実機で確認した対象

GIMPのウェルカム画面でバージョン3.2.8を確認した。実メニューは「ツール → 選択ツール → 色域の選択(B)」（Shift+O）と「自由選択(F)」（L）。依頼にある「色彩 → 色1の選択」という名称ではなく、Shift+Oと一致する実項目を対象とする。5色スロットの色1ボタンやスポイトではない。

| 操作 | GIMP action ID | 変更前 | 変更後 |
|---|---|---|---|
| 色域の選択 | tools-by-color-select | Shift+O | Shift+A |
| 自由選択 | tools-free-select | L | Shift+Z |

## 候補・重複確認

- 左手のShiftとA/Zで届く組み合わせを選ぶ。単独キーの既存操作は保全する。
- shortcutsrcの有効行だけでなく、コメント行に書かれたGIMP 3.2.8既定値も確認し、Shift+AとShift+Zの割り当てがないことを確認。
- Qは既定の整列、Gはグラデーション、WはPhotoGIMPのファジー選択、Aは既存のパス選択追加、Zはズーム。これらの単独キーは変更しない。
- Shift+Qはクイックマスク、Shift+Wは既定の3D変形、Shift+Xは既定のtools-swap、Shift+Fは反転に使われるため採用しない。
- Ctrl+Aの全選択、Ctrl+Zの元に戻す、Ctrl+Shift+Z、Ctrl+D、保存・書き出し・ズーム・PhotoGIMPの塗りつぶしなども変更しない。
- 個人の使用頻度を推測して既存割り当てを奪うことはせず、未使用候補を優先した。

## 設定方法・保存先

- 実機の「編集 → キーボードショートカット」で編集できることを確認。
- 同ダイアログで「終了時にキーボードショートカットを保存する」がオンであることを確認。
- 使用中のユーザー設定: `${USERPROFILE}\AppData\Roaming\GIMP\3.2\shortcutsrc`
- インストール先の配布設定やPhotoGIMP本体は変更しない。
- 初回バックアップ: `../photogimp/backups/shortcutsrc.before-left-hand-20261205`
- 初回バックアップSHA-256: `DA3E19BC3BA8F8AAD76F46CEA6EABF5DF1A8E25A21110D2D4C0E7741ABBF8E84`
- 再適用用の `../photogimp/apply-left-hand-shortcuts.ps1` は、GIMP終了後に対象2アクションだけを書き換える。書き換え直前のファイルを日時付きで隣にバックアップし、候補キーが別アクションへ割り当てられていたら停止する。
- 通常更新から分離するためユーザープロファイルへ保存する。ただしPhotoGIMPを同じ設定フォルダーへ再コピーすると上書きされ得る。再導入後は他の設定を含むスナップショット全体を戻さず、このスクリプトで2項目だけ再適用する。将来バージョンではaction IDと重複を再確認する。

## 動作確認

完了。UIツールが保存ダイアログ入力時に本体へフォーカスを戻す問題があったため、ユーザーが作品を保存・終了した後に適用した。

1. GIMP終了中に2項目だけ変更し、変更前後の差分が2行だけであることを確認。
2. GIMP 3.2.8を起動し、テスト画像 `slots-color-test.ppm`（600×400、赤・緑・青の3領域）を開いた。
3. Shift+Aを押し、赤い部分のクリックで赤領域だけが選択されることを確認。
4. Shift+Zを押し、自由選択で三角形の輪郭を入力し、Enterで選択範囲を確定できることを確認。
5. Ctrl+Zで2回戻してテスト画像を変更前に戻し、Ctrl+QでGIMPを通常終了。テスト画像は保存・上書きしていない。
6. 通常終了後のshortcutsrcが適用直後とバイト単位で一致することを確認。
7. 再起動後の「ツール → 選択ツール」で「自由選択 Shift+Z」「色域の選択 Shift+A」の表示を確認。矩形選択M、楕円選択Shift+M、ファジー選択Wなどは保持。

変更後shortcutsrcのSHA-256: `9F39E9A6C75F7C1342272D4F0B7404F8A801BFD4058461443021FC3173E9B45E`

適用直前の日時付きバックアップ: `${USERPROFILE}\AppData\Roaming\GIMP\3.2\shortcutsrc.backup-left-hand-20261205-102220219`

変更したファイルはユーザー設定のshortcutsrcのみ。テスト中にGIMP自身が通常保存するウィンドウ状態・使用履歴等は別途変更を指示していない。PhotoGIMP配布物・プラグイン・他のショートカットは変更していない。

## GitHub保存

既存資料 `GITHUB-SAVE.md` とGitHub APIの両方で保存先を確認:

- リポジトリ: https://github.com/killerwhale61con-lgtm/cmyk-screen-separator
- ブランチ: `main`
- 保存開始時の最新先頭: `639717197cb0dcfdda7c80bb00787482765ddbda`（別作業の5色パネル更新を保持）
- 既存ツリーを基礎とし、今回の保存ファイルだけを追加・更新する。更新時は先頭SHAを再確認する。
- 保存対象: 変更後shortcutsrc、変更前バックアップ、2項目だけ再適用するスクリプト、この作業記録、検証結果JSON。作品画像や最近使用したファイルの履歴はアップロードしない。

## 参照

- GIMP 3.2公式: https://docs.gimp.org/3.2/en/gimp-prefs-interface.html
- GIMP man page（3.2ユーザー設定のshortcutsrc）: https://www.gimp.org/man/gimp.html
- PhotoGIMP公式（ショートカット変更方法と配布設定）: https://github.com/Diolinux/PhotoGIMP


GitHub保存時の既存shortcutsrcとの差分は対象2行と、実機で生成された未割り当てのコメント行 `# (action "windows-display-0001")` だけ。既存の有効な他の割り当ては一致する。

## 保存結果

設定・バックアップ・再適用スクリプト・本記録・検証JSONの5ファイルをmainへ保存し、GitHubから読み戻して内容一致を確認した。設定を保存したコミット: https://github.com/killerwhale61con-lgtm/cmyk-screen-separator/commit/7fca364effa4bea34f640742e4a9ccee7f6c3ed3 。既存先頭SHAの一致を条件に、強制更新なしで保存した。
