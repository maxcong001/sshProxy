# SshProxy - SSH代理跳板程序

一个跨平台的SSH代理跳板程序，作为本地SSH Server，将请求转发到远程SSH服务器。

## 功能特性

- 🖥️ **本地SSH Server**: 监听本地端口，接受SSH客户端连接
- 🔀 **请求转发**: 将SSH请求转发到远程SSH服务器
- 🔐 **二次认证**: 自动处理JMS等堡垒机的二次认证
- 💓 **Keepalive**: 自动心跳防止空闲断开（每5分钟）
- 🎨 **GUI界面**: 使用tkinter构建的简洁界面
- 📦 **跨平台**: 支持 Windows、Linux、macOS

## 快速开始

### 直接运行（需要Python环境）

```bash
pip install paramiko
python ssh_proxy_app.py
```

### 使用预编译版本

从 [Releases](https://github.com/maxcong001/sshProxy/releases) 页面下载对应平台的可执行文件。

### 配置说明

1. **远程SSH配置**
   - 主机: 远程SSH服务器地址
   - 端口: SSH端口（默认22）
   - 账号: SSH用户名
   - 密码: SSH密码
   - 目标密码(可选): 用于JMS等二次认证

2. **本地Server配置**
   - 监听IP: 本地监听地址（可选127.0.0.1或0.0.0.0）
   - 监听端口: 本地SSH端口（默认2222）

3. **本地认证配置**
   - 本地账号: 客户端连接时使用的账号
   - 本地密码: 客户端连接时使用的密码

### 使用方法

```bash
# 连接到代理
ssh proxy@127.0.0.1 -p 2222

# 输入本地密码后，将自动连接到远程服务器
```

## 编译说明

### 本地编译（Windows）

```bash
pip install paramiko pyinstaller
pyinstaller --onefile --windowed --name "SshProxy" ssh_proxy_app.py
```

### 本地编译（Linux/macOS）

```bash
pip install paramiko pyinstaller
pyinstaller --onefile --name "SshProxy" ssh_proxy_app.py
```

### 自动编译（GitHub Actions）

1. 推送代码到GitHub
2. 创建tag触发编译: `git tag v1.0.0 && git push origin v1.0.0`
3. 或在GitHub Actions页面手动触发workflow

编译完成后，可执行文件会在Releases页面发布。

## 目录结构

```
SshProxy/
├── ssh_proxy_app.py      # 主程序
├── requirements.txt      # Python依赖
├── build.bat             # Windows编译脚本
├── .github/
│   └── workflows/
│       └── build.yml     # GitHub Actions编译配置
└── README.md             # 说明文档
```

## 技术栈

- **GUI**: tkinter
- **SSH**: paramiko
- **编译**: PyInstaller
- **CI/CD**: GitHub Actions

## 许可证

MIT License