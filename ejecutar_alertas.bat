@echo off
REM Ejecuta las alertas de trading y guarda un registro
cd /d "%~dp0"
set "UV=uv"
if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
echo ==== %date% %time% ==== >> alertas_log.txt
"%UV%" run alertas.py >> alertas_log.txt 2>&1
