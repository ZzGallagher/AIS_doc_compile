@echo off
setlocal
set "TOOL_SCRIPT=%~dp0fill_tag_text.ps1"

if "%~1"=="" goto interactive

set "TOOL_INPUTS=%~1"
shift

:collect
if "%~1"=="" goto run_dropped
set "TOOL_INPUTS=%TOOL_INPUTS%;%~1"
shift
goto collect

:run_dropped
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%TOOL_SCRIPT%" -InputPath "%TOOL_INPUTS%" -PromptForTargetTag
goto finished

:interactive
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%TOOL_SCRIPT%" -PromptForTargetTag

:finished
set "TOOL_EXIT=%ERRORLEVEL%"
echo.
if not "%TOOL_EXIT%"=="0" (
    echo Tool failed with exit code %TOOL_EXIT%.
)
pause
exit /b %TOOL_EXIT%
