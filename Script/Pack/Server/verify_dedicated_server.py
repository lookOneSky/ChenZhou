"""检查专服部署体积，并后台启动本批服务器验证地图、UDP 和 HTTP 状态。"""

import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid


def positive_number(value, name):
    """拒绝无效的上限，避免配置错误绕过体积或超时检查。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise RuntimeError(name + " 必须为正数。")
    return value


def inspect_package(archive, settings):
    """检查实际部署目录，PDB 和验证日志不能混入运行包。"""
    server = archive / "WindowsServer"
    if not server.is_dir():
        raise RuntimeError("部署目录不存在：" + str(server))
    files = [path for path in server.rglob("*") if path.is_file()]
    if any(path.is_symlink() for path in server.rglob("*")):
        raise RuntimeError("部署目录包含符号链接，无法可靠统计包体。")
    symbols = [path for path in files if path.suffix.casefold() == ".pdb"]
    if symbols:
        raise RuntimeError("调试符号尚未分离：" + str(symbols[0]))
    executables = list((server / "ChenZhou/Binaries/Win64").rglob("ChenZhouServer*.exe"))
    if len(executables) != 1 or executables[0].stat().st_size == 0:
        raise RuntimeError("归档必须包含一个非空的 ChenZhouServer 可执行文件。")
    paks = server / "ChenZhou/Content/Paks"
    containers = list(paks.glob("*.pak")) + list(paks.glob("*.utoc")) + list(paks.glob("*.ucas"))
    if any(not list(paks.glob(pattern)) for pattern in ("*.pak", "*.utoc", "*.ucas")):
        raise RuntimeError("归档缺少 Pak / IoStore 内容容器：" + str(paks))
    if any(path.stat().st_size == 0 for path in containers):
        raise RuntimeError("归档包含空的 Pak / IoStore 内容容器。")
    for toc in paks.glob("*.utoc"):
        if not toc.with_suffix(".ucas").is_file():
            raise RuntimeError("IoStore 缺少数据文件：" + str(toc.with_suffix(".ucas")))
    limit = positive_number(settings.get("max_package_mib", 2048), "max_package_mib")
    size = sum(path.stat().st_size for path in files)
    if size > limit * 1024 ** 2:
        raise RuntimeError("部署包 %.2f MiB 超过上限 %.2f MiB。" % (size / 1024 ** 2, limit))
    return executables[0], {"runtime_bytes": size, "max_package_mib": limit, "file_count": len(files)}


def socket_owned(protocol, port, pid):
    """用系统套接字表核验监听者，避免将其他服务器误当成本次实例。"""
    result = subprocess.run(["netstat.exe", "-ano", "-p", protocol], capture_output=True,
                            text=True, errors="replace", timeout=10,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError("无法读取系统套接字表：" + result.stderr.strip())
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) < 4 or fields[0].casefold() != protocol.casefold():
            continue
        if fields[-1] != str(pid) or fields[1].rsplit(":", 1)[-1] != str(port):
            continue
        # TCP 的对端端口为零时才是监听套接字，避免误认出站连接。
        if protocol.casefold() == "tcp" and fields[2].rsplit(":", 1)[-1] != "0":
            continue
        return True
    return False


def read_status(endpoint_path, process, started_ns, opener):
    """只读取本次进程写出的端点，并确认 HTTP 端口的进程归属。"""
    if not endpoint_path.is_file() or endpoint_path.stat().st_mtime_ns < started_ns:
        return None
    endpoint = json.loads(endpoint_path.read_text(encoding="utf-8-sig"))
    port = endpoint.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise RuntimeError("DSHttpServer.json 中的 HTTP 端口无效。")
    if endpoint.get("path") != "/status" or endpoint.get("method") != "GET":
        raise RuntimeError("服务器端点不是 GET /status。")
    if not socket_owned("TCP", port, process.pid):
        return None
    # 固定回环地址，不访问端点文件可能提供的外部 URL，也不使用系统代理。
    with opener.open("http://127.0.0.1:%d/status" % port, timeout=2) as response:
        status = json.loads(response.read(1024 * 1024).decode("utf-8-sig"))
    if (not isinstance(status, dict) or type(status.get("userCount")) is not int
            or not isinstance(status.get("users"), list)
            or status["userCount"] != len(status["users"])
            or not isinstance(status.get("serverTime"), str)
            or status.get("activitySource") != "lastReceivedPacket"):
        raise RuntimeError("GET /status 返回的数据不符合专服接口格式。")
    return {"port": port, "status": status}


def find_map_evidence(log_path, project_dir, expected_map, pid, started_ns):
    """Shipping 可用插件业务日志确认地图，文件名中的 PID 保证实例归属。"""
    content = log_path.read_text(encoding="utf-8-sig", errors="replace") if log_path.is_file() else ""
    fatal = re.search(r"Fatal error:|Assertion failed:|Unhandled Exception", content, re.IGNORECASE)
    if fatal:
        raise RuntimeError("服务器日志出现致命错误：" + fatal.group(0))
    if any(re.search(re.escape(expected_map) + r"(?:[.\s?]|$)", line)
           and "Bringing World" in line and "up for play" in line
           for line in content.splitlines()):
        return str(log_path)
    map_name = expected_map.rsplit("/", 1)[-1]
    for path in project_dir.glob("Server_*_%d_*.txt" % pid):
        if path.stat().st_mtime_ns < started_ns:
            continue
        content = path.read_text(encoding="utf-8-sig", errors="replace")
        if any(("[地图初始化]" in line or "[监听就绪]" in line)
               and re.search(r"地图=" + re.escape(map_name) + r"(?:[，,\s]|$)", line)
               for line in content.splitlines()):
            return str(path)
    return None


def stop_verification_process(process):
    """清理失败也返回错误，由调用方保证验证报告仍可落盘。"""
    if process.poll() is not None:
        return None
    errors = []
    try:
        result = subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                                capture_output=True, text=True, errors="replace", timeout=15,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            errors.append(result.stderr.strip() or result.stdout.strip())
    except (OSError, subprocess.SubprocessError) as error:
        errors.append(str(error))
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
            process.wait(timeout=5)
        except (OSError, subprocess.SubprocessError) as error:
            errors.append(str(error))
    except (OSError, subprocess.SubprocessError) as error:
        errors.append(str(error))
    if process.poll() is None:
        return "无法停止验证创建的服务器 PID=%d：%s" % (process.pid, "; ".join(errors))
    return None


def verify_package(archive, settings):
    """验证后只结束本函数创建的服务器，成功和失败均保存报告。"""
    archive = Path(archive).expanduser().resolve()
    if archive.name.casefold() == "windowsserver":
        archive = archive.parent
    if not archive.is_dir():
        raise RuntimeError("归档目录不存在：" + str(archive))
    report = {"success": False, "archive": str(archive), "started": datetime.now().isoformat(timespec="seconds")}
    process = None
    console = None
    failure = None
    try:
        executable, package = inspect_package(archive, settings)
        report.update(package)
        timeout = positive_number(settings.get("verification_timeout_seconds", 90), "verification_timeout_seconds")
        alive_seconds = positive_number(settings.get("minimum_alive_seconds", 5), "minimum_alive_seconds")
        if alive_seconds >= timeout:
            raise RuntimeError("minimum_alive_seconds 必须小于 verification_timeout_seconds。")
        maps = settings.get("maps", ["/Game/MAP/Map_Main"])
        if not isinstance(maps, list) or not maps or not isinstance(maps[0], str) or not re.fullmatch(r"/[A-Za-z0-9_/]+", maps[0]):
            raise RuntimeError("maps 必须包含有效的地图路径。")
        expected_map = maps[0]
        requested_port = settings.get("verification_game_port", 0)
        if isinstance(requested_port, bool) or not isinstance(requested_port, int) or not 0 <= requested_port <= 65535:
            raise RuntimeError("verification_game_port 必须为 0-65535 的整数。")
        # 先探测空闲 UDP 端口，启动后再检查归属，覆盖释放到绑定之间的竞争。
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", requested_port))
            game_port = probe.getsockname()[1]
        log_root = archive / "VerificationLogs" / (datetime.now().strftime("%Y%m%d%H%M%S") + "_" + uuid.uuid4().hex[:8])
        log_root.mkdir(parents=True)
        user_dir = log_root / "User"
        user_dir.mkdir()
        log_path = log_root / "Server.log"
        endpoint_path = archive / "WindowsServer/ChenZhou/DSHttpServer.json"
        command = [str(executable), expected_map, "-nullrhi", "-nosound", "-unattended", "-NoCrashDialog",
                   "-log", "-abslog=" + str(log_path), "-port=" + str(game_port), "-MULTIHOME=127.0.0.1",
                   "-UserDir=" + str(user_dir),
                   "-ini:Engine:[HTTPServer.Listeners]:DefaultBindAddress=127.0.0.1"]
        report.update({"command": command, "game_port": game_port, "expected_map": expected_map,
                       "server_log": str(log_path), "endpoint_file": str(endpoint_path)})
        console = (log_root / "Console.log").open("wb")
        started_ns = time.time_ns()
        process = subprocess.Popen(command, cwd=executable.parent, stdin=subprocess.DEVNULL,
                                   stdout=console, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        report["pid"] = process.pid
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + timeout
        ready_since = None
        last_error = "等待地图加载、游戏 UDP 和 HTTP 状态接口。"
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("服务器提前退出，退出码 %d；日志：%s" % (process.returncode, log_path))
            map_evidence = find_map_evidence(log_path, endpoint_path.parent, expected_map, process.pid, started_ns)
            try:
                http = read_status(endpoint_path, process, started_ns, opener)
                udp = socket_owned("UDP", game_port, process.pid)
                ready = bool(map_evidence and udp and http)
                last_error = "地图=%s，UDP归属=%s，HTTP状态=%s" % (bool(map_evidence), udp, bool(http))
                if not map_evidence:
                    last_error += "；缺少地图加载日志，请使用 Development 或保留同批专服业务日志"
            except (OSError, ValueError, urllib.error.URLError) as error:
                ready = False
                last_error = str(error)
            if ready:
                ready_since = ready_since or time.monotonic()
                if time.monotonic() - ready_since >= alive_seconds:
                    report.update({"success": True, "map_loaded": True, "udp_owned": True,
                                   "map_evidence": map_evidence, "http": http, "minimum_alive_seconds": alive_seconds})
                    break
            else:
                ready_since = None
            time.sleep(0.5)
        if not report["success"]:
            raise RuntimeError("专服验证超时：%s；日志：%s" % (last_error, log_path))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failure = RuntimeError(str(error))
        report["error"] = str(error)
    finally:
        # 此 PID 仅来自本次 Popen；不按进程名结束其他专服。
        if process is not None:
            cleanup_error = stop_verification_process(process)
            report["verification_process_stopped"] = cleanup_error is None
            if cleanup_error:
                report["success"] = False
                report["cleanup_error"] = cleanup_error
                if failure is None:
                    failure = RuntimeError(cleanup_error)
                    report["error"] = str(failure)
        if console is not None:
            console.close()
        report["finished"] = datetime.now().isoformat(timespec="seconds")
        (archive / "Verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failure is not None:
        raise failure
    print("专服验证通过：%.2f MiB，UDP %d，HTTP %d。" %
          (report["runtime_bytes"] / 1024 ** 2, report["game_port"], report["http"]["port"]), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="包含 WindowsServer 的本次打包目录")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("pack_dedicated_server.json"))
    parser.add_argument("--nopause", "-nopause", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    verify_package(args.archive, config.get("server", config))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print("Error: " + str(error), file=sys.stderr)
        sys.exit(1)
