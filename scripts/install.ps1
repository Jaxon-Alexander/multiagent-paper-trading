# Run from anywhere: powershell -ExecutionPolicy Bypass -File scripts/install.ps1
# Uses the default `python` on PATH. For Python 3.12 specifically, create/activate
# a venv with `py -3.12 -m venv .venv` first, then install `.[dev]` manually.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    & python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create a Python virtual environment.' }
}
$venvPython = Join-Path $root '.venv\Scripts\python.exe'
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'pip upgrade failed.' }
& $venvPython -m pip install -e '.[dev]'
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
& $venvPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Installed package requirements are inconsistent.' }
& $venvPython -m streamlit --version
if ($LASTEXITCODE -ne 0) { throw 'Streamlit is missing; installation failed.' }
Write-Host 'Installation complete. Run: .\.venv\Scripts\python.exe -m streamlit run ui/app.py'
