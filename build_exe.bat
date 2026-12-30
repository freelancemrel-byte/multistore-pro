@echo off
cd /d %~dp0
python -m pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --onefile --windowed --name MultiStorePro app.py
echo.
echo EXE ready: dist\MultiStorePro.exe
pause
