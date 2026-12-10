@echo off
cd /d "%~dp0"
call conda activate catstatus
python -m pip install -r requirements.txt
python app.py
