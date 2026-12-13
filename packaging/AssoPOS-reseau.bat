@echo off
rem Lance AssoPOS ouverte au reseau local (telephone / tablette sur le meme Wi-Fi).
cd /d "%~dp0"
AssoPOS.exe --lan
pause
