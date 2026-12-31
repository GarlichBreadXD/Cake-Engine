@echo off
cd /d "%~dp0"
if not exist main.py (
    echo Put this file in the same folder as main.py, then run it again.
    pause
    exit /b 1
)
set "CAKE_DIR=%CD%"
set "CAKE_PY="
for /f "delims=" %%P in ('python -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"') do set "CAKE_PY=%%P"
if not defined CAKE_PY (
    echo Could not find Python.
    pause
    exit /b 1
)
powershell -NoProfile -Command "$q=[char]34; $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Cake Engine.lnk')); $s.TargetPath=$env:CAKE_PY; $s.Arguments=$q+(Join-Path $env:CAKE_DIR 'main.py')+$q; $s.WorkingDirectory=$env:CAKE_DIR; $s.Save()"
if errorlevel 1 (echo Something went wrong.) else (echo Done! Look for Cake Engine on your desktop.)
pause
