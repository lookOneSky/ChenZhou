@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Reuse engine/toolchain discovery, packaging logs and failure handling.
rem DebugGame keeps game code debuggable; ASTC remains the default flavor.
rem Examples: PackAndroidDebug.bat ETC2 --dry-run
rem           PackAndroidDebug.bat --collect-logs
call "%~dp0PakAndroid.bat" debug %*
exit /b %errorlevel%
