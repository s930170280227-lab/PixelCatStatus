@echo off
setlocal
cd /d "%~dp0"
if not exist "PixelCatStatus.ico" (
    echo ERROR: PixelCatStatus.ico must be placed next to build_exe.bat.
    pause
    exit /b 1
)
if not exist "library\" (
    echo ERROR: Copy the original library folder next to build_exe.bat.
    pause
    exit /b 1
)
if exist "dist\settings.json" goto backup_required
if exist "dist\status_images\" goto backup_required
if exist "%USERPROFILE%\anaconda3\Scripts\activate.bat" (
    call "%USERPROFILE%\anaconda3\Scripts\activate.bat" catstatus
) else (
    call conda activate catstatus
)
if errorlevel 1 (
    echo ERROR: Please install Anaconda and create the catstatus Python 3.11 environment.
    pause
    exit /b 1
)
python -m pip install -r requirements.txt "pyinstaller>=6,<7"
if errorlevel 1 (echo Dependency install failed & pause & exit /b 1)
python -m PyInstaller --noconfirm --clean PixelCatStatus.spec
if errorlevel 1 (echo EXE build failed & pause & exit /b 1)
echo.
echo Build complete. Run: dist\PixelCatStatus.exe
echo IMPORTANT: Keep the EXE and status_images folder together.
pause

goto :eof
:backup_required
echo ERROR: The existing dist folder may contain personal settings or images.
echo Move the previous EXE, settings.json and status_images to a safe backup location before rebuilding.
pause
exit /b 1
