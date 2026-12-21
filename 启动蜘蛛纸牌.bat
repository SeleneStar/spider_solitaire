@echo off
cd /d "%~dp0"
python spider_solitaire.py
if errorlevel 1 pause
