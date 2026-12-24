# Contributing

[Home](README.md) · [Tool reference](docs/tools.md) · [Security](SECURITY.md)

Bug reports and compatibility results are welcome in English or Japanese. Please use synthetic parts and anonymize paths. Discuss larger changes in an issue before implementing them.

## Local checks

From the checkout on Windows with Python 3.13:

```powershell
.\setup.ps1
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe smoke.py
```

The Windows CI workflow runs the unit tests and offline protocol check. Neither requires a SOLIDWORKS installation. Keep stdout available for MCP messages.

## Live check

Open a nonempty sample part in one SOLIDWORKS instance and run:

```powershell
.\.venv\Scripts\python.exe smoke.py --live
```

Record the release, service pack, Python version and failing tool names. The live check looks for structured responses. It does not compare geometry to a reference or exercise DLL loading.

## Design and review

- Keep COM and registry access in `sw_com.py`. Keep MCP schemas and tool annotations in `sw_server.py`.
- Acquire COM objects inside the serialized session and return plain data. Avoid retaining document handles between requests.
- Document units, bounds and failure behavior. Include a mock test and update both README files for user-visible changes.
- Keep state-changing tools opt-in. Avoid arbitrary shell commands, registry writes and caller-supplied executable paths.
- Keep the lock file aligned with `pyproject.toml`. Exclude CAD models, SDK binaries, local configuration and logs.

Submit only material that you can contribute under the [MIT License](LICENSE). Keep third-party CAD libraries and data out of commits.

## Extended part test

With a running SOLIDWORKS session and ISO Hole Wizard data, run `python live_workflow.py C:\CAD\MCP-Test "Plain Carbon Steel"`. Replace the last argument with an exact material name in the local SOLIDWORKS materials database. This creates a separate part, checks dimensions, material, mass, center and holes, and writes STEP/STL files. Omit the material argument for the drawing workflow.

## Workspace tests

Run `python smoke.py --workspace` offline. With the virtual environment active and SOLIDWORKS open, run `python live_workflow.py C:\CAD\MCP-Test` to create a part, SLDDRW and PDF in a new subdirectory. These tests leave output files and open documents for review.
