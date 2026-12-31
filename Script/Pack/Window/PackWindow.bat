@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PACK_NO_PAUSE="
for %%A in (%*) do (
    if /I "%%~A"=="--nopause" set "PACK_NO_PAUSE=1"
    if /I "%%~A"=="-nopause" set "PACK_NO_PAUSE=1"
)
rem Follow the existing packers when finding a Windows Python or the engine's Python.
set "PACK_PYTHON="
set "PACK_PYTHON_ARGS="
set "PACK_ENGINE=%UE_ENGINE_ROOT%"
call :find_bundled_python
if defined PACK_PYTHON goto run
set "PACK_PYTHON_CHECK=import sys, winreg; print('ChenZhouPackPython' if sys.version_info >= (3, 9) else '')"
for /f "delims=" %%A in ('python.exe -c "%PACK_PYTHON_CHECK%" 2^>nul') do if "%%A"=="ChenZhouPackPython" set "PACK_PYTHON=python.exe"
if defined PACK_PYTHON goto run
for /f "delims=" %%A in ('py.exe -3 -c "%PACK_PYTHON_CHECK%" 2^>nul') do if "%%A"=="ChenZhouPackPython" set "PACK_PYTHON=py.exe"
if defined PACK_PYTHON (
    set "PACK_PYTHON_ARGS=-3"
    goto run
)
set "PACK_PROJECT=%~dp0..\..\..\ChenZhou.uproject"
for /f "usebackq delims=" %%E in (`^
    cd /d "%SystemRoot%\System32\WindowsPowerShell\v1.0" ^&^& ^
    .\powershell.exe -NoProfile -NonInteractive -Command ^
    "$id = (ConvertFrom-Json (Get-Content -LiteralPath $env:PACK_PROJECT -Encoding UTF8 -Raw)).EngineAssociation;" ^
    "(Get-ItemProperty -LiteralPath 'HKCU:\SOFTWARE\Epic Games\Unreal Engine\Builds' -Name $id -ErrorAction SilentlyContinue).$id;" ^
    "(Get-ItemProperty -LiteralPath ('HKLM:\SOFTWARE\EpicGames\Unreal Engine\' + $id) -Name InstalledDirectory -ErrorAction SilentlyContinue).InstalledDirectory" 2^>nul^
`) do (
    set "PACK_ENGINE=%%E"
    call :find_bundled_python
    if defined PACK_PYTHON goto run
)
echo Error: Python 3.9 or later was not found. Set UE_ENGINE_ROOT or install Python.
set "PACK_RESULT=1"
goto finish

:run
"%PACK_PYTHON%" %PACK_PYTHON_ARGS% "%~dp0pack_window.py" %*
set "PACK_RESULT=%errorlevel%"

:finish
if not "%PACK_RESULT%"=="0" (
    echo Windows packaging failed. Exit code: %PACK_RESULT%
    if not defined PACK_NO_PAUSE pause
)
exit /b %PACK_RESULT%

:find_bundled_python
if not defined PACK_ENGINE exit /b
set "PACK_BUNDLED_PYTHON=%PACK_ENGINE%\Engine\Binaries\ThirdParty\Python3\Win64\python.exe"
if not exist "%PACK_BUNDLED_PYTHON%" set "PACK_BUNDLED_PYTHON=%PACK_ENGINE%\Binaries\ThirdParty\Python3\Win64\python.exe"
if exist "%PACK_BUNDLED_PYTHON%" set "PACK_PYTHON=%PACK_BUNDLED_PYTHON%"
exit /b
