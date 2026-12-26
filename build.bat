@echo off
setlocal
cd /d "%~dp0"
set VERSION=1.0.0

echo === [1/4] Dong goi VeloGet Portable (.exe --onedir --windowed) ===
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
    src\main.py

if errorlevel 1 (
    echo [LOI] PyInstaller that bai!
    exit /b 1
)

echo === [2/4] Copy ffmpeg, ffprobe, aria2c vao dist\VeloGet\bin\ ===
if not exist dist\VeloGet\bin mkdir dist\VeloGet\bin
if exist bin\ffmpeg.exe copy /Y bin\ffmpeg.exe dist\VeloGet\bin\ >nul
if exist bin\ffprobe.exe copy /Y bin\ffprobe.exe dist\VeloGet\bin\ >nul
if exist bin\aria2c.exe copy /Y bin\aria2c.exe dist\VeloGet\bin\ >nul

if not exist dist\VeloGet\bin\ffmpeg.exe (
    for /f "delims=" %%F in ('powershell -NoProfile -Command "(Get-ChildItem \"$env:LOCALAPPDATA\Microsoft\WinGet\Packages\" -Filter ffmpeg.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1).FullName"') do (
        copy /Y "%%F" dist\VeloGet\bin\ffmpeg.exe >nul
    )
)
if not exist dist\VeloGet\bin\ffprobe.exe (
    for /f "delims=" %%F in ('powershell -NoProfile -Command "(Get-ChildItem \"$env:LOCALAPPDATA\Microsoft\WinGet\Packages\" -Filter ffprobe.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1).FullName"') do (
        copy /Y "%%F" dist\VeloGet\bin\ffprobe.exe >nul
    )
)
if not exist dist\VeloGet\bin\aria2c.exe (
    if exist "%WINDIR%\System32\aria2c.exe" copy /Y "%WINDIR%\System32\aria2c.exe" dist\VeloGet\bin\aria2c.exe >nul
)

echo === [3/4] Copy assets, extension (Chromium + Firefox) va README ===
xcopy /E /I /Y assets dist\VeloGet\assets >nul
xcopy /E /I /Y extension dist\VeloGet\extension >nul
xcopy /E /I /Y extension_firefox dist\VeloGet\extension_firefox >nul
copy /Y README.md dist\VeloGet\README.md >nul

echo === [4/4] Nen thanh release\VeloGet-Portable-v%VERSION%.zip ===
if not exist release mkdir release
if exist release\VeloGet-Portable-v%VERSION%.zip del /Q release\VeloGet-Portable-v%VERSION%.zip
powershell -NoProfile -Command "Compress-Archive -Path 'dist\VeloGet\*' -DestinationPath 'release\VeloGet-Portable-v%VERSION%.zip' -CompressionLevel Optimal"

if errorlevel 1 (
    echo [LOI] Nen file zip that bai!
    exit /b 1
)

echo.
echo === HOAN TAT! ===
echo App: dist\VeloGet\VeloGet.exe
echo Zip: release\VeloGet-Portable-v%VERSION%.zip
endlocal
