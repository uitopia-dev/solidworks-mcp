# Changelog

## 1.0.0

- First stable core release. The 76 standard workspace tools include 15 read-only defaults.
- Document live validation and the limits of three opt-in tools. Runtime code is unchanged from 0.9.1.

## 0.9.1

- **Migration** — Automatic dimensioning is now off by default. Enable `SW_MCP_EXPERIMENTAL_DIMENSIONS=1` in workspace mode only when testing on copies. A nonzero API result can leave dimensions in the drawing.
- Reject short tapped-hole drill depths before feature creation. Check all registered schemas for unknown arguments, including developer modes.

## 0.9.0

- Improve workspace file protection, COM errors, input checks and setup diagnostics.

## 0.8.0

- Manage properties, configurations and references. Compare reports, capture views and package or convert files.

## 0.7.0

- Add sketch constraints, dimensions, revolved features, sweeps, lofts, patterns, shells and ISO fastener holes.

## 0.6.0

- Inspect drawing views, add BOM tables, balloons, sections and details, and export batches of PDFs. Experimental automatic dimensions can return a nonzero status after insertion. Review before saving.

## 0.5.0

- Insert, replace, position, fix and suppress assembly components. Manage reference-plane mates, switch configurations and check rebuilds.

## 0.4.0

- Inspect nested assemblies, references, mate states, mass and parts-only BOM. Export CSV and check interference in workspace mode.

## 0.3.0

- Read part dimensions, material, mass, volume and center of mass. The default mode now exposes 11 tools.
- Edit driving dimensions and part materials, create ISO blind and through holes, and export STEP/STL in workspace mode (40 tools total).
- Tested with SOLIDWORKS 2026 SP2.1 on Windows x64 using a plate, a localized steel material and two drill sizes. Other versions remain unverified.

## 0.2.0 — 2026-12-24

- Eight read-only tools and 33 workspace tools by default. Verified on SOLIDWORKS 2026 SP2.1 only.
- Back up in-place saves and reject ambiguous document names and oversized inputs.
- Rebuild drawings and check three model views for geometry before export.
- Reject unknown tool arguments and prevent silent save fallback on empty filenames.
- Resolve sketch points on visible solid faces and disable tangent propagation for edge finishing.

- Added opt-in CAD editing, three-view SLDDRW and PDF output.
- Added a separate unrestricted Python option, disabled by default.
- Added an end-to-end test for a plate with a hole.

## 0.1.0 — Initial development

- Added read-only tools for session, document, feature, selection, configuration, approximate geometry and add-in inspection.
- Added optional PID-checked loading and unloading of configured development DLLs.
- Added Windows setup, offline protocol checks, unit tests and a live inspection test.
- Verified the default tools with a part open in SOLIDWORKS 2026 SP2.1. Other versions and DLL state changes remain unverified.
