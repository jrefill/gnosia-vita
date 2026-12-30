# Builds packaging\dist\GnosiaVitaPatcher.exe and a release zip.
# Needs Python 3.11.4+ with Tkinter (the python.org installer's default) and vita_patcher\kit.zip, made here first when
# missing or with -RebuildKit (see build_kit.py for what that needs).
[CmdletBinding()]
param([string]$Python = "", [string]$Venv = "", [switch]$RebuildKit)

$ErrorActionPreference = "Stop"
$packaging = $PSScriptRoot
$root = Split-Path -Parent $packaging
$venv = if ($Venv) { $Venv } else { Join-Path $root ".tooling\patcher-venv" }
$kit = Join-Path $root "vita_patcher\kit.zip"

$venvPython = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPython)) {
    if ($Python -eq "") { $Python = (Get-Command python -ErrorAction Stop).Source }
    & $Python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Creating the build venv failed" }
}
& $venvPython -c "import tkinter"
if ($LASTEXITCODE -ne 0) { throw "The build Python has no Tkinter; pass -Python with one that has it (and delete $venv)" }
& $venvPython -c "import importlib.util as u, sys; sys.exit(u.find_spec('PyInstaller') is None)"
if ($LASTEXITCODE -ne 0) {
    & $venvPython -m pip install --quiet --disable-pip-version-check "pyinstaller>=6.10"
    if ($LASTEXITCODE -ne 0) { throw "Installing PyInstaller failed" }
}
if ($RebuildKit -or -not (Test-Path -LiteralPath $kit)) {
    & $venvPython -X utf8 (Join-Path $packaging "build_kit.py")
    if ($LASTEXITCODE -ne 0) { throw "Making the kit failed" }
}

$dist = Join-Path $packaging "dist"
$exe = Join-Path $dist "GnosiaVitaPatcher.exe"
# An open patcher window locks its exe against overwriting but not renaming: move it aside, and remove it on a later build.
Get-ChildItem -Path (Join-Path $dist "GnosiaVitaPatcher.exe.*.old") -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
if (Test-Path -LiteralPath $exe) { Move-Item -LiteralPath $exe -Destination "$exe.$(Get-Date -Format yyyyMMddHHmmss).old" }
& $venvPython -m PyInstaller --noconfirm --clean --distpath $dist --workpath (Join-Path $packaging "build") (Join-Path $packaging "gnosia_vita_patcher.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# A windowed exe: PowerShell would not wait for it with "&".
$check = Start-Process -FilePath $exe -ArgumentList "self-check" -Wait -PassThru -WindowStyle Hidden
if ($check.ExitCode -ne 0) { throw "The built patcher failed its self-check (exit $($check.ExitCode))" }

$version = (& $venvPython -c "import sys; sys.path.insert(0, r'$root'); import vita_patcher; print(vita_patcher.__version__)").Trim()
$zip = Join-Path $dist "GnosiaVitaPatcher-$version-windows-x64.zip"
Remove-Item -LiteralPath $zip -ErrorAction SilentlyContinue
# The licences go along: ours, those of the software in the kit, and those of the Python and Tcl/Tk inside the exe.
$licenses = Join-Path $packaging "build\licenses"
New-Item -ItemType Directory -Force -Path $licenses | Out-Null
$pythonHome = (& $venvPython -c "import sys; print(sys.base_prefix)").Trim()
$tk = Get-ChildItem -Path (Join-Path $pythonHome "tcl\tk*\license.terms") | Select-Object -First 1
if (-not $tk) { throw "No Tcl/Tk licence found in $pythonHome" }
foreach ($n in "LICENSE", "DISCLAIMER.md", "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_LICENSES.txt") { Copy-Item -LiteralPath (Join-Path $root $n) -Destination $licenses }
Copy-Item -LiteralPath (Join-Path $pythonHome "LICENSE.txt") -Destination (Join-Path $licenses "PYTHON_LICENSE.txt")
Copy-Item -LiteralPath $tk.FullName -Destination (Join-Path $licenses "TCL_TK_LICENSE.txt")
Compress-Archive -LiteralPath $exe, (Join-Path $packaging "README-release.txt"), $licenses -DestinationPath $zip
Get-Item -LiteralPath $exe, $zip | Select-Object FullName, Length
