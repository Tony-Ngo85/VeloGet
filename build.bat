@echo off
setlocal
cd /d "%~dp0"
set VERSION=1.3.4

echo === [1/4] Dong goi VeloGet All-in-One (--onedir --windowed, loai bo thu vien thua) ===
if not exist assets\icon.ico (
    set ICON_ARG=
) else (
    set ICON_ARG=--icon=assets\icon.ico
)

pyinstaller --noconfirm --clean --onedir --windowed ^
    --name VeloGet ^
    %ICON_ARG% ^
    --paths src ^
    --add-data "assets;assets" ^
    --collect-all customtkinter ^
    --collect-all pystray ^
    --exclude-module pygame ^
    --exclude-module numpy ^
    --exclude-module scipy ^
    --exclude-module matplotlib ^
    --exclude-module pandas ^
    --exclude-module cv2 ^
    --exclude-module IPython ^
    --exclude-module jupyter ^
    --exclude-module pytest ^
    --exclude-module unittest ^
    src\main.py

if errorlevel 1 (
    echo [LOI] PyInstaller that bai!
    exit /b 1
)

echo === [2/4] Tich hop day du bin\ (ffmpeg-essentials, ffprobe, aria2c, deno) ===
if not exist dist\VeloGet\bin mkdir dist\VeloGet\bin
if exist bin\ffmpeg.exe copy /Y bin\ffmpeg.exe dist\VeloGet\bin\ffmpeg.exe >nul
if exist bin\ffprobe.exe copy /Y bin\ffprobe.exe dist\VeloGet\bin\ffprobe.exe >nul
if exist bin\aria2c.exe copy /Y bin\aria2c.exe dist\VeloGet\bin\aria2c.exe >nul
if exist bin\deno.exe copy /Y bin\deno.exe dist\VeloGet\bin\deno.exe >nul

xcopy /E /I /Y assets dist\VeloGet\assets >nul
xcopy /E /I /Y extension dist\VeloGet\extension >nul
xcopy /E /I /Y extension_firefox dist\VeloGet\extension_firefox >nul
copy /Y README.md dist\VeloGet\README.md >nul

echo === [3/4] Tao thu muc release ===
if not exist release mkdir release

echo === [4/4] Dong goi bo cai VeloGet-Setup-v%VERSION%.exe + SHA256 ===
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do set "ISCC=%%I"
)

if defined ISCC (
    "%ISCC%" installer\VeloGet.iss
    if errorlevel 1 (
        echo [LOI] Inno Setup that bai!
        exit /b 1
    )
    powershell -NoProfile -Command "$h = (Get-FileHash 'release\VeloGet-Setup-v%VERSION%.exe' -Algorithm SHA256).Hash.ToLower(); Set-Content -Path 'release\VeloGet-Setup-v%VERSION%.exe.sha256' -Value ($h + '  VeloGet-Setup-v%VERSION%.exe') -NoNewline"
    if exist release\veloget-firefox-extension-v%VERSION%.zip del /Q release\veloget-firefox-extension-v%VERSION%.zip
    python -c "import zipfile; from pathlib import Path; src=Path('extension_firefox'); dst=Path('release/veloget-firefox-extension-v%VERSION%.zip'); zf=zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED); [zf.write(p, p.relative_to(src).as_posix()) for p in sorted(src.rglob('*')) if p.is_file() and p.suffix.lower() != '.xpi']; zf.close()"
    echo.
    echo === HOAN TAT! ===
    echo Installer: release\VeloGet-Setup-v%VERSION%.exe
    echo Checksum : release\VeloGet-Setup-v%VERSION%.exe.sha256
    echo Firefox  : release\veloget-firefox-extension-v%VERSION%.zip
) else (
    echo [LOI] Chua cai Inno Setup 6!
    exit /b 1
)
endlocal
