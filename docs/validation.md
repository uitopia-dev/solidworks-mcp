# v1.0.0 validation

The stable scope is 76 standard workspace tools, including the 15 read-only defaults.
Tests used Windows x64, Python 3.13 and SOLIDWORKS Design Premium for Students 2026 SP2.1 (34.2.1).
Other releases, including 2027, and long-running team use remain unverified.

## How we tested

We called all 79 tools through the MCP server against real SOLIDWORKS during 0.9.0 and 0.9.1 acceptance.
Each standard tool had a successful invocation. We retested fixes and retained the 0.9.1 runtime for 1.0.0.
These checks sample specific inputs. They do not cover every combination of templates, geometry or settings.

| Workflow | Evidence and limits |
| --- | --- |
| Parts | Created features and reopened saved files to check properties. A shallow M5 tapped hole at 9 mm was rejected before changing the tree. A 15 mm depth worked in a 20 mm block. This guard is specific to the tool. |
| Assemblies | Checked component replacement in a separate SOLIDWORKS instance and read back the new reference. Unrelated modified documents can block replacement. |
| Drawings | Created three views and exported PDF. Inspect layout and annotations before use. |
| Files | Checked backups, batch exports and the contents of a four-file Pack and Go archive during 0.8.0 testing. Keep independent backups. |

## Outside the stable core

- `drawing_auto_dimension` inserted two dimensions but returned status 1. Inspect the drawing before retrying to avoid duplicates.
- `sw_set_addin` loaded and unloaded a vendor add-in in an isolated session.
- `execute_python` ran a fixed print statement. This option grants unrestricted code execution.

## Rechecking a local install

Run `./setup.ps1 -CheckOnly`, then use the virtual environment to run `python -m unittest`, `python smoke.py` and `python smoke.py --workspace` with optional flags unset.
These checks cover input contracts and tool discovery. For a live sample, use `python live_workflow.py <existing-test-directory>` in a dedicated session with a disposable folder.
See [tool requirements](tools.md) and [troubleshooting](troubleshooting.md).

## Standard tool inventory

- `add_plane_mate`
- `batch_convert`
- `blend_sketches`
- `capture_view`
- `chamfer_edges`
- `check_interferences`
- `close_document`
- `close_sketch`
- `connect_solidworks`
- `constrain_sketch`
- `create_new_assembly`
- `create_new_part`
- `create_sketch`
- `create_sketch_on_face`
- `custom_properties`
- `cut_extrude`
- `delete_mate`
- `design_report`
- `dimension_sketch`
- `document_references`
- `draw_arc`
- `draw_circle`
- `draw_line`
- `draw_polygon`
- `draw_rectangle`
- `drawing_balloons`
- `drawing_batch_pdf`
- `drawing_bom`
- `drawing_detail`
- `drawing_generate`
- `drawing_section`
- `drawing_views`
- `export_bom`
- `export_part`
- `extrude_sketch`
- `fastener_hole`
- `fillet_edges`
- `get_document_info`
- `get_sketch_status`
- `get_solidworks_info`
- `hole_wizard`
- `insert_component`
- `list_features`
- `list_open_documents`
- `model_configuration`
- `open_document`
- `pack_and_go`
- `pattern_feature`
- `position_component`
- `rebuild_assembly`
- `replace_component`
- `revolve_sketch`
- `save_document`
- `set_assembly_configuration`
- `set_component_state`
- `set_custom_property`
- `set_dimension`
- `set_material`
- `set_units`
- `shell_part`
- `suppress_feature`
- `sw_active_document`
- `sw_get_assembly_bom`
- `sw_get_assembly_mass`
- `sw_get_assembly_mates`
- `sw_get_assembly_tree`
- `sw_get_configurations`
- `sw_get_dimensions`
- `sw_get_feature_tree`
- `sw_get_mass_properties`
- `sw_get_material`
- `sw_get_part_bounds`
- `sw_get_selection`
- `sw_get_status`
- `sw_list_addins`
- `sw_list_documents`
