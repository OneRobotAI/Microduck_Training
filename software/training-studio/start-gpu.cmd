@echo off
setlocal
where wsl.exe >nul 2>&1
if errorlevel 1 (
    echo Install WSL2 with Ubuntu first. See docs/local-smoke.md.
    goto fail
)
wsl.exe --cd "%~dp0." --exec bash ./start-gpu.sh
if not errorlevel 1 exit /b 0
echo Check the default distribution with wsl -l -v and read docs/local-smoke.md.
:fail
pause
exit /b 1
