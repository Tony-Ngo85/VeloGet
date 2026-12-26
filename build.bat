@echo off
setlocal
cd /d "%~dp0"
set VERSION=1.1.0

echo === [1/4] Dong goi VeloGet sieu nhe (--onedir --windowed, loai bo thu vien thua) ===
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

echo === [2/4] Copy tai nguyen nhe (assets, extension, README, aria2c) ===
if not exist dist\VeloGet\bin mkdir dist\VeloGet\bin
if exist bin\aria2c.exe (
    copy /Y bin\aria2c.exe dist\VeloGet\bin\aria2c.exe >nul
) else (
    if exist "%WINDIR%\System32\aria2c.exe" copy /Y "%WINDIR%\System32\aria2c.exe" dist\VeloGet\bin\aria2c.exe >nul
)
xcopy /E /I /Y assets dist\VeloGet\assets >nul
xcopy /E /I /Y extension dist\VeloGet\extension >nul
xcopy /E /I /Y extension_firefox dist\VeloGet\extension_firefox >nul
copy /Y README.md dist\VeloGet\README.md >nul

echo === [3/4] Tao thu muc release ===
if not exist release mkdir release

echo === [4/4] Dong goi bo cai VeloGet-Setup-v%VERSION%.exe bang Inno Setup ===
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
    echo.
    echo === HOAN TAT! ===
    echo Installer: release\VeloGet-Setup-v%VERSION%.exe
) else (
    echo [CANH BAO] Chua cai Inno Setup 6 - bo qua tao Setup.exe.
    if exist release\VeloGet-Light-v%VERSION%.zip del /Q release\VeloGet-Light-v%VERSION%.zip
    powershell -NoProfile -Command "Compress-Archive -Path 'dist\VeloGet\*' -DestinationPath 'release\VeloGet-Light-v%VERSION%.zip' -CompressionLevel Optimal"
    echo Zip nhe: release\VeloGet-Light-v%VERSION%.zip
)
endlocal
