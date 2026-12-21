@echo off
setlocal
pushd "%~dp0" || goto fail
where ssh.exe >nul 2>&1
if errorlevel 1 (
    echo Please install the Windows OpenSSH Client.
    goto fail
)
set "PY=py -3.12"
py -3.12 -V >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info[:2] != (3,12))"
if errorlevel 1 (
    echo Please install Python 3.12 for Windows.
    goto fail
)
%PY% run.py --demo --open-ssh
if errorlevel 1 goto fail
popd
exit /b 0
:fail
pause
exit /b 1
