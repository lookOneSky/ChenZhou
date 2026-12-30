"""Serve the published dashboard without requiring Node.js on the display PC."""

import argparse
import functools
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def powershell(script):
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise OSError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def listener_pids(port):
    # 仅匹配目标 TCP 监听端口，不按 node/python 进程名清理。
    if sys.platform == "win32":
        output = powershell(
            "$ErrorActionPreference = 'Stop'; "
            "@(Get-NetTCPConnection -State Listen -ErrorAction Stop | "
            f"Where-Object {{ $_.LocalPort -eq {port} }} | "
            "Select-Object -ExpandProperty OwningProcess -Unique) | ConvertTo-Json -Compress"
        )
        result = json.loads(output) if output else []
        return {result} if isinstance(result, int) else set(result)
    utility = shutil.which("lsof")
    if not utility:
        raise OSError("释放监听端口需要 lsof；Windows 使用内置 PowerShell")
    result = subprocess.run(
        [utility, "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
        capture_output=True,
        text=True,
    )
    if result.returncode not in (0, 1):
        raise OSError(result.stderr.strip())
    return {int(value) for value in result.stdout.split()}


def release_port(port):
    processes = listener_pids(port)
    for process_id in processes:
        if process_id <= 4 or process_id in (os.getpid(), os.getppid()):
            raise OSError(f"无法自动关闭端口 {port} 的受保护进程 PID {process_id}")
    for process_id in processes:
        if sys.platform == "win32":
            # 停止前再次确认该 PID 仍在监听，避免关闭已退出后被复用的 PID。
            powershell(
                "$ErrorActionPreference = 'Stop'; "
                "$pListener = Get-NetTCPConnection -State Listen -ErrorAction Stop | "
                f"Where-Object {{ $_.LocalPort -eq {port} -and $_.OwningProcess -eq {process_id} }}; "
                f"if ($pListener) {{ Stop-Process -Id {process_id} -Force -ErrorAction Stop }}"
            )
        else:
            try:
                os.kill(process_id, signal.SIGTERM)
            except ProcessLookupError:
                pass
        print(f"已关闭端口 {port} 的监听进程 PID {process_id}", flush=True)
    if processes:
        deadline = time.monotonic() + 5
        while listener_pids(port):
            if time.monotonic() >= deadline:
                raise OSError(f"端口 {port} 仍被占用，请关闭对应程序后重试")
            time.sleep(0.1)


def run_vite(root, mode, host, port):
    node = shutil.which("node")
    vite = root / "node_modules" / "vite" / "bin" / "vite.js"
    if not node or not vite.is_file():
        raise ValueError("缺少 Node.js 或 Vite 依赖，请先运行 npm ci")
    release_port(port)
    command = [node, str(vite)]
    if mode == "preview":
        command.append("preview")
    command.extend(["--host", host, "--port", str(port), "--strictPort"])
    process = subprocess.Popen(command, cwd=root)
    try:
        return process.wait()
    except KeyboardInterrupt:
        if process.poll() is None:
            process.terminate()
        return process.wait()


def main():
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="三江观澜 Vue 发布服务")
    parser.add_argument("--config", type=Path, default=root / "serve.json")
    parser.add_argument("--mode", choices=("published", "dev", "preview"), default="published")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--strictPort", action="store_true", help="所有模式始终使用严格固定端口")
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8-sig"))
        host = args.host if args.host is not None else config["host"]
        port = args.port if args.port is not None else config["port"]
        if not isinstance(host, str) or not host.strip():
            raise ValueError("host 必须是非空字符串")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("port 必须为 1–65535 的整数")
        output = root / "dist"
        if args.mode != "dev" and not (output / "index.html").is_file():
            raise ValueError("缺少 dist/index.html，请先运行 Build.bat")
        if args.mode != "published":
            return run_vite(root, args.mode, host, port)
        handler = functools.partial(SimpleHTTPRequestHandler, directory=str(output))
        release_port(port)
        server = ThreadingHTTPServer((host, port), handler)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"启动失败：{error}\n")
    address = f"[{host}]" if ":" in host else host
    if host == "0.0.0.0":
        address = "127.0.0.1"
    print(f"三江观澜：http://{address}:{port}/（Ctrl+C 停止）", flush=True)
    if host == "0.0.0.0":
        print(f"局域网访问：http://<本机 IP>:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
