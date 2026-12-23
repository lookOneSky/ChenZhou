@echo off
rem Generate first so the game always uses the current settings.json.
call "%~dp0Generate.bat" --launch %*
exit /b %errorlevel%
