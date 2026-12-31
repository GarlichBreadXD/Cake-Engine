@echo off
cd /d "%~dp0"
if not exist cake.ico (
    echo Put cake.ico in the same folder as this file.
    pause
    exit /b 1
)
set "CAKE_ICO=%CD%\cake.ico"
powershell -NoProfile -Command "$p=Join-Path ([Environment]::GetFolderPath('Desktop')) 'Cake Engine.lnk'; if(-not (Test-Path $p)){exit 1}; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($p); $s.IconLocation=$env:CAKE_ICO+',0'; $s.Save()"
if errorlevel 1 (echo Could not change the icon. Is the Cake Engine shortcut on your desktop?) else (echo Done! Enjoy your cake.)
pause
