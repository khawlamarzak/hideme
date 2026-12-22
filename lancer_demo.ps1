# HIDEme - lance la console Streamlit et ouvre la page dans le navigateur.
# Usage : double-clic sur lancer_demo.bat
#         ou :  powershell -ExecutionPolicy Bypass -File .\lancer_demo.ps1
# (fichier volontairement en ASCII pour Windows PowerShell 5.1)

$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot
$url = "http://127.0.0.1:8501"

function Test-DemoEnLigne {
    try {
        $r = Invoke-WebRequest "$url/_stcore/health" -UseBasicParsing -TimeoutSec 2
        return ($r.StatusCode -eq 200 -and $r.Content -match "ok")
    } catch { return $false }
}

# 1) Si la demo tourne deja : on ouvre simplement le navigateur.
if (Test-DemoEnLigne) {
    Write-Host "La console HIDEme tourne deja sur $url - ouverture du navigateur..." -ForegroundColor Green
    Start-Process $url
    exit 0
}

# 2) Choisir l'interpreteur Python (venv si present).
$python = "python"
if (Test-Path ".venv\Scripts\python.exe") { $python = ".venv\Scripts\python.exe" }

& $python -c "import streamlit, langgraph, mcp, sklearn, fastapi, uvicorn" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installation des dependances de la plateforme (requirements-plateforme.txt)..." -ForegroundColor Yellow
    & $python -m pip install -r requirements-plateforme.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Echec de l'installation. Lance manuellement : $python -m pip install -r requirements-plateforme.txt" -ForegroundColor Red
        exit 1
    }
}

Write-Host "Demarrage de la console HIDEme (le NER XLM-R peut mettre ~10 s a charger)..." -ForegroundColor Cyan
$args = @("-m", "streamlit", "run", "app\streamlit_app.py", "--server.port", "8501", "--server.headless", "true", "--browser.gatherUsageStats", "false")
$serveur = Start-Process -FilePath $python -ArgumentList $args -WorkingDirectory $PSScriptRoot -PassThru

# 3) Attendre que le serveur reponde, puis ouvrir le navigateur.
$pret = $false
for ($i = 0; $i -lt 90; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-DemoEnLigne) { $pret = $true; break }
    if ($serveur.HasExited) { break }
}
if ($pret) {
    Write-Host "Console prete : $url - ouverture du navigateur." -ForegroundColor Green
    Start-Process $url
} else {
    Write-Host "Le serveur n'a pas repondu. Regarde la fenetre Streamlit ou relance : $python -m streamlit run app\streamlit_app.py" -ForegroundColor Red
}
