# Integration test for an unpacked Windows x64 build. Run from PowerShell.
# .\packaging\check_copilot.ps1 -Voltverk .\Voltverk
# Supply -Copilot C:\...\copilot.exe to run entirely offline.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)] [string] $Voltverk,
    [string] $Copilot
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $Voltverk).Path
$python = (Resolve-Path -LiteralPath (Join-Path $root 'runtime\python.exe')).Path
$program = (Resolve-Path -LiteralPath (Join-Path $root 'program')).Path
$test = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\qa\copilot_windows.py')).Path
$temp = Join-Path ([System.IO.Path]::GetTempPath()) ('voltverk-cli-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    if (-not $Copilot) {
        $archive = Join-Path $temp 'cli.tgz'
        $url = 'https://registry.npmjs.org/@github/copilot-win32-x64/-/copilot-win32-x64-1.0.125.tgz'
        $expected = 'E43532DDB7DA1EF50416946E44CC6FF1042D1732EA557C9B0E354857AD272BA4814E57F748C53D63B17B68CC23085E3B8748AAC7AE468841E3C21930ED0F6896'
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA512).Hash -ne $expected) {
            throw 'Copilot CLI archive checksum mismatch.'
        }
        & tar.exe -xzf $archive -C $temp package/copilot.exe
        if ($LASTEXITCODE -ne 0) { throw 'Could not unpack the official Copilot CLI executable.' }
        $Copilot = Join-Path $temp 'package\copilot.exe'
    }
    $exe = (Resolve-Path -LiteralPath $Copilot).Path
    & $python -I -B $test --src $program --copilot $exe
    if ($LASTEXITCODE -ne 0) { throw 'Voltverk MCP smoke test failed.' }
} finally {
    Remove-Item -LiteralPath $temp -Recurse -Force
}
