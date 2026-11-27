@echo off
setlocal

title Package Course Records

cd /d "%~dp0"

echo ========================================
echo            Package Course Records
echo ========================================
echo.

python --version >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found.
    echo Please install Python 3.10 or later and add it to PATH.
    echo https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

echo [1/4] Check Python environment...
python --version
echo.

if not exist "teacher_attendance.py" (
    echo [ERROR] teacher_attendance.py was not found in this folder.
    echo Please put this bat file and the Python source file in the same folder.
    echo.
    pause
    exit /b 1
)

echo [2/4] Check dependencies...
python -m pip show pyinstaller >nul 2>nul
if errorlevel 1 (
    echo Installing PyInstaller...
    python -m pip install --upgrade pip
    python -m pip install pyinstaller
    if errorlevel 1 (
        echo [ERROR] Failed to install PyInstaller. Please check your network.
        pause
        exit /b 1
    )
) else (
    echo PyInstaller is already installed.
)
python -m pip show openpyxl >nul 2>nul
if errorlevel 1 (
    echo Installing openpyxl for Excel export...
    python -m pip install openpyxl
    if errorlevel 1 (
        echo [ERROR] Failed to install openpyxl. Please check your network.
        pause
        exit /b 1
    )
)
echo.

echo [3/4] Building Course Records.exe...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "CourseRecords" --distpath "dist" --workpath "build" --specpath "." "teacher_attendance.py"

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed. Please save the error message above.
    pause
    exit /b 1
)

echo.
echo [4/4] Build finished.
echo.
echo Output: %~dp0dist\CourseRecords.exe
echo.
echo Put the exe in a separate folder before running it.
echo The data file will be created next to the exe.
echo.

explorer "%~dp0dist"

pause
endlocal
