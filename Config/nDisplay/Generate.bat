@echo off
setlocal
rem Prefer the Python runtime included with the registered Unreal Engine 5.4.
set "NDISPLAY_ENGINE="
for /f "tokens=2,*" %%A in ('reg query "HKLM\SOFTWARE\EpicGames\Unreal Engine\5.4" /v InstalledDirectory 2^>nul') do set "NDISPLAY_ENGINE=%%B"
if defined NDISPLAY_ENGINE if exist "%NDISPLAY_ENGINE%\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" goto unreal_python
where py >nul 2>nul
if not errorlevel 1 goto python_launcher
where python >nul 2>nul
if not errorlevel 1 goto system_python
echo Error: Python 3 was not found. Install Python 3 or restore the UE 5.4 Python runtime.
set "NDISPLAY_RESULT=1"
goto finish

:unreal_python
"%NDISPLAY_ENGINE%\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" "%~dp0generate_config.py" %*
set "NDISPLAY_RESULT=%errorlevel%"
goto finish

:python_launcher
py -3 "%~dp0generate_config.py" %*
set "NDISPLAY_RESULT=%errorlevel%"
goto finish

:system_python
python "%~dp0generate_config.py" %*
set "NDISPLAY_RESULT=%errorlevel%"

:finish
if not "%NDISPLAY_RESULT%"=="0" pause
exit /b %NDISPLAY_RESULT%
