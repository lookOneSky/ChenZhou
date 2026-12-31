@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Build DebugGame APK only; reuse matching external OBB data on the device.
rem An existing data-inside-APK install needs external OBB deployment first.
rem Examples: PackAnroidDebugApkOnly.bat ETC2 --dry-run
rem           PackAnroidDebugApkOnly.bat --collect-logs
call "%~dp0PakAndroid.bat" debug %* --apk-only
exit /b %errorlevel%
