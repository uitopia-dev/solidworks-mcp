# CAD and drawings / モデル・図面

[English](../README.md) · [日本語](../README.ja.md) · [Read-only tools](tools.md) · [Add-ins](addins.md)

## Enable workspace mode / 編集モード

Use a dedicated existing directory for disposable parts. Start with a single SOLIDWORKS instance and save unrelated work. The server reads its environment at startup. For Codex, choose this registration instead of the read-only command.

```powershell
New-Item -ItemType Directory -Force C:\CAD\MCP-Test
.\setup.ps1 -RegisterCodex -Workspace C:\CAD\MCP-Test
```

For other clients, add this field to the server entry, adjusting paths to your installation.

```json
{
  "env": {
    "SW_MCP_WORKSPACE": "C:/CAD/MCP-Test"
  }
}
```

編集モードでは標準の15件を含む61件が使えます。検証はSOLIDWORKS 2026 SP2.1のみです。既存の設計を保護するため、作業用のコピーを使い、各操作の前にアクティブ文書を確認してください。ファイル操作は作業フォルダーに制限しますが、未保存の文書はこのサーバーが作成したものだけを対象とします。参照部品やテンプレートをSOLIDWORKSが別の場所から読み込むことがあります。操作失敗時の自動ロールバックはありません。

## Reproduce the plate / 穴付きプレートの作成例

Run each row in order. Use new filenames for each run. Distances default to mm. Each input coordinate and size is limited to 10 m in magnitude. Lines and rectangles must have nonzero length and area respectively. Arc angles must differ modulo 360°. In-place saves replace the single adjacent `.bak` file and return its path. Choose a point inside one planar face of a visible solid. Face selection uses model coordinates, sketch drawing uses local coordinates.

| Tool | Arguments |
| --- | --- |
| `create_new_part` | `{}` |
| `create_sketch` | `{"plane":"Front"}` |
| `draw_rectangle` | `{"x1":0,"y1":0,"x2":60,"y2":40}` |
| `extrude_sketch` | `{"depth":8}` |
| `create_sketch_on_face` | `{"x":20,"y":20,"z":8}` |
| `draw_circle` | `{"x":20,"y":20,"radius":5}` |
| `cut_extrude` | `{"through_all":true}` |
| `save_document` | `{"filepath":"plate.sldprt"}` |
| `drawing_generate` | `{"filepath":"plate.slddrw","pdf":true}` |
| `close_document` | `{"save":true}` |
| `open_document` | `{"filepath":"plate.sldprt"}` |

**Drawing** — Uses the configured SOLIDWORKS drawing template or a workspace `template` ending in .drwdot. Generates three third-angle views, without dimensions by default. See [drawing automation](tools.md#drawing-automation) for optional annotations. Review sheet scale, orientation and overlapping views. A failed PDF export can leave a valid SLDDRW. Check the active drawing before closing. PDF export may mark it modified.

See [part tools](tools.md#part-tools) for dimension and material changes, mass properties, Hole Wizard and STEP/STL export.

## Other commands

| Tools | Behavior |
| --- | --- |
| `connect_solidworks`, `get_solidworks_info` | Attach to a running instance, inspect revision and install location |
| `get_document_info`, `list_open_documents`, `list_features` | Compatibility names for inspection. Feature list supports `limit` |
| `create_new_assembly`, `create_new_part` | Use the default template or pass a workspace `template` |
| `save_document`, `close_document` | Omitting filepath saves in place. Closing requires a saved document and refuses unsaved changes unless `save=true` succeeds |
| `get_sketch_status`, `close_sketch` | Check or end sketch editing. Extrusion can also close an active sketch |
| `draw_line` | x1, y1, x2, y2 |
| `draw_arc` | cx, cy, radius, start_angle, end_angle (degrees counterclockwise) |
| `draw_polygon` | cx, cy, radius, sides (3–100) |
| `set_units` | Sets this server's default input unit. Choose mm, cm, m, inch or foot. Override per call with `unit` |
| `extrude_sketch`, `cut_extrude` | Optional `reverse` and `both_directions`. Depth is per direction |
| `fillet_edges`, `chamfer_edges` | Preselect edges in SOLIDWORKS. Tangent propagation is disabled. Supply radius or distance and angle in degrees |

Tool names use familiar CAD and MCP naming conventions. Results are structured objects. Error handling, defaults and optional permissions are specific to this project.

## Unrestricted Python / 任意コード実行

`execute_python` is absent unless both workspace mode and `SW_MCP_UNRESTRICTED_PYTHON=1` are explicitly configured. It executes `code` in a separate local Python process with `swApp`, `sw` and `model`. The 60-second timeout and output truncation do not sandbox the process. It can read or change files beyond the workspace. Disable it for normal use.

任意のPythonコードはユーザー権限で実行され、作業フォルダーの制限を受けません。通常の編集や図面生成には不要です。信頼できない入力を扱う環境では有効にしないでください。
