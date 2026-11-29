<#
.SYNOPSIS
  Builds the PAI Windows desktop app for Windows 10/11 x64: a one-folder build, then a single PAI.exe.
.DESCRIPTION
  Self-contained and repeatable: downloads a pinned portable CPython from nuget.org into the work folder (nothing is
  installed on the system), installs the packages from requirements.txt and requirements-desktop.txt into a fresh venv,
  runs PyInstaller with pai_desktop.spec, and runs each build's self-check (PAI.exe --check) in a throwaway data folder.
  Build output stays in the work folder, outside OneDrive.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File build_windows.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File build_windows.ps1 -SkipOneFile
#>
param(
    [string]$WorkDir = (Join-Path $env:LOCALAPPDATA "PAI-build"),
    [switch]$SkipOneFile,
    [switch]$SkipCheck
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # Invoke-WebRequest is much faster without its progress bar
$PythonVersion = "3.12.10"
$Source = $PSScriptRoot

function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Failed ($LASTEXITCODE): $Exe $($Arguments -join ' ')" }
}

function Test-Build([string]$Exe) {
    # a data folder with a space and non-ASCII letters, as Windows user names can have
    $name = "PAI check " + [guid]::NewGuid().ToString("N").Substring(0, 8) + " " + [char]0x00FC + [char]0x4E2D
    $checkHome = Join-Path $env:TEMP $name
    $env:PAI_HOME = $checkHome
    try { $process = Start-Process -FilePath $Exe -ArgumentList "--check" -Wait -PassThru }
    finally { Remove-Item Env:PAI_HOME }
    Get-Content -Encoding UTF8 (Join-Path $checkHome "logs\check.txt") -ErrorAction SilentlyContinue
    if ($process.ExitCode -ne 0) { throw "Self-check of $Exe failed. Logs: $checkHome\logs" }
    Remove-Item -Recurse -Force $checkHome
    Write-Host "Self-check passed: $Exe"
}

New-Item -ItemType Directory -Force $WorkDir | Out-Null
$python = Join-Path $WorkDir "python\tools\python.exe"
if (-not (Test-Path $python)) {
    $package = Join-Path $WorkDir "python-$PythonVersion.zip"
    Write-Host "Downloading portable CPython $PythonVersion from nuget.org"
    Invoke-WebRequest "https://www.nuget.org/api/v2/package/python/$PythonVersion" -OutFile $package
    Expand-Archive $package (Join-Path $WorkDir "python") -Force
}

$venv = Join-Path $WorkDir "venv"
if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }  # a fresh venv every build
Invoke-Checked $python @("-m", "venv", $venv)
$venvPython = Join-Path $venv "Scripts\python.exe"
Write-Host "Installing packages"
Invoke-Checked $venvPython @("-m", "pip", "install", "--disable-pip-version-check", "--quiet",
    "-r", (Join-Path $Source "requirements.txt"), "-r", (Join-Path $Source "requirements-desktop.txt"))
$versions = Join-Path $WorkDir "build-versions.txt"
& $venvPython -m pip freeze --disable-pip-version-check | Set-Content -Encoding UTF8 $versions

$spec = Join-Path $Source "pai_desktop.spec"
Write-Host "Stage A: one-folder build"
Remove-Item Env:PAI_ONEFILE -ErrorAction SilentlyContinue
Invoke-Checked $venvPython @("-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
    "--distpath", (Join-Path $WorkDir "dist"), "--workpath", (Join-Path $WorkDir "work"), $spec)
$folderExe = Join-Path $WorkDir "dist\PAI\PAI.exe"
Copy-Item $versions (Join-Path $WorkDir "dist\PAI")
if (-not $SkipCheck) { Test-Build $folderExe }

if (-not $SkipOneFile) {
    Write-Host "Stage B: single PAI.exe"
    $env:PAI_ONEFILE = "1"
    try {
        Invoke-Checked $venvPython @("-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
            "--distpath", (Join-Path $WorkDir "dist-onefile"), "--workpath", (Join-Path $WorkDir "work-onefile"), $spec)
    } finally { Remove-Item Env:PAI_ONEFILE }
    if (-not $SkipCheck) { Test-Build (Join-Path $WorkDir "dist-onefile\PAI.exe") }
}

Write-Host "Done. One-folder app: $folderExe"
if (-not $SkipOneFile) { Write-Host "Single file: $(Join-Path $WorkDir 'dist-onefile\PAI.exe')" }
