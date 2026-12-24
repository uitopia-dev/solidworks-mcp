# Troubleshooting / トラブルシューティング

[Home](../README.md) · [日本語](../README.ja.md)

First, isolate the failing layer. Run these commands from the checkout in PowerShell.

| Check | What it proves |
| --- | --- |
| `python --version` | The interpreter on PATH matches the intended version |
| `.\.venv\Scripts\python.exe smoke.py` | The server starts, advertises eleven tools and rejects an invalid limit |
| `.\.venv\Scripts\python.exe smoke.py --live` | The default tools can query a running session with a solid part open |

### Client cannot find the tools / ツールが表示されない

Check both absolute paths in the client configuration, especially after moving the checkout. Restart the client session. For Codex, inspect `codex mcp list`. Running the server by hand may look idle because it waits for MCP messages on stdin.

### Cannot connect / SOLIDWORKS に接続できない

Start desktop SOLIDWORKS first. Use the same interactive account and privilege level as the MCP client. Close modal dialogs and retry after the application becomes idle. If multiple releases are running, save work and leave only the intended instance open.

### No active document / アクティブ文書がない

Activate a part window and retry `sw_active_document`. Assemblies and drawings do not support `sw_get_part_bounds`. Empty parts may have no bounds.

### After an upgrade / 更新後の確認

旧版と新版を別々に起動し、同じテスト部品のコピーを開いて `smoke.py --live` を実行します。リビジョン、構成名、外接箱を比較してください。

For a reproducible failure, use the issue template and remove identifying details from logs.
