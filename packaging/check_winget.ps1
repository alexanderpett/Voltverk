# Exercise WinGet only on a fresh, disposable GitHub-hosted Windows runner.
param([Parameter(Mandatory)][string]$Manifest, [Parameter(Mandatory)][string]$LauncherHash, [switch]$DefaultExtraction)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
  throw 'This integration test is only for isolated GitHub-hosted Windows runners.'
}
function Get-VerifiedDependency([string]$Name, [string]$Expected) {
  $path = Join-Path $env:RUNNER_TEMP $Name
  Invoke-WebRequest "https://github.com/microsoft/winget-cli/releases/download/v1.30.320/$Name" -OutFile $path
  if ((Get-FileHash $path).Hash -ne $Expected) { throw "WinGet package mismatch for $Name" }
  return $path
}
$client = Get-AppxPackage Microsoft.DesktopAppInstaller
if (!$client -or [version]$client.Version -lt [version]'1.28.0.0') {
  $bundle = Get-VerifiedDependency 'Microsoft.DesktopAppInstaller_8wekyb3d8bbwe.msixbundle' 'b2e5161a4e767b18965712a709ddb1b9c01e277a315deb0e125637fa2e627a3c'
  $deps = Get-VerifiedDependency 'DesktopAppInstaller_Dependencies.zip' '30201a7a84d2204ec2f22729794f86f726cde5c6f33437d1e54a2bc113b500a0'
  $dir = Join-Path $env:RUNNER_TEMP 'winget-deps'
  Expand-Archive -LiteralPath $deps -DestinationPath $dir
  $packages = @(Get-ChildItem "$dir/x64" -File | Where-Object Extension -in '.appx','.msix')
  Add-AppxPackage -Path $bundle -DependencyPath $packages.FullName
}
$exe = Join-Path (Get-AppxPackage Microsoft.DesktopAppInstaller).InstallLocation winget.exe
function Invoke-WinGet {
  Write-Host "::notice::Running WinGet $args at $(Get-Date -AsUTC -Format o)"
  & $exe @args
  if ($LASTEXITCODE -ne 0) { throw "winget $args returned $LASTEXITCODE" }
}
Invoke-WinGet --version
Invoke-WinGet validate --manifest $Manifest
# On ephemeral Windows runners, use WinGet's built-in tar extraction option
# for this many small files. Keep normal archive validation and hash checks.
# https://github.com/microsoft/winget-cli/issues/3505
$state = Join-Path $env:LOCALAPPDATA 'Packages/Microsoft.DesktopAppInstaller_8wekyb3d8bbwe/LocalState'
$settings = Join-Path $state 'settings.json'
$prior = if (Test-Path $settings) { [IO.File]::ReadAllText($settings) }
if (!$DefaultExtraction -and !$prior) {
  New-Item -ItemType Directory -Force -Path $state | Out-Null
  Set-Content -Encoding utf8NoBOM -Path $settings -Value '{"installBehavior":{"archiveExtractionMethod":"tar"}}'
}
Invoke-WinGet settings --enable LocalManifestFiles
try {
  Write-Host "Use unmodified default extraction settings: $DefaultExtraction"
  Invoke-WinGet install --manifest $Manifest --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity
  try {
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path','User')
    $launcher = (Get-Command Voltverk.exe -CommandType Application).Source
    $folder = Split-Path $launcher
    if ((Get-FileHash $launcher).Hash -ne $LauncherHash) { throw 'Unexpected launcher hash' }
    foreach ($file in 'runtime/pythonw.exe','program/main.py','program/examples/Motortavle.voltverk') {
      if (!(Test-Path (Join-Path $folder $file))) { throw "Missing $file" }
    }
    Write-Host "Verified installation and executable hash. Requesting normal window launch."
    # A fresh, isolated user profile tests the saved-language launch path.
    # test_first_run.py exercises accepting and skipping the welcome screen.
    $profileDir = Join-Path $env:RUNNER_TEMP 'Voltverk-Test-User'
    $prefs = Join-Path $profileDir 'Voltverk'
    New-Item -ItemType Directory -Path $prefs -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $prefs 'visning.json') -Value '{"program":{"setup_complete":true,"language":"en","country":"INT"}}' -Encoding ascii
    $options = @{ LOCALAPPDATA = $profileDir }
    if ($DefaultExtraction) {
      # Bound the wait in case Windows requires interactive confirmation on this runner.
      $launch = Start-ThreadJob -ArgumentList $launcher,$options -ScriptBlock {
        param($path,$options)
        Start-Process -FilePath $path -WorkingDirectory $env:RUNNER_TEMP -Environment $options -PassThru -ErrorAction Stop
      }
      if (!(Wait-Job $launch -Timeout 45)) {
        Get-Process pwsh,Voltverk,pythonw -ErrorAction SilentlyContinue |
          Select-Object ProcessName, MainWindowTitle, Responding | Format-Table | Out-Host
        throw 'Windows did not return from Start-Process on this runner within 45 seconds'
      }
      $p = Receive-Job $launch -ErrorAction Stop
    } else {
      $p = Start-Process -FilePath $launcher -WorkingDirectory $env:RUNNER_TEMP -Environment $options -PassThru
    }
    Write-Host "Windows returned process $($p.Id). Waiting for the project window."
    try {
      for ($i=0; $i -lt 30; $i++) {
        if ($p.HasExited) { throw "Launcher exited before the window opened ($($p.ExitCode))" }
        $ui = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object {
          $_.Path -eq (Join-Path $folder 'runtime\pythonw.exe') -and $_.MainWindowTitle -like '* — Voltverk'
        } | Select-Object -First 1
        if ($ui) { break }
        Start-Sleep -Seconds 1
      }
      if (!$ui) { throw 'No Voltverk main window' }
      Write-Host "Voltverk opened via PATH. Window title $($ui.MainWindowTitle)"
      [void]$ui.CloseMainWindow()
      if (!$p.WaitForExit(10000)) { throw 'Application did not close' }
      if ($p.ExitCode -ne 0) { throw "Unexpected launcher exit code $($p.ExitCode)" }
    } finally {
      if (!$p.HasExited) { $p.Kill($true); $p.WaitForExit() }
    }
  } finally {
    # Local manifests use WinGet's generated product code instead of a public catalog ID.
    $entry = @(Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Voltverk.Voltverk_*' |
      Where-Object { $_.DisplayName -eq 'Voltverk' })
    if ($entry.Count -ne 1) { throw 'Expected exactly one Voltverk user registration' }
    $code = $entry[0].PSChildName
    Invoke-WinGet uninstall --product-code $code --exact --source winget --disable-interactivity
    if (Test-Path -LiteralPath $entry[0].PSPath) { throw 'Voltverk registration remains' }
  }
  if (Test-Path $launcher) { throw 'Launcher remains installed' }
} finally {
  Invoke-WinGet settings --disable LocalManifestFiles
  if (!$DefaultExtraction -and !$prior) { Remove-Item -LiteralPath $settings -ErrorAction SilentlyContinue }
}
