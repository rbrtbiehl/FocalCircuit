@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONOPTIMIZE="
set "PYTHONUTF8=1"
set "INTERACTIVE=1"
if /i "%~1"=="--ci" set "INTERACTIVE="
if /i "%~1"=="--check" set "INTERACTIVE="
if defined INTERACTIVE (
    echo Setup downloads packages from PyPI and a portrait model from Google.
    type SOFTWARE-TERMS.md
    echo Review THIRD-PARTY.md before continuing.
    choice /C YN /N /M "Accept the FocalCircuit software terms and continue with installation? [Y/N] "
    if errorlevel 2 exit /b 1
    if not errorlevel 1 exit /b 1
)
:check
echo [1/7] Checking Python and Windows components...
set "BASE="
set "ERRORCODE=10"
set "HELP=https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe"
if defined FC_PYTHON (
    set "CANDIDATE=%FC_PYTHON%"
    call :probe
    goto checked
)
rem Re-read the registry on every retry. Setup's original PATH may be stale.
for %%V in (3.14 3.13 3.12 3.14-64 3.13-64 3.12-64) do (
    set "CANDIDATE=%LocalAppData%\Python\pythoncore-%%V\python.exe"
    call :probe
    if defined BASE goto checked
    for %%K in (HKCU HKLM) do (
        for /f "tokens=2,*" %%A in ('%SystemRoot%\System32\reg.exe query "%%K\Software\Python\PythonCore\%%V\InstallPath" /v ExecutablePath /reg:64 2^>nul') do (
            if /i "%%A"=="REG_SZ" (
                set "CANDIDATE=%%B"
                call :probe
                if defined BASE goto checked
            )
        )
    )
)
for %%V in (314 313 312) do (
    set "CANDIDATE=%LocalAppData%\Programs\Python\Python%%V\python.exe"
    call :probe
    if defined BASE goto checked
    set "CANDIDATE=%ProgramFiles%\Python%%V\python.exe"
    call :probe
    if defined BASE goto checked
)
rem Search only PATH, never the current download folder or Store aliases.
for /f "delims=" %%P in ('%SystemRoot%\System32\where.exe $PATH:python.exe 2^>nul ^| %SystemRoot%\System32\findstr.exe /i /v /l /c:"\WindowsApps"') do (
    set "CANDIDATE=%%P"
    call :probe
    if defined BASE goto checked
)
:checked
if not defined BASE (
    echo Install standard 64-bit Python 3.14 from Python.org with pip, then retry.
    goto help
)
if "%ERRORCODE%"=="11" (
    echo Windows Media Foundation is unavailable. On Windows N/KN install the Media Feature Pack and restart Windows.
    set "HELP=https://support.microsoft.com/en-us/windows/experience/platform-variants/media-feature-pack-for-windows-n"
    goto help
)
if /i "%~1"=="--check" exit /b 0
echo [2/7] Creating a private Python environment...
set "ERRORCODE=20"
"%BASE%" -I -m venv .venv || goto failed
set "PY=.venv\Scripts\python.exe"
if not exist ".venv\Scripts\pythonw.exe" goto failed
"%PY%" -I -m pip --version || goto failed
echo [3/7] Installing FocalCircuit libraries from PyPI...
set "ERRORCODE=21"
"%PY%" -I -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple -r requirements.txt || goto failed
echo [4/7] Installing USB and preview libraries...
"%PY%" -I -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple --no-deps -r windows-preview.txt || goto failed
echo [5/7] Installing wireless support...
"%PY%" -I -m pip --isolated install --index-url https://pypi.org/simple --no-deps -r wireless-requirements.txt || goto failed
echo [6/7] Downloading and verifying the portrait model...
set "ERRORCODE=22"
"%PY%" model.py || goto failed
echo [7/7] Testing Windows components, camera simulation and local proofs...
set "ERRORCODE=23"
"%PY%" app.py --self-test && goto passed
"%PY%" -I setup_runtime.py --diagnose
if "%errorlevel%"=="12" (
    set "ERRORCODE=12"
    set "HELP=https://aka.ms/vc14/vc_redist.x64.exe"
    echo Install or repair the Microsoft Visual C++ x64 runtime and retry.
    goto help
)
goto failed
:passed
echo Setup passed. Open FocalCircuit.cmd to start the station.
if defined INTERACTIVE pause
exit /b 0

:probe
if not exist "%CANDIDATE%" exit /b 0
"%CANDIDATE%" -I setup_runtime.py
if "%errorlevel%"=="11" (
    set "BASE=%CANDIDATE%"
    set "ERRORCODE=11"
    exit /b 0
)
if "%errorlevel%"=="0" set "BASE=%CANDIDATE%"
exit /b 0

:help
echo %HELP%
if not defined INTERACTIVE exit /b %ERRORCODE%
choice /C DRC /N /M "[D] Open download or help page  [R] Recheck and continue  [C] Cancel "
if errorlevel 3 exit /b %ERRORCODE%
if errorlevel 2 goto check
if not errorlevel 1 exit /b %ERRORCODE%
start "" "%HELP%"
goto help

:failed
echo Setup stopped. Review the last step above.
if defined INTERACTIVE (
    choice /C RC /N /M "[R] Retry  [C] Cancel "
    if errorlevel 2 exit /b %ERRORCODE%
    if errorlevel 1 goto check
)
exit /b %ERRORCODE%
