@echo off
echo ========================================
echo SshProxy - Git初始化和推送脚本
echo ========================================

echo.
echo [1] 初始化Git仓库...
git init

echo.
echo [2] 添加所有文件...
git add .

echo.
echo [3] 创建初始提交...
git commit -m "Initial commit: SshProxy v1.0.0"

echo.
echo [4] 添加远程仓库...
git remote add origin https://github.com/maxcong001/sshProxy.git

echo.
echo [5] 推送到GitHub...
git branch -M main
git push -u origin main

echo.
echo [6] 创建版本tag触发自动编译...
git tag v1.0.0
git push origin v1.0.0

echo.
echo ========================================
echo 完成!
echo 请到GitHub Actions页面查看编译进度
echo 编译完成后在Releases页面下载可执行文件
echo ========================================
echo.

pause