param([switch]$RegisterCodex, [string]$Workspace)
$ErrorActionPreference = 'Stop'
if ($Workspace) {
    if (!$RegisterCodex) { throw "-Workspace needs -RegisterCodex" }
    if (!(Test-Path -LiteralPath $Workspace -PathType Container)) { throw "Workspace must exist" }
    $Workspace = (Resolve-Path -LiteralPath $Workspace).Path
}
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    $check = "import sys,struct,platform; print(sys.version_info[:2] == (3,13) and struct.calcsize('P') == 8 and sys.platform == 'win32' and platform.machine().lower() in ('amd64','x86_64'))"
    if (Test-Path -LiteralPath $python) {
        if ((& $python -c $check) -ne 'True') { throw 'Existing .venv requires Windows Python 3.13 x64. Move it aside and retry.' }
    } else {
        if ((python -c $check) -ne 'True') { throw 'Windows Python 3.13 x64 on PATH is required.' }
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'venv failed' }
    }
    & $python -m pip install -r requirements-lock.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed' }
    & $python smoke.py
    if ($LASTEXITCODE) { throw 'MCP smoke test failed' }
    & $python smoke.py --workspace
    if ($LASTEXITCODE) { throw 'Workspace test failed' }
    if ($RegisterCodex) {
        $options = @()
        if ($Workspace) {
            $options = @("--env", "SW_MCP_WORKSPACE=$Workspace")
        }
        codex mcp add solidworks-local @options -- $python (Join-Path $PSScriptRoot 'sw_server.py')
        if ($LASTEXITCODE) { throw 'Codex registration failed' }
    }
} finally {
    Pop-Location
}
