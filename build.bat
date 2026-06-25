@echo off
setlocal

:: EchoAI build script
:: Produces a standalone Windows application in dist\EchoAI\

cd /d "%~dp0"

echo [1/3] Checking PyInstaller...
.venv\Scripts\python.exe -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo Installing PyInstaller...
    .venv\Scripts\pip.exe install pyinstaller
)

echo [2/3] Running PyInstaller...
.venv\Scripts\pyinstaller.exe echoai.spec --noconfirm

if errorlevel 1 (
    echo.
    echo BUILD FAILED. Check the output above for errors.
    pause
    exit /b 1
)

echo [3/3] Build complete.
echo.
echo Output: %~dp0dist\EchoAI\EchoAI.exe
echo.
echo To distribute: zip the entire dist\EchoAI\ folder and send it.
echo The recipient does NOT need Python, Qt, or any other software installed.
echo.
echo NOTE: Model weight files (.pt) are NOT included in the build.
echo       To enable real AI analysis, copy the weight files and configure
echo       their paths in the Settings dialog after launching EchoAI.exe.
echo.
pause
