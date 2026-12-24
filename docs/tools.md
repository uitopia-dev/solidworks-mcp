# Tool reference

[English](../README.md) · [日本語](../README.ja.md) · [Add-in development](addins.md)

The examples below show MCP tool arguments and structured results. All default tools accept `{}`. Only the two marked `limit` accept a parameter. They default to 100 and accept integers from 1 through 500.

| Tool | Requires | Result fields |
| --- | --- | --- |
| `sw_get_status` | Running application | `revision`, `pid`, `license_type` (raw enum), `managed_addins` (configured DLL stems) |
| `sw_list_documents` | Running application | `documents` array, empty if no documents are open |
| `sw_active_document` | Active document | `title`, `path`, `type`, `modified` |
| `sw_get_feature_tree` | Active document | `features` array of `name` and `type`, `truncated`. Accepts `limit` |
| `sw_get_selection` | Active document | Total `count` and `items` with one-based `index` and numeric `type`. Accepts `limit` |
| `sw_get_configurations` | Part or assembly | `names` array |
| `sw_get_part_bounds` | Part with bounds | `min_mm` and `max_mm` in X, Y, Z order |
| `sw_list_addins` | Running application and registry | `registered` array of `id` and `name` |

## Inspect a feature list

Ask the client to call `sw_get_feature_tree` with:

```json
{"limit": 2}
```

Illustrative result, with names that vary by document and language:

```json
{
  "features": [
    {"name": "Front Plane", "type": "RefPlane"},
    {"name": "Top Plane", "type": "RefPlane"}
  ],
  "truncated": true
}
```

The traversal follows `FirstFeature` and `GetNextFeature`. It skips nested subfeatures. If truncated, increasing the limit rereads the list from the beginning. Selection results use `count > items.length` to indicate omitted entries.

## Read a document safely

`sw_list_documents` uses the same fields as `sw_active_document`. A new unsaved document may have an empty path. Types are `part`, `assembly`, `drawing` or `unknown`. The modified flag comes from `GetSaveFlag`.

Each call resolves the active application again. If someone switches documents during a multi-step inspection, check the document identity again before combining results.

## Interpret add-in results

A registered add-in may be unloaded. Registration alone does not establish license coverage.

See [diagnostics](troubleshooting.md) for missing documents and COM errors.

For editing and file generation, see the [workspace tool guide](workflows.md).
