# SOLIDWORKS Local MCP

[English](README.md) · **日本語** · [ツール仕様](docs/tools.md) · [トラブル対応](docs/troubleshooting.md) · [開発参加](CONTRIBUTING.md)

Codex などの MCP クライアントから、起動中の SOLIDWORKS に接続します。開いている部品の大きさを調べたり、穴付きプレートを作成して三面図を PDF に出力したりできます。専用アドインは不要です。

[セットアップ](#セットアップ) · [穴付きプレートの作成例](docs/workflows.md) · [ロードマップ](#ロードマップ)

## 現在の対応状況

**v1.0.0 安定版（標準機能）** Windows x64、Python 3.13、SOLIDWORKS Design Premium for Students 2026 SP2.1（学生版、34.2.1）で動作を確認しました。他の SOLIDWORKS バージョンは未検証です。

| モード | できること | 制限 |
| --- | --- | --- |
| 読み取り専用（既定） | 文書、寸法、材質、質量、重心などを確認 | モデルの編集や保存はできません |
| [編集モード](docs/workflows.md) | 寸法・材質変更、ISO 穴作成、STEP・STL 出力、三面図と PDF の生成 | [自動寸法](docs/tools.md#drawing-automation)は実験段階です。[アセンブリ編集](docs/tools.md#assembly-edits)には作業フォルダーに保存したアセンブリが必要です |

[部品操作の例](docs/tools.md#part-tools) · [リリース一覧](https://github.com/uitopia-dev/solidworks-mcp/releases)

### [アセンブリ解析](docs/tools.md#assembly-analysis)

> サブアセンブリを含めて構成と参照切れを調べ、構成別の部品数と質量を CSV に出力して。作業用コピーで干渉も確認して。

### 図面の自動化

組立図の三面図を生成し、ビュー名の取得、部品表とバルーンの挿入、直線断面図と円形詳細図の作成、保存済み図面の PDF 一括出力ができます。自動寸法は既定で無効です。編集モードで `SW_MCP_EXPERIMENTAL_DIMENSIONS=1` を指定すると使えます。寸法が入っても API が 1 を返す場合があります。自動再実行を避け、保存前に位置と内容を確認してください。

### モデリングとデータ管理

スケッチ拘束・寸法、回転、スイープ、ロフト、パターン、シェル、ISOねじ穴・座ぐり・皿穴に対応しました。 プロパティ・構成・参照の管理、変更比較、画像取得、一括変換、Pack and Goに対応しました。

[実機検証の範囲](docs/validation.md) · 既定は読み取り専用15件。編集モードではこの15件を含む76件が使えます。任意機能3件は安定版の対象外です。

## 使用例

> 今開いている部品の X、Y、Z 方向の外形寸法を、計算に使った座標と一緒に教えて。

SOLIDWORKS 2026 SP2.1 で `sw_get_part_bounds` を実行した結果です。

```json
{
  "min_mm": [-200.0, -120.0, 0.0],
  "max_mm": [200.0, 140.0, 50.0]
}
```

各軸の最大座標から最小座標を引くと、外形の概算は **400 × 260 × 50 mm** です。公差の判定にはモデルの寸法や測定機能を使ってください。

ほかにも「未保存の変更がある文書を一覧にして」「選択中の要素の種類と件数を確認して」と依頼できます。

## セットアップ

セットアップの最後に、実際のパスを使った設定 JSON を表示します。編集用の設定を出すには既存の作業フォルダーを `-Workspace` に指定します。導入済みの環境を確認するだけなら `./setup.ps1 -CheckOnly` を使えます。

リポジトリをクローンするか ZIP を展開し、`setup.ps1` があるフォルダーに移動します。
Windows x64、セットアップには Python 3.13 x64 が必要です。SOLIDWORKS と同じユーザー、同じ権限で実行してください。
このリポジトリのルートで PowerShell を開きます。

```powershell
.\setup.ps1
```

Codex CLI に登録する場合は次を実行し、新しいセッションを開きます。
同名の既存設定がある場合は先に内容を確認してください。

```powershell
.\setup.ps1 -RegisterCodex
codex mcp list
```

登録解除は `codex mcp remove solidworks-local` です。
他の stdio クライアントでは次のパスを実際の配置先に変更します。

```json
{
  "mcpServers": {
    "solidworks-local": {
      "command": "C:/projects/sw-local-mcp/.venv/Scripts/python.exe",
      "args": ["C:/projects/sw-local-mcp/sw_server.py"]
    }
  }
}
```

SOLIDWORKS で部品を開き、「現在の部品の外形寸法とフィーチャーを確認して」と依頼してください。

## 読み取り専用ツール

| 名前 | 結果 |
|---|---|
| sw_get_status | リビジョン、プロセス ID、ライセンス種別の列挙値、管理対象 DLL 名 |
| sw_list_documents | 開いている文書の一覧、パス、変更状態 |
| sw_active_document | アクティブ文書の情報 |
| sw_get_feature_tree | 最上位フィーチャーを走査順に取得。limit は 1～500 |
| sw_get_selection | 選択件数、インデックス、種類の列挙値。limit は 1～500 |
| sw_get_configurations | 部品・アセンブリの構成名 |
| sw_get_part_bounds | 部品の概算外接箱の最小・最大座標（mm）。加工精度の判定には使えません |
| sw_get_dimensions | 部品の寸法名・値・単位・駆動状態 |
| sw_get_material | 現在の構成の部品材質とデータベース名 |
| sw_get_mass_properties | 質量（kg）、重心（mm）、体積（mm³） |
| sw_get_assembly_tree | アセンブリの構成部品ツリー |
| sw_get_assembly_bom | 部品表と数量 |
| sw_get_assembly_mass | アセンブリの質量情報 |
| sw_get_assembly_mates | 合致の一覧 |
| sw_list_addins | PC に登録されたアドイン。読み込み状態は含みません |

## 編集モード

> 作業用コピーの板厚を 9 mm に変更し、質量を確認して plate.step に出力して。元の部品を保存する前に確認して。

`hole_wizard` は単一ソリッドの平面上に作る ISO のストレート穴（貫通・止まり）に対応します。`fastener_hole` は ISO ねじ穴・座ぐり・皿穴に対応します。穴の位置と深さは mm 単位です。材質名はインストール済みのデータベースの表記に合わせ、質量を使う前に密度を確認してください。

編集モードを使う場合は、通常の登録コマンドの代わりに次を実行します。

```powershell
New-Item -ItemType Directory -Force C:\CAD\MCP-Test
.\setup.ps1 -RegisterCodex -Workspace C:\CAD\MCP-Test
```

上書き保存の前に、元のファイルを同じフォルダーの `.bak` にコピーします。

### 設計データの扱い

ツール応答にはローカルパスや設計情報が含まれ、接続先の AI クライアントに渡ります。機密データの取り扱いに注意してください。

## アドイン開発用オプション（実験的）

MCP クライアント側でサーバーの環境変数 `SW_MCP_ADDINS` に信頼するローカル DLL の絶対パスをセミコロン区切りで指定すると
`sw_set_addin` が追加されます。例として `C:\dev\Example.dll` なら name は Example、
action は load または unload、pid は sw_get_status の値を指定します。
返却値 api_result は SOLIDWORKS API の生の戻り値です。DLL の登録やビルドは別途必要です。
DLL は SOLIDWORKS 内でコードを実行します。第三者が変更できる場所を避け、実行前に変更を保存してください。
2026 で純正 Autotrace の読み込み・解除はともに 0 を返しました。解除直後も DLL はメモリに残ったため、再ビルドの際はロックを確認してください。

## 互換性とテスト

sw_com.py に COM 接続とレジストリ参照を分離しています。年式指定のない ProgID と IDispatch を使い、
呼び出しごとに接続し直します。複数の SOLIDWORKS を同時起動すると接続先を指定できません。実行中はアクティブ文書を切り替えず、手動で作成した部品は作業フォルダーに保存してから編集してください。
アドイン列挙ではメジャーリビジョンから年式を推定します。
2026 SP2.1 で確認済み。他バージョンは未検証です。
更新後は部品を開いて以下のライブテストを実行してください。

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe smoke.py
.\.venv\Scripts\python.exe smoke.py --live
```

最初の 2 つは SOLIDWORKS のない Windows でも実行できます。最後のテストは起動中の実環境に接続します。
接続に失敗した場合は起動状態、権限、モーダルダイアログを確認してください。

## ロードマップ

今後は実際の設計で見つかった不具合の修正と互換性の確認を優先します。

- [x] アセンブリへの部品挿入に対応する
- [x] スケッチと立体形状の作成機能を強化する
- [x] 設計データ管理と一括出力を充実させる
- [x] 導入を簡単にし、ファイル保護を強化する
- [x] 全ツールを実機で呼び出し、安定版の対象範囲と制限を記録する

## 対応予定のないこと

- CNC への NC データの直接送信や機械の制御。
- SOLIDWORKS 本体や専用 DLL の再配布、ライセンス認証の回避。

## 関連ドキュメント

- [アドイン開発モードの設定例](docs/addins.md)
- [セキュリティと設計情報の扱い](SECURITY.md)
- [変更履歴](CHANGELOG.md)

## 公開について

本プロジェクトは独立した非公式プロジェクトであり、Dassault Systèmes および Dassault Systèmes SolidWorks Corporation と提携、承認、後援、サポートの関係はありません。SOLIDWORKS は Dassault Systèmes SolidWorks Corporation またはその関連会社の商標または登録商標であり、ここでは互換性の説明のためだけに使用しています。SOLIDWORKS 本体、SDK DLL、CAD データは同梱しません。利用者自身のライセンス済み SOLIDWORKS が必要で、その利用条件に従う必要があります。本プロジェクトのコードには [MIT ライセンス](LICENSE) を適用します。外部パッケージにはそれぞれの利用条件が適用されます。本ソフトウェアは無保証で提供されます。製造に使う前に、CAD モデルと図面を必ず確認してください。
