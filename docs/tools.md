# Tool reference

[English](../README.md) · [日本語](../README.ja.md) · [Add-in development](addins.md)

The examples below show MCP tool arguments and structured results. All default tools accept `{}`. Where supported, `limit` defaults to 100 and accepts integers from 1 through 500.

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

## Part tools

These tools operate on the active part. The first three are available in read-only mode. For the rest, use a [workspace copy](workflows.md), exit any sketch and confirm the active document. Edits remain in memory until saved. Inspect the model after errors, especially if a Through All conversion leaves a blind hole.

| Tool | Example arguments | Behavior |
| --- | --- | --- |
| `sw_get_dimensions` | `{"limit":50}` | Lists display dimensions on top-level features. For a specific dimension use `{"name":"D1@Boss-Extrude1"}`. Check `truncated` and use exact local names. |
| `sw_get_material` | `{}` | Active configuration, part material and database. An empty name means no part-level assignment. |
| `sw_get_mass_properties` | `{}` | Whole part, ignoring selection. Returns `mass_kg`, `center_mm` (model XYZ), `volume_mm3` and `part_material`. Verify density, body overrides and rebuild state before relying on mass. |
| `set_dimension` | `{"name":"D1@Boss-Extrude1","value":9,"unit":"mm"}` | Positive driving dimensions only, up to 10000 mm or 360 deg. Rebuilds and checks the active configuration. |
| `set_material` | `{"database":"solidworks materials","name":"Plain Carbon Steel"}` | Use an exact localized material name and a unique registered local database stem. Assigns at part level in the active configuration. |
| `hole_wizard` | `{"x_mm":15,"y_mm":20,"z_mm":9,"diameter_mm":5}` | Through All by default. Add `"depth_mm":3` for a blind hole. Use a point inside a planar face of a single solid body. Requires ISO Toolbox drill sizes in 0.1 mm increments. No threads or countersinks. |
| `export_part` | `{"filepath":"plate.step"}` | Clears selection and exports a new .step, .stp or .stl file using local export settings. Check STL units and mesh quality in the receiving application. |

Explicit mm and deg inputs are independent of `set_units`. The example hole assumes a plate with a top face at Z = 9 mm. The returned `requested_center_mm` records the input point. Check the finished geometry and fully constrain positions where needed.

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

## Assembly analysis

Use a fully resolved assembly in its active configuration. Run `python smoke.py --live-assembly` to exercise the four read-only reports. The tests used a nested assembly with three block instances.

| Tool | Result |
| --- | --- |
| `sw_get_assembly_tree` | Occurrences with parent names, paths, referenced configurations, suppression codes and fixed state. Check missing, unresolved and unloaded lists. Network and virtual paths may have unknown status. Limit 10,000 occurrences. |
| `sw_get_assembly_bom` | Parts-only rollup by path and configuration excluding suppressed or BOM-excluded branches. Inspect `incomplete` before use. Missing and mismatched entries are omitted. Mass is nominal part mass when the loaded configuration matches. Null means unknown. |
| `sw_get_assembly_mass` | SOLIDWORKS mass in kg, center in model mm and volume in mm³. Check materials and overrides. |
| `sw_get_assembly_mates` | Top-level mate feature type, name, suppression and rebuild codes. |
| `export_bom` | Workspace only. Pass `{"filepath":"parts.csv"}` for a new UTF-8 CSV. Check the returned incomplete list separately. |
| `check_interferences` | Workspace only. Returns occurrence names, volume in mm³, ignored and possible flags. Uses current detection options. May change the display or mark the document modified. |

A parts-only report does not reproduce custom drawing BOM rules. Empty interference results depend on the loaded components and current settings.

## Assembly edits

Use a saved, writable workspace assembly outside sketch or in-context edit mode. Confirm the active document and exact top-level names with `sw_get_assembly_tree`. Work on copies. These commands change the model in memory and can clear selections. Inspect results before saving. There is no automatic rollback.

| Tool | Example or requirement |
| --- | --- |
| `insert_component` | Open the workspace part or assembly first and reactivate the parent. Pass `{"filepath":"plate.sldprt","x_mm":40}`. Placement approximates the component center. |
| `replace_component` | `{"component":"plate-1","filepath":"new.sldprt"}`. Save all documents first. SOLIDWORKS can close component windows. Check reattached mates. |
| `position_component` | `{"component":"plate-1","origin_mm":[40,0,0],"axis":"z","angle_deg":30}`. Absolute origin, incremental rotation about that origin. Only resolved, floating, unmated components. |
| `set_component_state` | Supply component and action (fix, float, suppress, resolve). |
| `set_assembly_configuration` | Pass an existing assembly configuration name as `name`. |
| `add_plane_mate` | `{"first":"plate-1","second":"plate-2","plane_a":"Front","plane_b":"Top","kind":"distance","distance_mm":5}`. Front/Top/Right identify the first three reference planes. Also supports coincident and parallel without distance. |
| `delete_mate` | Pass the exact mate name from the report. Deletes the feature across configurations. Use only for coincident, parallel or distance mates. |
| `rebuild_assembly` | Force a top-level rebuild and inspect mate codes. |

## Drawing automation

Use `drawing_generate` on a saved workspace part or assembly, then call `drawing_views` on the saved drawing. Use exact localized names from its results. Sheet coordinates in mm start at the lower left. Section and detail geometry uses the parent view sketch coordinates in mm. Examples assume a 297 × 210 mm sheet. Adapt them to your geometry and view scale.

| Tool | Example |
| --- | --- |
| `drawing_views` | `{}` returns sheet size, names, scale, outline, model paths and dimension counts. |
| `drawing_bom` | `{"view":"Drawing View1","x_mm":175,"y_mm":190}` places the top left corner of a parts-only assembly BOM. Check `fits_sheet`. |
| `drawing_balloons` | `{"view":"Drawing View2"}` uses SOLIDWORKS defaults. Check item numbers against the table. |
| `drawing_auto_dimension` | `{"view":"Drawing View3"}` adds baseline dimensions to an undimensioned view. Experimental. Requires `SW_MCP_EXPERIMENTAL_DIMENSIONS=1` in workspace mode. A nonzero API status sets `success=false` even if dimensions appear. Do not retry blindly. |
| `drawing_section` | `{"view":"Drawing View1","label":"A","start_mm":[0,-30],"end_mm":[0,30],"sheet_mm":[120,84]}` |
| `drawing_detail` | `{"view":"Drawing View1","label":"B","center_mm":[-35,8],"radius_mm":9,"scale":2,"sheet_mm":[135,150]}` |
| `drawing_batch_pdf` | `{"files":["plate.slddrw","frame.slddrw"]}` creates adjacent PDFs for 1–30 saved drawings. Existing PDFs are refused. |

Exit block and sheet-format editing before use. Check for empty views, clipping, overlapping annotations, correct scale and dimensions. Errors may leave unsaved geometry. Batch export keeps opened drawings open, reports load warnings and attempts to restore the original active drawing. Previously exported PDFs remain if an error occurs. Warning 128 means already open in the tested version.

## Part modeling

Select entities in SOLIDWORKS in the order shown, then call the tool. Use workspace copies. Selection marks may remain after a failure. Clear and remake selections before retrying. Inputs here use mm and degrees regardless of session units.

| Tool | Required selection and arguments |
| --- | --- |
| `constrain_sketch` | In an active part sketch, select one line for horizontal or vertical, two compatible segments for parallel, perpendicular, tangent or concentric. Pass `relation`. |
| `dimension_sketch` | Select one sketch segment. Pass `position_mm` as label XYZ. Uses the current value and temporarily disables the SOLIDWORKS dimension dialog, restoring it on exit. |
| `revolve_sketch` | Closed profile then reference axis. Pass `angle_deg` up to 360 and `cut` for a cut. |
| `blend_sketches` | Select two closed profiles for loft, or profile then path for sweep. Pass `kind`. |
| `pattern_feature` | Reference axis then feature for linear or circular. Pass `kind`, `count` including seed (2–100) and for linear also `pitch_mm`. For mirror select plane then feature, pass only `kind`. |
| `shell_part` | `{"opening_mm":[10,20,20],"thickness_mm":2}` removes one planar face. |
| `suppress_feature` | Pass the exact feature name and a boolean `suppressed`. Check dependent features after rebuilding. |
| `fastener_hole` | `{"point_mm":[20,15,20],"style":"tap","size":"M5","drill_depth_mm":15}`. Blind ISO tap, counterbore or countersink. Uses local Hole Wizard data. Check drill and thread depths separately. For taps, specify a drill depth greater than twice the nominal diameter to allow for the default thread depth. This conservative input guard reflects an M5 test on one installation. It is not a machining standard. |

The live test used horizontal constraint, a line dimension, reference-axis revolved boss and cut, sweep, loft, linear and circular patterns, mirror, shell, suppression and M5 holes. Other sizes and combinations require local validation.

## Design data

Workspace mode adds these tools. Inspect the active file and configuration before changes.

| Tool | Usage |
| --- | --- |
| `custom_properties` | Document scope by default. Supply `configuration` to inspect cached values for an existing configuration. Check evaluation status. |
| `set_custom_property` | Supply `name`, `value` and optional configuration. To update unlinked text, also pass the exact raw `previous` text. |
| `model_configuration` | Activate an existing `name`, or set `create` to true to create and activate it. |
| `document_references` | Read stored dependencies recursively without searching for replacements. |
| `design_report` | Inspect top-level feature codes and document metadata. Supply a previous `snapshot` as `baseline` to compare. Includes up to 500 part dimensions. This comparison cannot prove geometric equivalence. |
| `capture_view` | Write the current view to a new workspace BMP using `filepath`. |
| `batch_convert` | Pass `files` and `format` (step, stl or dxf). Select 1–30 saved parts for STEP/STL or single-sheet drawings for DXF. Outputs go beside the sources. Opened documents stay open. Earlier outputs remain on failure. |
| `pack_and_go` | Supply a new ZIP `filepath`. Save all references first. Requires unique native filenames inside the workspace. Includes suppressed and Toolbox references. Excludes extra drawings and simulation results. |

Pack and Go uses Windows PowerShell and the signed SOLIDWORKS interop assembly from the running installation under Program Files. It checks the process, active file and ZIP manifest. Check the archive before sharing. No vendor DLL is distributed.

## Installation and compatibility

Run `./setup.ps1` from the extracted source directory in PowerShell. It creates a local Python 3.13 x64 environment, checks dependencies and tests both tool sets. Copy only the final JSON object into a compatible stdio client's settings, merging existing entries. To generate settings for editing, pass `-Workspace` with an existing local directory. Use `-CheckOnly` to repeat checks without installing or registering anything.

The server uses late binding. Missing COM members report their API name. Registry discovery estimates the release year from the revision and falls back to the general key for unknown revision formats. The native packaging adapter is isolated in sw_pack.py. Results on 2026 SP2.1 do not imply support for another release.

Editing refuses read-only and hard-linked inputs. Saving in place returns the backup path and raw SOLIDWORKS warning code. Treat nonzero warnings as a reason to inspect the result. Use JSON numbers and booleans directly, not strings.
