@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem Update the project and every Git repository directly under Plugins.
where git >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Git was not found in PATH.
    exit /b 1
)
if not exist "%~dp0.git" (
    echo [ERROR] The script directory is not a Git repository.
    exit /b 1
)

set "PULL_TOTAL=0"
set "PULL_FAILURES=0"
call :pull_repo "%~dp0."
for /d %%D in ("%~dp0Plugins\*") do (
    if exist "%%~fD\.git" call :pull_plugin "%%~fD"
)

echo.
echo Finished: %PULL_TOTAL% repositories checked, %PULL_FAILURES% failed.
if not "%PULL_FAILURES%"=="0" exit /b 1
exit /b 0

:pull_plugin
rem Submodules were already updated to the commits selected by their parent.
for /f "delims=" %%S in ('git -C "%~1" rev-parse --show-superproject-working-tree 2^>nul') do exit /b 0
call :pull_repo "%~1"
exit /b 0

:pull_repo
set /a PULL_TOTAL+=1 >nul
echo.
echo [PULL] "%~1"
rem Only fast-forward; preserve local changes and each repository's branch.
git -C "%~1" pull --ff-only --no-autostash --recurse-submodules=on-demand
if errorlevel 1 goto pull_failed
git -C "%~1" submodule update --init --recursive
if errorlevel 1 goto pull_failed
echo [OK] "%~1"
exit /b 0

:pull_failed
set /a PULL_FAILURES+=1 >nul
echo [FAILED] "%~1" - resolve the Git error above and run again.
exit /b 0
