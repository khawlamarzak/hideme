@echo off
rem HIDEme - double-clique ce fichier pour lancer la console de demonstration.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0lancer_demo.ps1"
if errorlevel 1 pause
