@echo off
setlocal DisableDelayedExpansion
set "ELECTRON_RUN_AS_NODE="
start "" /D "%~dp0." "%~dp0Liquidation Studio.exe" %*
exit /b %errorlevel%
