@echo off
rem 動画のフォルダをこのファイルの上にドラッグ＆ドロップすると、そのフォルダに reel\reel.mp4 ができる
chcp 65001 >nul
set /p TITLE=店名（なければそのまま Enter）: 
python "%~dp0reel.py" "%~1" --title "%TITLE%"
pause
