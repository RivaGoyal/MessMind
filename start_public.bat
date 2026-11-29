@echo off
REM Double-click to open MessMind from any phone (needs cloudflared - see start_public.py)
cd /d "%~dp0"
python start_public.py
pause
