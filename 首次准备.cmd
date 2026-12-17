@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PY=声屿工作台\runtime\python.exe"
if exist "%PY%" goto run
set "VM_BOOT_OFFICIAL="
for %%A in (%*) do if /i "%%~A"=="--official" set "VM_BOOT_OFFICIAL=1"
for %%A in (%*) do if /i "%%~A"=="--check" (
    echo 缺少运行环境，无法离线检查。请先运行「首次准备.cmd」，或使用已安装的 Python 单独检查模型。
    set "RC=1"
    goto finish
)
set "PY=.setup-cache\bootstrap\python\python.exe"
echo 正在准备首次运行所需的 Python…
powershell.exe -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue';" ^
  "$p=(Get-Content -Raw -LiteralPath 'scripts\windows-runtime.json' | ConvertFrom-Json).python;" ^
  "$file=Join-Path '.setup-cache' ($p.url.Split('/')[-1]);" ^
  "New-Item -ItemType Directory -Force -Path '.setup-cache\bootstrap' | Out-Null;" ^
  "function Test-PythonArchive { if (!(Test-Path -LiteralPath $file -PathType Leaf) -or (Get-Item -LiteralPath $file).Length -ne $p.size) { return $false };" ^
  "  $h=[Security.Cryptography.SHA256]::Create(); try { return [BitConverter]::ToString($h.ComputeHash([IO.File]::ReadAllBytes($file))).Replace('-','') -eq $p.sha256 } finally { $h.Dispose() } };" ^
  "$urls=@($p.url);" ^
  "if (!$env:VM_BOOT_OFFICIAL) { $cfg=Get-Content -Raw -Encoding UTF8 -LiteralPath 'scripts\download-sources.json' | ConvertFrom-Json;" ^
  "  if ($cfg.enabled -isnot [bool]) { throw 'Invalid enabled value in download-sources.json' };" ^
  "  if ($cfg.enabled -and $cfg.github) { $urls=@(($cfg.github.TrimEnd('/')+'/'+$p.url),$p.url) } };" ^
  "foreach ($url in $urls) { if (Test-PythonArchive) { break }; try {" ^
  "  $uri=[uri]$url; if ($uri.Scheme -ne 'https' -or !$uri.Host -or $uri.UserInfo -or $uri.Query -or $uri.Fragment) { throw 'Invalid HTTPS source' };" ^
  "  Write-Host ('Python - '+$uri.Host); Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $file -TimeoutSec 90;" ^
  "  if (!(Test-PythonArchive)) { throw 'Python SHA-256 mismatch' }" ^
  "} catch { Write-Warning $_.Exception.Message } };" ^
  "if (!(Test-PythonArchive)) { throw 'No valid Python archive' };" ^
  "tar.exe -xf $file -C '.setup-cache\bootstrap'; exit $LASTEXITCODE"
if errorlevel 1 goto error
:run
"%PY%" -X utf8 -B scripts\setup.py %*
if errorlevel 1 goto error
if "%~1"=="" echo 完成。双击「声屿工作台\启动声屿.exe」即可使用。
set "RC=0"
goto finish
:error
echo 准备失败。请检查网络和磁盘空间，或使用 python scripts\setup.py 重试。
set "RC=1"
:finish
popd
if "%~1"=="" pause
exit /b %RC%
