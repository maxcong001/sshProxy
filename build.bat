@echo off
echo ========================================
echo SSH代理跳板程序 - 打包脚本
echo ========================================

echo.
echo [1] 安装依赖...
pip install paramiko pyinstaller

echo.
echo [2] 打包程序...
pyinstaller --onefile --windowed --name "SshProxy" ssh_proxy_app.py

echo.
echo ========================================
echo 打包完成!
echo 可执行文件位于: dist\SshProxy.exe
echo ========================================
echo.

pause