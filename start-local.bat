@echo off
set DOWNLOAD_DIR=%~dp0downloads
set CONFIG_DIR=%~dp0config
set PORT=8797
if not exist "%DOWNLOAD_DIR%" mkdir "%DOWNLOAD_DIR%"
if not exist "%CONFIG_DIR%" mkdir "%CONFIG_DIR%"
python -m flask --app app.main:app run --host 127.0.0.1 --port 8797
