@echo off
cd /d "%~dp0"
echo Karacsonyi Kigyos-Letras inditasa...
start "" cmd /c "timeout /t 2 >nul & start http://localhost:8080/tanar"
python inditas.py
pause
