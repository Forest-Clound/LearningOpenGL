@echo off
rem LearnOpenGL 本地双语镜像 - 启动脚本
cd /d "%~dp0site"
echo.
echo   LearnOpenGL 双语镜像已启动: http://127.0.0.1:8000
echo   按 Ctrl+C 停止服务
echo.
start "" http://127.0.0.1:8000
python -m http.server 8000
