param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Requirements = Join-Path $ProjectRoot "requirements.txt"

Write-Host "Installing mo-kiss runtime dependencies with $Python ..."
& $Python -m pip install -r $Requirements
if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed (exit $LASTEXITCODE)."
}

Write-Host "Setup complete. Start the game with: $Python main.py"
