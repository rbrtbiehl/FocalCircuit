@echo off
setlocal
cd /d "%~dp0" || exit /b 1
echo Setup downloads packages from PyPI and a portrait model from Google.
echo See THIRD-PARTY.md and SOFTWARE-TERMS.md before proceeding.
if /i not "%~1"=="--ci" (
    type SOFTWARE-TERMS.md
    echo Review THIRD-PARTY.md before continuing.
    choice /C YN /N /M "Accept the FocalCircuit software terms and continue with installation? [Y/N] "
    if errorlevel 2 exit /b 1
    if not errorlevel 1 exit /b 1
)
py -3.12 -c "import sys, platform; sys.exit(platform.machine().lower() != 'amd64' or sys.maxsize < 2**32)"
if errorlevel 1 (
    echo Install Python 3.12 x64 with the Python launcher from python.org.
    goto failed
)
py -3.12 -m venv .venv || goto failed
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple -r requirements.txt || goto failed
"%PY%" -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple --no-deps -r windows-preview.txt || goto failed
"%PY%" -m pip --isolated install --index-url https://pypi.org/simple --no-deps -r wireless-requirements.txt || goto failed
"%PY%" model.py || goto failed
"%PY%" app.py --self-test || goto failed
echo Setup passed. Open FocalCircuit.cmd to start the station.
if /i not "%~1"=="--ci" pause
exit /b 0
:failed
echo Setup failed. Review the error above and retry Setup.cmd.
if /i not "%~1"=="--ci" pause
exit /b 1
