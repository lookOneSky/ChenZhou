@echo off
setlocal
cd /d "%~dp0"
call npm ci --no-audit --no-fund
if errorlevel 1 exit /b 1
call npm run build
exit /b %errorlevel%
