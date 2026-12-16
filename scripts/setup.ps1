$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed." }
}
$py = ".\.venv\Scripts\python.exe"
if ((-not (Test-Path ".env")) -or ((Get-Item ".env").Length -eq 0)) { Copy-Item ".env.example" ".env" }
& $py -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $py -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Package installation failed. Send the complete pip error; use a compatible Python version if wheels are unavailable." }
& $py -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Smoke test failed." }
Write-Host "Setup complete. Configure .env (optional PostgreSQL) before bootstrap." -ForegroundColor Green
