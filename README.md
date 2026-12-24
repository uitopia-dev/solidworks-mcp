# SOLIDWORKS Local MCP

**English** · [日本語](README.ja.md) · [Tool reference](docs/tools.md) · [Troubleshooting](docs/troubleshooting.md) · [Contributing](CONTRIBUTING.md)

Connect Codex or another local stdio MCP client to a running SOLIDWORKS session. Inspect an open part or build a plate with a through-hole and export a three-view drawing as a PDF. No custom add-in is required.

[Quick start](#quick-start) · [Build a plate and export a drawing](docs/workflows.md) · [Roadmap](#roadmap)

## Status

**v1.0.0 — stable core.** Tested on Windows x64 with Python 3.13 and SOLIDWORKS Design Premium for Students 2026 SP2.1 (34.2.1). Other SOLIDWORKS versions are untested.

| Mode | What you can do | Limits |
| --- | --- | --- |
| Read-only (default) | Inspect features, dimensions, material, mass and center of mass | No editing or saving |
| [Workspace](docs/workflows.md) | Edit dimensions and materials, add ISO holes, export STEP/STL and generate SLDDRW/PDF drawings | [Automatic dimensions](docs/tools.md#drawing-automation) are experimental. [Assembly edits](docs/tools.md#assembly-edits) require a saved workspace assembly |

[Part tool examples](docs/tools.md#part-tools) · [Download releases](https://github.com/uitopia-dev/solidworks-mcp/releases)

### [Assembly analysis](docs/tools.md#assembly-analysis)

> List every component, including nested parts. Flag missing references, total quantities by configuration and export a CSV. Check for interference in my workspace copy.

### Drawing automation

Generate a three-view assembly drawing, list views and add a BOM, balloons, straight sections or circular details. Batch-export saved drawings to PDF. **Review before saving.** Set `SW_MCP_EXPERIMENTAL_DIMENSIONS=1` in workspace mode to opt in. Automatic dimensions can appear even when SOLIDWORKS reports status 1. Check placement and the returned warning.

### Modeling and design data

Add sketch constraints, dimensions, revolved features, sweeps, lofts, patterns, shells and ISO fastener holes. Manage properties, configurations and references. Compare reports, capture views and package or convert files.

[Live validation](docs/validation.md) covers 15 read-only defaults and 76 standard workspace tools including those 15. Three opt-in tools are outside the stable core.

## See it in action

> How large is the active part along X, Y and Z? Show the coordinates you used.

`sw_get_part_bounds` returned this result in a live SOLIDWORKS 2026 test:

```json
{
  "min_mm": [-200.0, -120.0, 0.0],
  "max_mm": [200.0, 140.0, 50.0]
}
```

Subtracting each minimum from its maximum gives **400 × 260 × 50 mm**. These are approximate axis-aligned extents. Use the model's dimensioning and measurement tools for tolerance checks.

## Quick start

Run `./setup.ps1` once and copy its final JSON for a local stdio client. Use `./setup.ps1 -CheckOnly` to diagnose an existing install. [Details](docs/tools.md#installation-and-compatibility)

1. On Windows, install 64-bit Python 3.13 and make sure `python --version` resolves to it. Download this repository as a ZIP and extract it, or clone it.
2. Open PowerShell in the directory containing `setup.ps1`. Choose one setup command below.
3. Open a test part in desktop SOLIDWORKS. Start a new client session under the same Windows account and privilege level.
4. Ask **“Use sw_get_status and sw_active_document. Which SOLIDWORKS process and part am I looking at?”**

### Codex CLI

With `codex` on PATH, check for an existing entry named `solidworks-local` first.

```powershell
codex mcp list
.\setup.ps1 -RegisterCodex
codex mcp list
```

The script creates a local virtual environment, installs pinned dependencies, checks the MCP handshake and registers the server. To remove the registration, run `codex mcp remove solidworks-local`. Moving the checkout changes the paths, so register it again after moving.

### Other stdio clients

Run `.\setup.ps1` without arguments. For clients using `mcpServers`, merge the entry below into your configuration. Replace both example paths with absolute paths to your checkout. Keep any existing servers.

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

## What can I ask?

> Read the plate thickness and material. In the workspace copy, change the thickness to 9 mm, check the new mass and export plate.step. Ask before saving the native file.

| Task | Tools |
| --- | --- |
| Identify the running process and API revision | `sw_get_status` |
| Find open documents with unsaved changes | `sw_list_documents`, `sw_active_document` |
| List top-level features (default limit 100) | `sw_get_feature_tree` |
| Check selection indices and type codes | `sw_get_selection` |
| Compare configuration names and inspect current part bounds | `sw_get_configurations`, `sw_get_part_bounds` |
| Read linear and angular dimensions | `sw_get_dimensions` |
| Check material, mass, volume and center | `sw_get_material`, `sw_get_mass_properties` |
| Find registered add-ins | `sw_list_addins` |

[Inputs, output fields and examples](docs/tools.md) · [Optional add-in development mode](docs/addins.md)

To enable CAD editing and SLDDRW/PDF generation, follow the [workspace guide](docs/workflows.md) instead of the default registration above. In-place saves first copy the previous file to a `.bak` backup. Review all manufacturing outputs.

## Compatibility

| Environment | Evidence |
| --- | --- |
| SOLIDWORKS 2026 SP2.1, revision 34.2.1 | Live MCP tests covered inspection, part creation, third-angle drawing and PDF. |
| SOLIDWORKS 2027 and other releases | Untested. Run the [live check](CONTRIBUTING.md) before relying on results |
| Windows without SOLIDWORKS | Unit tests and the offline MCP handshake only |
| Add-in loading and unloading | Opt-in. Autotrace load/unload returned 0 on 2026. The DLL remained mapped after unload |

```mermaid
flowchart LR
    A[MCP client] <-->|stdio| B[sw_server.py]
    B <-->|serialized calls| C[sw_com.py]
    C <-->|IDispatch| D[Running SOLIDWORKS]
    C --> E[Windows registry]
```

The adapter connects on each call using `SldWorks.Application`. It uses late binding without shipping version-specific SOLIDWORKS assemblies. Registry discovery still depends on installed product keys. Keep a single SOLIDWORKS instance open and avoid switching documents during commands. Save externally created drafts in the workspace before editing them.

## Roadmap

Maintenance priorities are fixes from everyday design work and compatibility testing.

- [x] Insert components into assemblies
- [x] Expand sketch and solid modeling tools
- [x] Manage design data and batch exports
- [x] Simplify setup and strengthen file protection
- [x] Exercise every tool in SOLIDWORKS and document the scope of stable support

## Not planned

- Sending NC programs directly to a CNC machine or controlling it.
- Redistributing SOLIDWORKS or its proprietary DLLs, or bypassing license checks.

## Privacy and license

The server runs locally. Your client can forward returned document paths, feature names and geometry to its model provider. Review your client's data policy before opening confidential designs. See [Security](SECURITY.md).

[Changelog](CHANGELOG.md) · [Development and testing](CONTRIBUTING.md)

This is an independent, unofficial project. It is not affiliated with, endorsed, sponsored or supported by Dassault Systèmes or Dassault Systèmes SolidWorks Corporation. SOLIDWORKS is a trademark or registered trademark of Dassault Systèmes SolidWorks Corporation or its affiliates, used here only to describe compatibility. SOLIDWORKS and its SDK are not bundled. A licensed copy of SOLIDWORKS is required, and its terms apply. This project's code is available under the [MIT License](LICENSE). Separate terms apply to third-party dependencies. Provided without warranty; review CAD models and drawings before manufacturing.
