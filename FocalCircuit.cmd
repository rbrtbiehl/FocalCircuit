@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\pythonw.exe" goto missing
if not exist "models\face_landmarker.task" goto missing
start "" ".venv\Scripts\pythonw.exe" "app.py"
exit /b 0
:missing
echo Run Setup.cmd in this folder before opening FocalCircuit.
pause
exit /b 1
