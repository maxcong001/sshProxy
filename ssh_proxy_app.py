#!/usr/bin/env python3
"""
SSH代理跳板程序 - Windows可执行程序
功能：作为本地SSH Server，将请求转发到远程SSH服务器
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import paramiko
import socket
import threading
import sys
import time
import select

# ========== SSH Server Interface ==========

class SSHProxyServer(paramiko.ServerInterface):
    """SSH Server认证和通道处理"""

    def __init__(self, local_username, local_password):
        self.local_username = local_username
        self.local_password = local_password
        self.event = threading.Event()
        self.channel = None

    def check_channel_request(self, kind, chanid):
        """检查通道请求"""
        if kind == 'session':
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_channel_pty_request(self, channel, term, width, height, pixel_width, pixel_height, modes):
        """处理PTY请求 - 返回True表示接受"""
        return True

    def check_channel_shell_request(self, channel):
        """处理shell请求 - 返回True表示接受"""
        self.channel = channel
        self.event.set()
        return True

    def check_channel_window_change_request(self, channel, width, height, pixel_width, pixel_height):
        """处理窗口大小变化请求"""
        return True

    def check_auth_password(self, username, password):
        """密码认证"""
        if username == self.local_username and password == self.local_password:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_auth_publickey(self, username, key):
        """公钥认证（禁用）"""
        return paramiko.AUTH_FAILED

    def get_allowed_auths(self, username):
        """允许的认证方式"""
        return 'password'

# ========== Proxy Session ==========

class ProxySession:
    """代理会话 - 桥接本地SSH会话和远程SSH会话"""

    def __init__(self, local_channel, remote_shell, log_callback):
        self.local_channel = local_channel
        self.remote_shell = remote_shell
        self.log_callback = log_callback
        self.active = True
        self.thread = None
        self.last_activity = time.time()

    def start(self):
        """启动双向转发"""
        self.thread = threading.Thread(target=self._forward_loop, daemon=True)
        self.thread.start()

    def _forward_loop(self):
        """双向数据转发主循环"""
        try:
            while self.active:
                # 检查数据可读性，超时1秒
                r, w, e = select.select(
                    [self.local_channel, self.remote_shell],
                    [], [],
                    1.0
                )

                # 本地 -> 远程
                if self.local_channel in r:
                    try:
                        data = self.local_channel.recv(4096)
                        if len(data) == 0:
                            self.log_callback("[SESSION] 本地连接关闭")
                            break
                        self.remote_shell.send(data)
                        self.last_activity = time.time()
                    except Exception as e:
                        self.log_callback(f"[SESSION] 本地读取错误: {e}")
                        break

                # 远程 -> 本地
                if self.remote_shell in r:
                    try:
                        data = self.remote_shell.recv(4096)
                        if len(data) == 0:
                            self.log_callback("[SESSION] 远程连接关闭")
                            break
                        self.local_channel.send(data)
                        self.last_activity = time.time()
                    except Exception as e:
                        self.log_callback(f"[SESSION] 远程读取错误: {e}")
                        break

                # 检查超时（60秒无活动则警告）
                if time.time() - self.last_activity > 60:
                    self.log_callback("[SESSION] 60秒无数据活动")

        except Exception as e:
            self.log_callback(f"[SESSION] 转发错误: {e}")

        finally:
            self.active = False
            self.close()

    def close(self):
        """关闭会话"""
        self.active = False
        try:
            if self.local_channel:
                self.local_channel.close()
        except:
            pass
        try:
            if self.remote_shell:
                self.remote_shell.close()
        except:
            pass

# ========== Main Application ==========

class SSHProxyApp:
    """主应用程序"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("SshProxy - Powered by MaxCong(https://github.com/maxcong001/sshProxy)")
        self.root.geometry("600x580")
        self.root.resizable(True, True)

        # 状态变量
        self.running = False
        self.remote_client = None
        self.keepalive_shell = None  # 专用于keepalive的shell
        self.local_server_socket = None
        self.server_thread = None
        self.client_threads = []
        self.active_sessions = []
        self.keepalive_thread = None  # keepalive线程

        # 生成测试用的host key
        self.host_key = paramiko.RSAKey.generate(2048)

        self.setup_ui()
        self.refresh_ips()

    def setup_ui(self):
        """构建GUI界面"""

        # 主容器
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ===== 远程SSH配置 =====
        remote_frame = ttk.LabelFrame(main_frame, text="远程SSH配置", padding="5")
        remote_frame.pack(fill=tk.X, pady=5)

        # 第一行：主机和端口
        row1 = ttk.Frame(remote_frame)
        row1.pack(fill=tk.X, pady=2)
        ttk.Label(row1, text="主机:").pack(side=tk.LEFT)
        self.remote_host = ttk.Entry(row1, width=30)
        self.remote_host.pack(side=tk.LEFT, padx=5)
        self.remote_host.insert(0, "")
        ttk.Label(row1, text="端口:").pack(side=tk.LEFT)
        self.remote_port = ttk.Entry(row1, width=10)
        self.remote_port.pack(side=tk.LEFT, padx=5)
        self.remote_port.insert(0, "22")

        # 第二行：账号和密码
        row2 = ttk.Frame(remote_frame)
        row2.pack(fill=tk.X, pady=2)
        ttk.Label(row2, text="账号:").pack(side=tk.LEFT)
        self.remote_username = ttk.Entry(row2, width=20)
        self.remote_username.pack(side=tk.LEFT, padx=5)
        self.remote_username.insert(0, "")
        ttk.Label(row2, text="密码:").pack(side=tk.LEFT)
        self.remote_password = ttk.Entry(row2, width=20, show="*")
        self.remote_password.pack(side=tk.LEFT, padx=5)

        # 目标系统密码（可选，用于二次认证）
        row3 = ttk.Frame(remote_frame)
        row3.pack(fill=tk.X, pady=2)
        ttk.Label(row3, text="目标密码(可选):").pack(side=tk.LEFT)
        self.target_password = ttk.Entry(row3, width=20, show="*")
        self.target_password.pack(side=tk.LEFT, padx=5)
        ttk.Label(row3, text="(用于JMS等二次认证)").pack(side=tk.LEFT)

        # ===== 本地Server配置 =====
        local_frame = ttk.LabelFrame(main_frame, text="本地Server配置", padding="5")
        local_frame.pack(fill=tk.X, pady=5)

        row4 = ttk.Frame(local_frame)
        row4.pack(fill=tk.X, pady=2)
        ttk.Label(row4, text="监听IP:").pack(side=tk.LEFT)
        self.listen_ip = ttk.Combobox(row4, width=25)
        self.listen_ip.pack(side=tk.LEFT, padx=5)
        ttk.Button(row4, text="刷新", command=self.refresh_ips).pack(side=tk.LEFT)
        ttk.Label(row4, text="端口:").pack(side=tk.LEFT, padx=(20,0))
        self.listen_port = ttk.Entry(row4, width=10)
        self.listen_port.pack(side=tk.LEFT, padx=5)
        self.listen_port.insert(0, "2222")

        # ===== 本地认证配置 =====
        auth_frame = ttk.LabelFrame(main_frame, text="本地认证配置", padding="5")
        auth_frame.pack(fill=tk.X, pady=5)

        row5 = ttk.Frame(auth_frame)
        row5.pack(fill=tk.X, pady=2)
        ttk.Label(row5, text="本地账号:").pack(side=tk.LEFT)
        self.local_username = ttk.Entry(row5, width=20)
        self.local_username.pack(side=tk.LEFT, padx=5)
        self.local_username.insert(0, "proxy")
        ttk.Label(row5, text="本地密码:").pack(side=tk.LEFT)
        self.local_password = ttk.Entry(row5, width=20, show="*")
        self.local_password.pack(side=tk.LEFT, padx=5)
        self.local_password.insert(0, "proxy123")

        # ===== 状态显示 =====
        status_frame = ttk.LabelFrame(main_frame, text="状态", padding="5")
        status_frame.pack(fill=tk.X, pady=5)

        status_row = ttk.Frame(status_frame)
        status_row.pack(fill=tk.X)

        # 远程连接状态
        ttk.Label(status_row, text="远程连接:").pack(side=tk.LEFT)
        self.remote_status_label = ttk.Label(status_row, text="未连接", foreground="gray")
        self.remote_status_label.pack(side=tk.LEFT, padx=5)

        ttk.Label(status_row, text="本地Server:").pack(side=tk.LEFT, padx=(20,0))
        self.server_status_label = ttk.Label(status_row, text="已停止", foreground="gray")
        self.server_status_label.pack(side=tk.LEFT, padx=5)

        ttk.Label(status_row, text="客户端数:").pack(side=tk.LEFT, padx=(20,0))
        self.client_count_label = ttk.Label(status_row, text="0")
        self.client_count_label.pack(side=tk.LEFT, padx=5)

        # ===== 日志输出 =====
        log_frame = ttk.LabelFrame(main_frame, text="日志", padding="5")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.log_text = scrolledtext.ScrolledText(log_frame, height=8, state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # ===== 控制按钮 =====
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)

        self.start_btn = ttk.Button(btn_frame, text="启动服务", command=self.start_service)
        self.start_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = ttk.Button(btn_frame, text="停止服务", command=self.stop_service, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        ttk.Button(btn_frame, text="退出", command=self.quit_app).pack(side=tk.RIGHT, padx=5)

    def log(self, message):
        """添加日志"""
        timestamp = time.strftime("%H:%M:%S")
        full_message = f"[{timestamp}] {message}\n"
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, full_message)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def refresh_ips(self):
        """刷新可用IP列表"""
        ips = ['127.0.0.1', '0.0.0.0']  # 0.0.0.0表示监听所有接口
        try:
            hostname = socket.gethostname()
            for info in socket.getaddrinfo(hostname, None):
                ip = info[4][0]
                if ip not in ips and ':' not in ip:  # 排除IPv6和重复
                    if not ip.startswith('169.254'):  # 排除链路本地地址
                        ips.append(ip)
        except Exception as e:
            self.log(f"获取IP失败: {e}")

        self.listen_ip['values'] = ips
        self.listen_ip.set(ips[0])

    def start_service(self):
        """启动服务"""
        # 验证配置
        if not self.remote_host.get():
            messagebox.showerror("错误", "请填写远程主机地址")
            return
        if not self.remote_username.get():
            messagebox.showerror("错误", "请填写远程账号")
            return
        if not self.local_username.get():
            messagebox.showerror("错误", "请填写本地认证账号")
            return

        self.log("正在启动服务...")

        # 禁用配置输入
        self._set_inputs_state(tk.DISABLED)
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)

        # 启动服务线程
        self.service_thread = threading.Thread(target=self._run_service, daemon=True)
        self.service_thread.start()

    def _run_service(self):
        """服务运行主逻辑"""
        try:
            # 1. 连接远程SSH
            self.log("连接远程SSH服务器...")
            self.remote_client = paramiko.SSHClient()
            self.remote_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            remote_host = self.remote_host.get()
            remote_port = int(self.remote_port.get())
            username = self.remote_username.get()
            password = self.remote_password.get()

            self.remote_client.connect(
                hostname=remote_host,
                port=remote_port,
                username=username,
                password=password,
                timeout=30,
                look_for_keys=False,
                allow_agent=False
            )

            self.log("远程SSH连接成功!")
            self._update_status('remote', '已连接', 'green')

            # 创建keepalive shell会话
            self.keepalive_shell = self.remote_client.invoke_shell(
                term='vt100',
                width=80,
                height=24
            )
            self.keepalive_shell.settimeout(60)

            # 处理可能的二次认证（如JMS）
            target_pwd = self.target_password.get()
            if target_pwd:
                time.sleep(2)
                initial_output = self._read_remote_output(self.keepalive_shell, timeout=5)
                if "password" in initial_output.lower() or "密码" in initial_output:
                    self.log("[KEEPALIVE] 检测到二次认证，发送目标密码...")
                    self.keepalive_shell.send(target_pwd + '\n')
                    time.sleep(2)

            # 启动keepalive线程
            self.keepalive_thread = threading.Thread(target=self._keepalive_loop, daemon=True)
            self.keepalive_thread.start()
            self.log("[KEEPALIVE] 心跳线程已启动 (间隔10秒)")

            # 2. 启动本地SSH Server
            self.log("启动本地SSH Server...")
            listen_ip = self.listen_ip.get()
            listen_port = int(self.listen_port.get())

            self.local_server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.local_server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.local_server_socket.bind((listen_ip, listen_port))
            self.local_server_socket.listen(5)

            self.running = True
            self.log(f"本地SSH Server已启动: {listen_ip}:{listen_port}")
            self._update_status('server', '运行中', 'green')

            # 3. 处理客户端连接
            while self.running:
                try:
                    self.local_server_socket.settimeout(1)
                    try:
                        client_socket, client_addr = self.local_server_socket.accept()
                        self.log(f"收到客户端连接: {client_addr}")
                        # 处理客户端连接
                        t = threading.Thread(
                            target=self._handle_client,
                            args=(client_socket, client_addr),
                            daemon=True
                        )
                        t.start()
                        self.client_threads.append(t)
                    except socket.timeout:
                        continue
                except Exception as e:
                    if self.running:
                        self.log(f"Server错误: {e}")
                    break

        except Exception as e:
            self.log(f"服务启动失败: {e}")
            self._update_status('remote', '连接失败', 'red')
            self._update_status('server', '已停止', 'gray')
            self._set_inputs_state(tk.NORMAL)
            self.start_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)

    def _handle_client(self, client_socket, client_addr):
        """处理SSH客户端连接"""
        try:
            # 创建Transport
            transport = paramiko.Transport(client_socket)
            transport.add_server_key(self.host_key)

            # 创建ServerInterface
            server = SSHProxyServer(
                self.local_username.get(),
                self.local_password.get()
            )

            transport.start_server(server=server)

            # 等待认证和channel打开
            channel = transport.accept(30)
            if channel is None:
                self.log(f"客户端认证失败: {client_addr}")
                transport.close()
                return

            self.log(f"客户端认证成功: {client_addr}")

            # 等待shell请求（PTY和shell请求）
            if not server.event.wait(30):
                self.log(f"客户端未请求shell: {client_addr}")
                channel.close()
                transport.close()
                return

            # 使用server保存的channel
            channel = server.channel

            self.log(f"客户端shell请求成功: {client_addr}")

            # 发送连接提示给客户端
            channel.send("\r\nConnecting to remote server...\r\n")

            # 创建远程shell会话
            remote_shell = self.remote_client.invoke_shell(
                term='vt100',
                width=80,
                height=24
            )
            remote_shell.settimeout(60)

            # 处理可能的二次认证（如JMS）- 不转发密码提示给客户端
            target_pwd = self.target_password.get()
            if target_pwd:
                self.log(f"[{client_addr}] 等待远程shell响应...")
                time.sleep(2)
                # 读取但不转发（避免密码提示显示给用户）
                initial_output = self._read_remote_output(remote_shell, timeout=8)
                self.log(f"[{client_addr}] 远程响应: {initial_output[:200]}...")

                if "password" in initial_output.lower() or "密码" in initial_output or "Password" in initial_output:
                    self.log(f"[{client_addr}] 检测到二次认证，自动发送目标密码...")
                    remote_shell.send(target_pwd + '\n')
                    time.sleep(3)
                    # 读取认证后的输出，只转发欢迎信息和提示符（过滤掉密码相关内容）
                    auth_output = self._read_remote_output(remote_shell, timeout=5)
                    self.log(f"[{client_addr}] 认证后响应: {auth_output[:200]}...")
                    # 转发认证成功后的输出（去掉可能的密码提示残留）
                    clean_output = auth_output.replace(initial_output, "")
                    if clean_output:
                        channel.send(clean_output)
                else:
                    # 没有密码提示，正常转发
                    channel.send(initial_output)
            else:
                # 没有目标密码配置，等待一下然后开始转发
                time.sleep(2)
                initial_output = self._read_remote_output(remote_shell, timeout=3)
                if initial_output:
                    channel.send(initial_output)

            # 等待远程shell完全就绪
            time.sleep(1)

            # 更新客户端计数
            self._update_client_count(1)

            # 创建代理会话进行持续转发
            session = ProxySession(channel, remote_shell, self.log)
            session.start()
            self.active_sessions.append(session)

            # 等待会话结束
            while session.active:
                time.sleep(0.5)

            self._update_client_count(-1)
            self.log(f"客户端会话结束: {client_addr}")

        except Exception as e:
            self.log(f"处理客户端错误: {client_addr} - {e}")
        finally:
            try:
                client_socket.close()
            except:
                pass

    def _read_remote_output(self, shell, timeout=5):
        """读取远程shell输出"""
        output = ""
        start_time = time.time()
        while time.time() - start_time < timeout:
            if shell.recv_ready():
                chunk = shell.recv(4096).decode('utf-8', errors='ignore')
                output += chunk
            else:
                time.sleep(0.1)
        return output

    def _read_and_forward(self, remote_shell, client_channel, timeout=5):
        """读取远程shell输出并同时转发给客户端"""
        output = ""
        start_time = time.time()
        while time.time() - start_time < timeout:
            # 读取远程输出
            if remote_shell.recv_ready():
                chunk = remote_shell.recv(4096)
                output += chunk.decode('utf-8', errors='ignore')
                # 转发给客户端
                try:
                    client_channel.send(chunk)
                except:
                    pass
            else:
                time.sleep(0.1)
        return output

    def _keepalive_loop(self):
        """Keepalive循环 - 每5分钟发送实际命令防止空闲断开"""
        keepalive_interval = 300  # 5分钟间隔
        last_keepalive_time = time.time()

        while self.running and self.keepalive_shell:
            try:
                # 每秒检查一次是否需要发送keepalive
                time.sleep(1)

                if not self.running or not self.keepalive_shell:
                    break

                elapsed = int(time.time() - last_keepalive_time)

                # 每5分钟发送一个保持活跃的命令
                if elapsed >= keepalive_interval:
                    # 发送一个不影响用户操作的命令：空格+退格
                    # 这样不会在用户屏幕上留下痕迹
                    self.keepalive_shell.send(' \b')

                    # 清空输出缓冲区
                    if self.keepalive_shell.recv_ready():
                        self.keepalive_shell.recv(4096)

                    last_keepalive_time = time.time()
                    self.log(f"[KEEPALIVE] 心跳已发送，防止空闲断开")

            except Exception as e:
                if self.running:
                    self.log(f"[KEEPALIVE] 心跳发送失败: {e}")
                    # 尝试重新建立keepalive shell
                    try:
                        if self.remote_client:
                            transport = self.remote_client.get_transport()
                            if transport and transport.is_active():
                                self.keepalive_shell = self.remote_client.invoke_shell(
                                    term='vt100',
                                    width=80,
                                    height=24
                                )
                                self.keepalive_shell.settimeout(60)
                                # 处理二次认证
                                target_pwd = self.target_password.get()
                                if target_pwd:
                                    time.sleep(2)
                                    initial_output = self._read_remote_output(self.keepalive_shell, timeout=5)
                                    if "password" in initial_output.lower() or "密码" in initial_output:
                                        self.keepalive_shell.send(target_pwd + '\n')
                                        time.sleep(2)
                                self.log("[KEEPALIVE] Keepalive shell已重建")
                                last_keepalive_time = time.time()
                    except Exception as e2:
                        self.log(f"[KEEPALIVE] 重建失败: {e2}")
                        break

    def stop_service(self):
        """停止服务"""
        self.log("正在停止服务...")
        self.running = False

        # 关闭keepalive shell
        if self.keepalive_shell:
            try:
                self.keepalive_shell.close()
            except:
                pass
            self.keepalive_shell = None

        # 关闭所有会话
        for session in self.active_sessions:
            session.close()
        self.active_sessions.clear()

        # 关闭本地Server socket
        if self.local_server_socket:
            try:
                self.local_server_socket.close()
            except:
                pass
            self.local_server_socket = None

        # 关闭远程连接
        if self.remote_client:
            try:
                self.remote_client.close()
            except:
                pass
            self.remote_client = None

        # 更新状态
        self._update_status('remote', '未连接', 'gray')
        self._update_status('server', '已停止', 'gray')
        self._update_client_count(0)

        # 启用配置输入
        self._set_inputs_state(tk.NORMAL)
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)

        self.log("服务已停止")

    def _update_status(self, target, text, color):
        """更新状态显示"""
        if target == 'remote':
            self.remote_status_label.config(text=text, foreground=color)
        elif target == 'server':
            self.server_status_label.config(text=text, foreground=color)

    def _update_client_count(self, delta):
        """更新客户端计数"""
        current = int(self.client_count_label.text) if hasattr(self.client_count_label, 'text') else 0
        # 由于tkinter的限制，需要从label获取当前值
        try:
            current = int(self.client_count_label.cget('text'))
        except:
            current = 0
        new_count = max(0, current + delta)
        self.client_count_label.config(text=str(new_count))

    def _set_inputs_state(self, state):
        """设置输入框状态"""
        for widget in [self.remote_host, self.remote_port, self.remote_username,
                       self.remote_password, self.target_password, self.listen_ip,
                       self.listen_port, self.local_username, self.local_password]:
            widget.config(state=state)

    def quit_app(self):
        """退出程序"""
        if self.running:
            self.stop_service()
        self.root.quit()

    def run(self):
        """运行程序"""
        self.root.mainloop()

# ========== Main ==========

def main():
    try:
        app = SSHProxyApp()
        app.run()
    except Exception as e:
        print(f"程序错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()