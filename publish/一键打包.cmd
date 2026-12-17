@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=%~dp0..\声屿工作台\runtime\python.exe"
set "MODE=--build"
if /i "%~1"=="--check" set "MODE=--check"
if not "%~1"=="" if not "%MODE%"=="--check" (
    echo 可选参数为 --check，仅检查清单，不创建压缩包。
    exit /b 2
)
if not exist "%PY%" (
    echo 未找到工作台自带的 Python。请确认 publish 与完整的声屿工作台位于同一目录。
    set "RC=1"
    goto finish
)
"%PY%" -B -u "%~dp0_tools\build.py" %MODE%
set "RC=%ERRORLEVEL%"
:finish
if "%MODE%"=="--build" pause
exit /b %RC%
