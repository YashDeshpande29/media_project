@echo off
echo ========================================
echo  Media Review System - Setup
echo ========================================
echo.

REM Step 1: Create virtual environment
if not exist "venv" (
    echo [1/3] Creating virtual environment...
    python -m venv venv
    echo       Virtual environment created.
) else (
    echo [1/3] Virtual environment already exists. Skipping.
)
echo.

REM Step 2: Activate venv and install packages
echo [2/3] Installing required packages...
call venv\Scripts\activate.bat
pip install -r requirements.txt --quiet
echo       Packages installed.
echo.

REM Step 3: Create tables and seed database if empty
echo [3/3] Setting up database and seeding data...
python media_review.py --seed
echo.

echo ========================================
echo  Setup complete! You can now run:
echo.
echo    venv\Scripts\activate
echo    python media_review.py --help
echo ========================================
