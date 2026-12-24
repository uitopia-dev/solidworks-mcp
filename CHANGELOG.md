# Changelog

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
