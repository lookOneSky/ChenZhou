@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Reuse the packaging entry's registered-engine Python discovery.
call "%~dp0PackDedicatedServer.bat" --verify %*
exit /b %errorlevel%
