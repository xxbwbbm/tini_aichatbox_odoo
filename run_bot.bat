@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Chua cai Python. Tai tai https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^)
    pause
    exit /b 1
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Da tao file .env - hay dien TOKEN va API KEY roi luu lai, sau do chay lai file nay.
    notepad ".env"
    pause
    exit /b 0
)

echo Dang cai thu vien can thiet...
python -m pip install -q -r requirements.txt

echo.
echo Bot dang chay. Dong cua so nay = tat bot.
echo.
python bot\bot.py
pause
