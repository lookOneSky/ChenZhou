@echo off
setlocal
rem Prefer Unreal's bundled Python; the helper resolves the project engine.
set "PACK_ENGINE=%UE_ENGINE_ROOT%"
if not defined PACK_ENGINE for /f "tokens=2,*" %%A in ('reg query "HKLM\SOFTWARE\EpicGames\Unreal Engine\5.4" /v InstalledDirectory 2^>nul') do set "PACK_ENGINE=%%B"
if defined PACK_ENGINE if exist "%PACK_ENGINE%\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" goto unreal_python
if defined PACK_ENGINE if exist "%PACK_ENGINE%\Binaries\ThirdParty\Python3\Win64\python.exe" goto engine_python
where py >nul 2>nul
if not errorlevel 1 goto python_launcher
where python >nul 2>nul
if not errorlevel 1 goto system_python
echo Error: Python 3 was not found. Install Python 3 or restore Unreal's Python runtime.
exit /b 1

:unreal_python
"%PACK_ENGINE%\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" "%~dp0pack_android.py" %*
exit /b %errorlevel%

:engine_python
"%PACK_ENGINE%\Binaries\ThirdParty\Python3\Win64\python.exe" "%~dp0pack_android.py" %*
exit /b %errorlevel%

:python_launcher
py -3 "%~dp0pack_android.py" %*
exit /b %errorlevel%

:system_python
python "%~dp0pack_android.py" %*
exit /b %errorlevel%
