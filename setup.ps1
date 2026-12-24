param([switch]$RegisterCodex, [string]$Workspace, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
if ($CheckOnly -and $RegisterCodex) { throw 'CheckOnly cannot register a server' }
if ($Workspace) {
    if (!(Test-Path -LiteralPath $Workspace -PathType Container)) { throw "Workspace must exist" }
    $Workspace = (Resolve-Path -LiteralPath $Workspace).Path
    if ($Workspace.StartsWith('\\')) { throw 'Choose a local workspace' }
}
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    $check = "import sys,struct,platform; print(sys.version_info[:2] == (3,13) and struct.calcsize('P') == 8 and sys.platform == 'win32' and platform.machine().lower() in ('amd64','x86_64'))"
    if (Test-Path -LiteralPath $python) {
        if ((& $python -c $check) -ne 'True') { throw 'Existing .venv requires Windows Python 3.13 x64. Move it aside and retry.' }
    } else {
        if ($CheckOnly) { throw 'Run setup.ps1 first to install the local environment' }
        if ((python -c $check) -ne 'True') { throw 'Windows Python 3.13 x64 on PATH is required.' }
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'venv failed' }
    }
    if (!$CheckOnly) {
        & $python -m pip install -r requirements-lock.txt
        if ($LASTEXITCODE) { throw 'Dependency installation failed' }
    }
    & $python -m pip check
    if ($LASTEXITCODE) { throw 'Dependency check failed' }
    & $python smoke.py
    if ($LASTEXITCODE) { throw 'MCP smoke test failed' }
    $testArgs = @('--workspace')
    if ($Workspace) { $testArgs += @('--root',$Workspace) }
    & $python smoke.py @testArgs
    if ($LASTEXITCODE) { throw 'Workspace test failed' }
    $entry = @{command=$python; args=@((Join-Path $PSScriptRoot 'sw_server.py'))}
    if ($Workspace) { $entry.env = @{SW_MCP_WORKSPACE=$Workspace} }
    @{mcpServers=@{'solidworks-local'=$entry}} | ConvertTo-Json -Depth 6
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
