@echo off
chcp 65001 >nul
rem LearnOpenGL 本地双语镜像 - 启动脚本
cd /d "%~dp0site"
echo.
echo   LearnOpenGL 双语镜像已启动: http://127.0.0.1:8001
echo   按 Ctrl+C 停止服务
echo.
rem 先起服务，1 秒后再打开浏览器
start "" /b python -c "import time, webbrowser; time.sleep(1); webbrowser.open('http://127.0.0.1:8001')"
python -m http.server 8001 --bind 127.0.0.1
