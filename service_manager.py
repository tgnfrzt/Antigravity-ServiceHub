import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
import winreg
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import psutil

from system_telemetry import SystemTelemetryMonitor

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200

BASE_DIR = Path(__file__).resolve().parent
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = BASE_DIR / "config.json"

_HOME = Path.home()
SYSTEM_PYTHON = os.getenv("SERVICEHUB_PYTHON") or str(_HOME / "AppData" / "Local" / "Programs" / "Python" / "Python312" / "python.exe")
if not os.path.isfile(SYSTEM_PYTHON):
    SYSTEM_PYTHON = shutil.which("python") or sys.executable
SYSTEM_PYTHONW = os.getenv("SERVICEHUB_PYTHONW") or str(_HOME / "AppData" / "Local" / "Programs" / "Python" / "Python312" / "pythonw.exe")
if not os.path.isfile(SYSTEM_PYTHONW):
    SYSTEM_PYTHONW = shutil.which("pythonw") or SYSTEM_PYTHON
NODE_EXE = os.getenv("NODE_EXE") or shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
OPENCLAW_MJS = os.getenv("OPENCLAW_MJS") or str(_HOME / "AppData" / "Roaming" / "npm" / "node_modules" / "openclaw" / "openclaw.mjs")
HERMES_EXE = os.getenv("HERMES_EXE") or str(_HOME / "AppData" / "Local" / "hermes" / "bin" / "hermes.exe")
LLAMA_SERVER_EXE = os.getenv("LLAMA_SERVER_EXE") or shutil.which("llama-server") or r"E:\llama-cpp\llama-server.exe"
LLAMA_MODELS_DIR = Path(os.getenv("LLAMA_MODELS_DIR", r"E:\models"))
LLAMA_HF_HOME = os.getenv("LLAMA_HF_HOME", r"E:\models\hf")

QWEN_TTS_PYTHON = os.getenv("QWEN_TTS_PYTHON", r"E:\ai-agent\tts_lab\venv_qwen\Scripts\python.exe")
QWEN_TTS_SCRIPT = os.getenv("QWEN_TTS_SCRIPT", r"E:\ai-agent\tts_lab\qwen_tts_server.py")
QWEN_TTS_HF_HOME = os.getenv("QWEN_TTS_HF_HOME", r"E:\ai-agent\models\tts_lab\hf_cache")

HUB_CONTROL_PORT = 31950

DEFAULT_CONFIG = {
    "run_hub_on_startup": True,
    "hub_port": HUB_CONTROL_PORT,
    "services": {
        "autoposter": {
            "id": "autoposter",
            "name": "AutoPoster Studio",
            "subtitle": "Multi-Platform Shorts & Video Scheduler (FastAPI + Worker)",
            "workdir": r"D:\AutoPoster",
            "port": 17420,
            "auto_start": True,
            "accent": "#3b82f6",
        },
        "autoclipper": {
            "id": "autoclipper",
            "name": "GTA VI AI AutoClipper",
            "subtitle": "24/7 Twitch Stream Clipper & Viral Auto-Poster (Qwen2.5-VL + Whisper)",
            "workdir": r"D:\autoClipper",
            "port": 17430,
            "auto_start": True,
            "accent": "#8b5cf6",
        },
        "trading_bot": {
            "id": "trading_bot",
            "name": "Argon Quant V5 Trading Bot",
            "subtitle": "400+ Market Mover-Hopper & Live Bybit V5 HFT Engine",
            "workdir": r"E:\unity\ai_workspace\trading-bot",
            "port": 23847,
            "auto_start": True,
            "accent": "#10b981",
        },
        "hermes": {
            "id": "hermes",
            "name": "Hermes Agent",
            "subtitle": "Local Autonomous Director & Agent Gateway (Qwen3.6-35B-A3B via llama.cpp)",
            "workdir": r"E:\ai-agent",
            "port": 9119,
            "auto_start": True,
            "accent": "#f59e0b",
        },
        "openclaw": {
            "id": "openclaw",
            "name": "OpenClaw Autonomous Agent",
            "subtitle": "24/7 Local Agent Gateway (llama.cpp Backend)",
            "workdir": r"E:\ai-agent",
            "port": 29418,
            "auto_start": False,
            "accent": "#a855f7",
        },
        "orchestrator": {
            "id": "orchestrator",
            "name": "Phone Orchestrator",
            "subtitle": "Android App + 24/7 Cloud Relay + Local Web UI",
            "workdir": r"E:\ai-agent\orchestrator",
            "port": 8787,
            "auto_start": True,
            "accent": "#0ea5e9",
        },
    },
    "ai_models": {
        "qwen3_tts": {
            "id": "qwen3_tts",
            "name": "Qwen3-TTS 0.6B GPU Server",
            "subtitle": "On-Demand CUDA Voice Server (Auto-Opened via ServiceHub • /v1/audio)",
            "workdir": r"E:\ai-agent\tts_lab",
            "port": 8880,
            "auto_start": False,
            "accent": "#ec4899",
        },
        "llamacpp": {
            "id": "llamacpp",
            "name": "llama.cpp Local MoE Engine",
            "subtitle": "Qwen3.6-35B-A3B (64K Context • 4GB VRAM KV + RAM MoE)",
            "workdir": r"E:\llama-cpp",
            "port": 8080,
            "auto_start": True,
            "accent": "#06b6d4",
            "model_path": r"E:\models\Qwen3.6-35B-A3B-UD-Q3_K_XL.gguf",
            "alias": "Qwen3.6-35B-A3B",
            "ctx_size": 65536,
            "kv_type": "q8_0",
            "fit_target": 512,
            "no_mmproj": True,
            "reasoning": "off",
        },
    },
    "power_meter": {
        "base_system_watts": 30.0,
        "psu_efficiency": 0.86,
        "kwh_cost": 0.18,
        "currency": "€",
        "show_floating_meter": False,
        "floating_x": None,
        "floating_y": None,
    },
}


@dataclass
class ServiceRuntime:
    service_id: str
    status: str = "STOPPED"  # STOPPED, STARTING, ONLINE, STOPPING, ERROR
    pid: Optional[int] = None
    process: Optional[subprocess.Popen] = None
    started_at: Optional[float] = None
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    commit_mb: float = 0.0
    vram_mb: float = 0.0
    gpu_shared_mb: float = 0.0
    gpu_percent: float = 0.0
    est_watts: float = 0.0
    last_error: str = ""
    log_file_path: Path = field(default_factory=lambda: LOGS_DIR / "hub.log")


class ServiceHubManager:
    """Central background process & AI model manager with zero-CMD execution and Tailscale bridge."""

    def __init__(self, on_log: Optional[Callable[[str, str], None]] = None) -> None:
        self.on_log = on_log
        self.lock = threading.RLock()
        self.config = self._load_config()

        # Initialize service runtimes
        self.runtimes: Dict[str, ServiceRuntime] = {}
        for sid in self.config["services"]:
            self.runtimes[sid] = ServiceRuntime(
                service_id=sid,
                log_file_path=LOGS_DIR / f"{sid}.log",
            )

        # Initialize AI model runtimes
        for mid in self.config.get("ai_models", {}):
            self.runtimes[mid] = ServiceRuntime(
                service_id=mid,
                log_file_path=LOGS_DIR / f"{mid}.log",
            )

        self._hub_log_path = LOGS_DIR / "hub.log"
        self._tailscale_proxies: Dict[int, socket.socket] = {}
        self.tailscale_ip: Optional[str] = self._detect_tailscale_ip()

        # Caches so get_snapshot() never blocks the UI thread on HTTP/disk/socket scans
        self._gguf_cache: List[Dict] = []
        self._gguf_cache_ts: float = 0.0
        self._llamacpp_status_cache: Dict = {}
        self._llamacpp_cache_ts: float = 0.0
        self._log_write_count: int = 0

        self.telemetry = SystemTelemetryMonitor(
            base_dir=BASE_DIR,
            power_config=self.config.get("power_meter", {}),
            get_managed_items=self._describe_managed_items,
            on_log=self.log_hub,
        )

        self._stop_event = threading.Event()
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()

        # Sync startup registry state with config
        try:
            self.set_run_on_windows_startup(bool(self.config.get("run_hub_on_startup", True)))
        except Exception as exc:
            self.log_hub(f"Startup registration note: {exc}")

    @staticmethod
    def _rotate_log_if_large(path: Path, max_bytes: int = 2_000_000, keep_bytes: int = 262_144) -> None:
        try:
            if path.is_file() and path.stat().st_size > max_bytes:
                with open(path, "rb") as f:
                    f.seek(-min(keep_bytes, path.stat().st_size), os.SEEK_END)
                    tail = f.read()
                if b"\n" in tail:
                    tail = tail.split(b"\n", 1)[1]
                tmp = path.with_suffix(".log.tmp")
                tmp.write_bytes(b"--- Log truncated to recent tail ---\n" + tail)
                os.replace(tmp, path)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Configuration & Logging
    # ------------------------------------------------------------------
    def _load_config(self) -> Dict:
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        if CONFIG_PATH.is_file():
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                cfg["run_hub_on_startup"] = loaded.get("run_hub_on_startup", True)
                cfg["hub_port"] = loaded.get("hub_port", HUB_CONTROL_PORT)
                for sid, sdef in cfg["services"].items():
                    if sid in loaded.get("services", {}):
                        sdef.update(loaded["services"][sid])
                for mid, mdef in cfg["ai_models"].items():
                    if mid in loaded.get("ai_models", {}):
                        mdef.update(loaded["ai_models"][mid])
                if isinstance(loaded.get("power_meter"), dict):
                    cfg["power_meter"].update(loaded["power_meter"])
                return cfg
            except Exception:
                pass
        self._save_config_dict(cfg)
        return cfg

    def _save_config_dict(self, cfg: Dict) -> None:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)

    def save_config(self) -> None:
        with self.lock:
            self._save_config_dict(self.config)

    def log_hub(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] [ServiceHub] {message}\n"
        try:
            self._log_write_count += 1
            if self._log_write_count % 100 == 0:
                self._rotate_log_if_large(self._hub_log_path)
            with open(self._hub_log_path, "a", encoding="utf-8", errors="replace") as f:
                f.write(line)
        except Exception:
            pass
        if self.on_log:
            try:
                self.on_log("hub", line)
            except Exception:
                pass

    def _append_service_log(self, service_id: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] [ServiceHub] {message}\n"
        log_path = self.runtimes.get(service_id, ServiceRuntime(service_id)).log_file_path
        try:
            with open(log_path, "a", encoding="utf-8", errors="replace") as f:
                f.write(line)
        except Exception:
            pass

    def read_tail_logs(self, target: str, max_bytes: int = 24000) -> str:
        path = self._hub_log_path if target == "hub" else self.runtimes.get(target, ServiceRuntime(target)).log_file_path
        text = ""
        if path.is_file():
            try:
                size = path.stat().st_size
                with open(path, "rb") as f:
                    if size > max_bytes:
                        f.seek(size - max_bytes)
                    raw = f.read()
                text = raw.decode("utf-8", errors="replace")
                if size > max_bytes and "\n" in text:
                    text = text.split("\n", 1)[1]
            except Exception as exc:
                text = f"Error reading log: {exc}\n"

        if target == "openclaw":
            try:
                oc_temp_dir = Path(os.path.expandvars(r"%LOCALAPPDATA%\Temp\openclaw"))
                if oc_temp_dir.is_dir():
                    log_files = sorted(oc_temp_dir.glob("openclaw-*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
                    if log_files:
                        latest = log_files[0]
                        sz = latest.stat().st_size
                        with open(latest, "rb") as f:
                            if sz > 12000:
                                f.seek(sz - 12000)
                            oc_raw = f.read().decode("utf-8", errors="replace")
                        parsed_lines = []
                        for ln in oc_raw.splitlines()[-25:]:
                            try:
                                obj = json.loads(ln)
                                tm = obj.get("time", "")[-14:-6]
                                msg = obj.get("message") or obj.get("2") or obj.get("1") or ""
                                if msg:
                                    parsed_lines.append(f"[{tm}] {msg}")
                            except Exception:
                                pass
                        if parsed_lines:
                            text += "\n--- OpenClaw Gateway Runtime Log ---\n" + "\n".join(parsed_lines) + "\n"
            except Exception:
                pass

        if target == "hermes":
            try:
                hermes_log = Path.home() / ".hermes" / "logs" / "agent.log"
                if not hermes_log.is_file():
                    hermes_log = Path.home() / "AppData" / "Local" / "hermes" / "logs" / "agent.log"
                if hermes_log.is_file():
                    sz = hermes_log.stat().st_size
                    with open(hermes_log, "rb") as f:
                        if sz > 12000:
                            f.seek(sz - 12000)
                        h_raw = f.read().decode("utf-8", errors="replace")
                    if h_raw:
                        text += "\n--- Hermes Agent Recent Runtime Log ---\n" + h_raw + "\n"
            except Exception:
                pass

        return text or f"No logs recorded yet for '{target}'.\n"

    def clear_logs(self, target: str) -> None:
        path = self._hub_log_path if target == "hub" else self.runtimes.get(target, ServiceRuntime(target)).log_file_path
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"--- Logs cleared at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Windows Startup Integration (Single Registry Run Entry)
    # ------------------------------------------------------------------
    def set_run_on_windows_startup(self, enabled: bool) -> None:
        self.config["run_hub_on_startup"] = bool(enabled)
        self.save_config()

        hub_script = str(BASE_DIR / "hub_main.pyw")
        pythonw = SYSTEM_PYTHONW if os.path.isfile(SYSTEM_PYTHONW) else sys.executable
        cmd_str = f'"{pythonw}" "{hub_script}" --startup'

        reg_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
                if enabled:
                    winreg.SetValueEx(key, "AntigravityServiceHub", 0, winreg.REG_SZ, cmd_str)
                else:
                    try:
                        winreg.DeleteValue(key, "AntigravityServiceHub")
                    except FileNotFoundError:
                        pass
        except Exception as exc:
            self.log_hub(f"Registry Run update warning: {exc}")

        # Always remove duplicate Startup folder VBS so Windows never launches two instances on boot
        startup_dir = Path(os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"))
        startup_vbs = startup_dir / "AntigravityServiceHub.vbs"
        try:
            if startup_vbs.is_file():
                startup_vbs.unlink()
        except Exception as exc:
            self.log_hub(f"Startup folder cleanup warning: {exc}")

    def set_service_auto_start(self, item_id: str, enabled: bool) -> None:
        with self.lock:
            if item_id in self.config["services"]:
                self.config["services"][item_id]["auto_start"] = bool(enabled)
            elif item_id in self.config.get("ai_models", {}):
                self.config["ai_models"][item_id]["auto_start"] = bool(enabled)
            self.save_config()
            self.log_hub(f"Set auto-start on boot for '{item_id}' -> {enabled}")

    # ------------------------------------------------------------------
    # Tailscale Bridge & Port Inspection
    # ------------------------------------------------------------------
    @staticmethod
    def _snapshot_listening_ports() -> Dict[int, Tuple[int, set]]:
        """Capture listening TCP ports once per cycle: {port: (primary_pid, {bound_ips})}."""
        my_pid = os.getpid()
        port_map: Dict[int, Tuple[int, set]] = {}
        try:
            for conn in psutil.net_connections(kind="tcp"):
                if conn.status == psutil.CONN_LISTEN and conn.laddr:
                    pid = conn.pid
                    if pid and pid > 0 and pid != my_pid:
                        p = conn.laddr.port
                        ip = getattr(conn.laddr, "ip", "") or ""
                        if p not in port_map:
                            port_map[p] = (pid, {ip})
                        else:
                            port_map[p][1].add(ip)
        except Exception:
            pass
        return port_map

    @staticmethod
    def find_listening_pid_on_port(port: int) -> Optional[int]:
        my_pid = os.getpid()
        try:
            for conn in psutil.net_connections(kind="tcp"):
                if conn.status == psutil.CONN_LISTEN and conn.laddr and conn.laddr.port == port:
                    if conn.pid and conn.pid > 0 and conn.pid != my_pid:
                        return conn.pid
        except Exception:
            pass
        return None

    @staticmethod
    def _detect_tailscale_ip() -> Optional[str]:
        try:
            for iface, addrs in psutil.net_if_addrs().items():
                if "tailscale" in iface.lower():
                    for a in addrs:
                        if a.family == socket.AF_INET and a.address.startswith("100."):
                            return a.address
            for iface, addrs in psutil.net_if_addrs().items():
                for a in addrs:
                    if a.family == socket.AF_INET and a.address.startswith("100."):
                        return a.address
        except Exception:
            pass
        return None

    def _ensure_tailscale_bridge(
        self,
        port: int,
        port_map: Optional[Dict[int, Tuple[int, set]]] = None,
    ) -> None:
        """If a service only binds 127.0.0.1:<port>, bridge <tailscale_ip>:<port> -> 127.0.0.1:<port>."""
        ts_ip = self.tailscale_ip or self._detect_tailscale_ip()
        self.tailscale_ip = ts_ip
        if not ts_ip or port in self._tailscale_proxies:
            return

        if port_map is not None:
            entry = port_map.get(port)
            if entry and any(ip in ("0.0.0.0", "::", ts_ip) for ip in entry[1]):
                return
        else:
            my_pid = os.getpid()
            try:
                for conn in psutil.net_connections(kind="tcp"):
                    if (
                        conn.status == psutil.CONN_LISTEN
                        and conn.laddr
                        and conn.laddr.port == port
                        and conn.pid != my_pid
                    ):
                        if conn.laddr.ip in ("0.0.0.0", "::", ts_ip):
                            return
            except Exception:
                pass

        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind((ts_ip, port))
            srv.listen(64)
            self._tailscale_proxies[port] = srv
            self.log_hub(f"Tailscale bridge active: {ts_ip}:{port} -> 127.0.0.1:{port}")

            def _accept_loop(listener: socket.socket, target_port: int) -> None:
                while not self._stop_event.is_set():
                    try:
                        client_sock, _ = listener.accept()
                    except Exception:
                        break
                    threading.Thread(
                        target=self._pipe_sockets,
                        args=(client_sock, target_port),
                        daemon=True,
                    ).start()

            threading.Thread(target=_accept_loop, args=(srv, port), daemon=True).start()
        except Exception:
            pass

    @staticmethod
    def _pipe_sockets(client_sock: socket.socket, target_port: int) -> None:
        try:
            upstream = socket.create_connection(("127.0.0.1", target_port), timeout=5.0)
        except Exception:
            try:
                client_sock.close()
            except Exception:
                pass
            return

        def _forward_client_to_upstream() -> None:
            first_chunk = True
            try:
                while True:
                    data = client_sock.recv(32768)
                    if not data:
                        break
                    if first_chunk:
                        first_chunk = False
                        # Rewrite Host header on initial HTTP request so local-only checks (e.g. Hermes) accept Tailscale traffic
                        if b"Host:" in data or b"host:" in data:
                            data = re.sub(
                                rb"(?i)Host:\s*[^\r\n]+",
                                b"Host: 127.0.0.1:" + str(target_port).encode("ascii"),
                                data,
                                count=1,
                            )
                    upstream.sendall(data)
            except Exception:
                pass
            finally:
                try:
                    client_sock.close()
                except Exception:
                    pass
                try:
                    upstream.close()
                except Exception:
                    pass

        def _forward_upstream_to_client() -> None:
            try:
                while True:
                    data = upstream.recv(32768)
                    if not data:
                        break
                    client_sock.sendall(data)
            except Exception:
                pass
            finally:
                try:
                    upstream.close()
                except Exception:
                    pass
                try:
                    client_sock.close()
                except Exception:
                    pass

        threading.Thread(target=_forward_client_to_upstream, daemon=True).start()
        threading.Thread(target=_forward_upstream_to_client, daemon=True).start()

    def _close_tailscale_bridge(self, port: int) -> None:
        srv = self._tailscale_proxies.pop(port, None)
        if srv:
            try:
                srv.close()
            except Exception:
                pass

    @staticmethod
    def is_port_free(port: int) -> bool:
        if ServiceHubManager.find_listening_pid_on_port(port) is not None:
            return False
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            return s.connect_ex(("127.0.0.1", port)) != 0

    def pick_random_free_port(self, exclude: Optional[List[int]] = None) -> int:
        used = set(exclude or [])
        for s in self.config["services"].values():
            used.add(int(s["port"]))
        for m in self.config.get("ai_models", {}).values():
            used.add(int(m["port"]))
        used.add(8080)
        used.add(8081)
        used.add(11434)
        used.add(HUB_CONTROL_PORT)

        for _ in range(200):
            candidate = random.randint(15000, 45000)
            if candidate not in used and self.is_port_free(candidate):
                return candidate
        return 25999

    def change_service_port(self, item_id: str, new_port: int) -> Tuple[bool, str]:
        if new_port == 8080 and item_id != "llamacpp":
            return False, "Port 8080 is reserved for llama-server (llamacpp)."
        if not (1024 <= new_port <= 65535):
            return False, "Port must be between 1024 and 65535."

        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        for sid, scfg in all_items.items():
            if sid != item_id and int(scfg["port"]) == new_port:
                return False, f"Port {new_port} is already assigned to {scfg['name']}."

        was_running = self.runtimes[item_id].status in ("ONLINE", "STARTING")
        if was_running:
            self.stop_service(item_id)
            time.sleep(0.6)

        with self.lock:
            if item_id in self.config["services"]:
                self.config["services"][item_id]["port"] = int(new_port)
            elif item_id in self.config.get("ai_models", {}):
                self.config["ai_models"][item_id]["port"] = int(new_port)
            self.save_config()
            self._sync_project_port_files(item_id, int(new_port))

        target_name = all_items.get(item_id, {}).get("name", item_id)
        self.log_hub(f"Updated {target_name} port to {new_port}")

        if was_running:
            self.start_service(item_id)

        return True, f"Port updated to {new_port}."

    def randomize_service_port(self, item_id: str) -> Tuple[bool, int, str]:
        new_port = self.pick_random_free_port()
        ok, msg = self.change_service_port(item_id, new_port)
        return ok, new_port, msg

    def _sync_project_port_files(self, service_id: str, port: int) -> None:
        """Persists configured port into underlying configuration files."""
        try:
            if service_id == "autoposter":
                env_path = Path(r"D:\AutoPoster\.env")
                if env_path.is_file():
                    text = env_path.read_text(encoding="utf-8")
                    if re.search(r"^PORT=\d+", text, flags=re.MULTILINE):
                        text = re.sub(r"^PORT=\d+", f"PORT={port}", text, flags=re.MULTILINE)
                    else:
                        text += f"\nPORT={port}\n"
                    env_path.write_text(text, encoding="utf-8")

            elif service_id == "autoclipper":
                env_path = Path(r"D:\autoClipper\.env")
                if env_path.is_file():
                    text = env_path.read_text(encoding="utf-8")
                    if re.search(r"^PORT=\d+", text, flags=re.MULTILINE):
                        text = re.sub(r"^PORT=\d+", f"PORT={port}", text, flags=re.MULTILINE)
                    else:
                        text += f"\nPORT={port}\n"
                    env_path.write_text(text, encoding="utf-8")

            elif service_id == "trading_bot":
                yaml_path = Path(r"E:\unity\ai_workspace\trading-bot\config\settings.yaml")
                if yaml_path.is_file():
                    text = yaml_path.read_text(encoding="utf-8")
                    text = re.sub(r"web_port:\s*\d+", f"web_port: {port}", text)
                    yaml_path.write_text(text, encoding="utf-8")

            elif service_id == "openclaw":
                for oc_path in [
                    Path(r"E:\ai-agent\openclaw.json"),
                    Path.home() / ".openclaw" / "openclaw.json",
                ]:
                    if oc_path.is_file():
                        data = json.loads(oc_path.read_text(encoding="utf-8"))
                        data.setdefault("gateway", {})["port"] = int(port)
                        oc_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

            elif service_id == "orchestrator":
                env_path = Path(r"E:\ai-agent\orchestrator\.env")
                if env_path.is_file():
                    text = env_path.read_text(encoding="utf-8")
                    if re.search(r"^PORT=\d+", text, flags=re.MULTILINE):
                        text = re.sub(r"^PORT=\d+", f"PORT={port}", text, flags=re.MULTILINE)
                    else:
                        text += f"\nPORT={port}\n"
                    env_path.write_text(text, encoding="utf-8")
        except Exception as exc:
            self.log_hub(f"Warning syncing config files for {service_id}: {exc}")

    # ------------------------------------------------------------------
    # Dashboard URL Resolution
    # ------------------------------------------------------------------
    def get_dashboard_url(self, item_id: str) -> str:
        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        if item_id not in all_items:
            return ""
        port = int(all_items[item_id]["port"])
        if item_id == "openclaw":
            token = self._get_openclaw_token()
            if token:
                return f"http://127.0.0.1:{port}/?token={token}"
        elif item_id == "qwen3_tts":
            return f"http://127.0.0.1:{port}/v1/audio/voices"
        return f"http://127.0.0.1:{port}"

    @staticmethod
    def _get_openclaw_token() -> str:
        for p in [Path(r"E:\ai-agent\openclaw.json"), Path.home() / ".openclaw" / "openclaw.json"]:
            if p.is_file():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    return data.get("gateway", {}).get("auth", {}).get("token", "")
                except Exception:
                    pass
        return os.getenv("OPENCLAW_GATEWAY_TOKEN", "")

    def open_dashboard(self, item_id: str) -> str:
        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        if item_id not in all_items:
            return ""
        url = self.get_dashboard_url(item_id)
        port = int(all_items[item_id]["port"])
        name = all_items[item_id].get("name", item_id)

        if self.find_listening_pid_on_port(port) is not None:
            if url:
                webbrowser.open(url)
                self.log_hub(f"Opened dashboard for {name}: {url}")
            return url

        def _start_and_open() -> None:
            self.log_hub(f"{name} is stopped — starting before opening {url}...")
            res = self.ensure_service_running(item_id, wait_ready_s=18.0)
            target = res.get("dashboard_url") or url
            if target:
                webbrowser.open(target)

        threading.Thread(target=_start_and_open, daemon=True).start()
        return url

    def _is_http_service_ready(self, item_id: str, port: int) -> bool:
        if self.find_listening_pid_on_port(port) is None:
            return False
        health_paths = {
            "qwen3_tts": "/health",
            "orchestrator": "/api/health",
            "llamacpp": "/health",
        }
        hpath = health_paths.get(item_id)
        if not hpath:
            return True
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{hpath}", timeout=1.5) as resp:
                return 200 <= resp.status < 300
        except Exception:
            return False

    def ensure_service_running(self, item_id: str, wait_ready_s: float = 25.0) -> Dict:
        """Start `item_id` if stopped and wait until its port/health endpoint responds."""
        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        if item_id not in all_items:
            return {"ok": False, "error": f"Unknown service '{item_id}'"}

        scfg = all_items[item_id]
        port = int(scfg["port"])
        base_url = f"http://127.0.0.1:{port}"
        dash_url = self.get_dashboard_url(item_id)

        if self._is_http_service_ready(item_id, port):
            with self.lock:
                rt = self.runtimes.get(item_id)
                if rt:
                    rt.pid = self.find_listening_pid_on_port(port) or rt.pid
                    rt.status = "ONLINE"
                    rt.started_at = rt.started_at or time.time()
            self._ensure_tailscale_bridge(port)
            return {
                "ok": True,
                "service_id": item_id,
                "status": "ONLINE",
                "port": port,
                "url": base_url,
                "dashboard_url": dash_url,
                "started_now": False,
                "ready": True,
            }

        self.start_service(item_id)
        deadline = time.time() + max(1.0, float(wait_ready_s))
        ready = False
        while time.time() < deadline:
            if self._is_http_service_ready(item_id, port):
                ready = True
                break
            time.sleep(0.4)

        if ready:
            with self.lock:
                rt = self.runtimes.get(item_id)
                if rt:
                    rt.pid = self.find_listening_pid_on_port(port) or rt.pid
                    rt.status = "ONLINE"
                    rt.started_at = rt.started_at or time.time()
            self._ensure_tailscale_bridge(port)

        return {
            "ok": True,
            "service_id": item_id,
            "status": "ONLINE" if ready else "STARTING",
            "port": port,
            "url": base_url,
            "dashboard_url": dash_url,
            "started_now": True,
            "ready": ready,
        }

    def open_folder(self, item_id: str) -> None:
        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        workdir = all_items.get(item_id, {}).get("workdir", "")
        if workdir and os.path.isdir(workdir):
            os.startfile(workdir)

    # ------------------------------------------------------------------
    # Process Spawning & Termination (Zero CMD Windows)
    # ------------------------------------------------------------------
    def _ensure_llamacpp_running(self, wait_ready_s: float = 20.0) -> bool:
        mcfg = self.config.get("ai_models", {}).get("llamacpp", {})
        port = int(mcfg.get("port", 8080))
        if self.find_listening_pid_on_port(port) is not None:
            return True
        if not os.path.isfile(LLAMA_SERVER_EXE):
            self.log_hub(f"Warning: llama-server.exe not found at {LLAMA_SERVER_EXE}")
            return False
        self.start_service("llamacpp")
        deadline = time.time() + wait_ready_s
        while time.time() < deadline:
            if self.find_listening_pid_on_port(port) is not None:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as resp:
                        if resp.status == 200:
                            self.log_hub(f"llama-server is ready on port {port}.")
                            return True
                except Exception:
                    pass
            time.sleep(0.6)
        self.log_hub("llama-server started in background (still warming model into memory).")
        return True

    def _build_launch_command(self, item_id: str) -> Tuple[List[str], str, Dict[str, str]]:
        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        scfg = all_items[item_id]
        port = int(scfg["port"])
        workdir = scfg.get("workdir", str(BASE_DIR))
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"

        self._sync_project_port_files(item_id, port)

        if item_id == "autoposter":
            venv_py = os.path.join(workdir, ".venv", "Scripts", "python.exe")
            py_exe = venv_py if os.path.isfile(venv_py) else SYSTEM_PYTHON
            env["PYTHONPATH"] = f"{os.path.join(workdir, 'backend')};{workdir}"
            env["PORT"] = str(port)
            cmd = [
                py_exe,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "0.0.0.0",
                "--port",
                str(port),
                "--app-dir",
                "backend",
            ]
            return cmd, workdir, env

        elif item_id == "autoclipper":
            venv_py = os.path.join(workdir, ".venv", "Scripts", "python.exe")
            py_exe = venv_py if os.path.isfile(venv_py) else SYSTEM_PYTHON
            env["PYTHONPATH"] = f"{os.path.join(workdir, 'backend')};{workdir}"
            env["PORT"] = str(port)
            cmd = [
                py_exe,
                "run.py",
            ]
            return cmd, workdir, env

        elif item_id == "trading_bot":
            py_exe = SYSTEM_PYTHON if os.path.isfile(SYSTEM_PYTHON) else sys.executable
            cmd = [
                py_exe,
                "main.py",
                "--port",
                str(port),
            ]
            return cmd, workdir, env

        elif item_id == "hermes":
            self._ensure_llamacpp_running()
            cmd = [
                HERMES_EXE,
                "dashboard",
                "--skip-build",
                "--no-open",
                "--port",
                str(port),
                "--host",
                "0.0.0.0",
            ]
            return cmd, workdir, env

        elif item_id == "openclaw":
            # Sync E:\ai-agent\openclaw.json -> ~/.openclaw/openclaw.json
            user_oc_dir = Path.home() / ".openclaw"
            user_oc_dir.mkdir(parents=True, exist_ok=True)
            src_oc = Path(workdir) / "openclaw.json"
            dst_oc = user_oc_dir / "openclaw.json"
            if src_oc.is_file():
                shutil.copyfile(src_oc, dst_oc)

            self._ensure_llamacpp_running()
            self._kill_orphaned_openclaw_processes()

            cmd = [
                NODE_EXE,
                OPENCLAW_MJS,
                "gateway",
                "run",
                "--force",
            ]
            return cmd, workdir, env

        elif item_id == "orchestrator":
            py_exe = SYSTEM_PYTHON if os.path.isfile(SYSTEM_PYTHON) else sys.executable
            env["PYTHONPATH"] = workdir
            env["PORT"] = str(port)
            cmd = [
                py_exe,
                "-m",
                "uvicorn",
                "app:app",
                "--host",
                "0.0.0.0",
                "--port",
                str(port),
            ]
            return cmd, workdir, env

        elif item_id == "qwen3_tts":
            py_exe = QWEN_TTS_PYTHON if os.path.isfile(QWEN_TTS_PYTHON) else SYSTEM_PYTHON
            script = QWEN_TTS_SCRIPT if os.path.isfile(QWEN_TTS_SCRIPT) else scfg.get("script", "")
            env["QWEN_TTS_PORT"] = str(port)
            env["QWEN_TTS_HOST"] = "0.0.0.0"
            env["HF_HOME"] = QWEN_TTS_HF_HOME
            cmd = [py_exe, script]
            return cmd, workdir, env

        elif item_id == "llamacpp":
            if not os.path.isfile(LLAMA_SERVER_EXE):
                raise FileNotFoundError(f"llama-server.exe not found at {LLAMA_SERVER_EXE}")
            model_path = str(scfg.get("model_path", "")).strip()
            if not model_path or not os.path.isfile(model_path):
                models = self.list_gguf_models()
                if not models:
                    raise FileNotFoundError(f"No .gguf models found in {LLAMA_MODELS_DIR}")
                model_path = models[0]["path"]
                scfg["model_path"] = model_path
                self.save_config()

            alias = str(scfg.get("alias") or Path(model_path).stem).strip()
            ctx_size = int(scfg.get("ctx_size", 65536))
            kv_type = str(scfg.get("kv_type", "q8_0")).strip() or "q8_0"
            fit_target = int(scfg.get("fit_target", 512))
            load_mode = str(scfg.get("load_mode", "none")).strip()
            flash_attn = str(scfg.get("flash_attn", "on")).strip()
            no_mmproj = bool(scfg.get("no_mmproj", True))
            reasoning_mode = str(scfg.get("reasoning", "off")).strip().lower() or "off"

            env["HF_HOME"] = LLAMA_HF_HOME
            env["CUDA_VISIBLE_DEVICES"] = "0"

            cmd = [
                LLAMA_SERVER_EXE,
                "-m",
                model_path,
                "--alias",
                alias,
                "-c",
                str(ctx_size),
                "-ctk",
                kv_type,
                "-ctv",
                kv_type,
            ]
            if load_mode:
                cmd.extend(["--load-mode", load_mode])
            if flash_attn:
                cmd.extend(["-fa", flash_attn])
            if no_mmproj:
                cmd.append("--no-mmproj")
            cmd.extend([
                "--fit-target",
                str(fit_target),
                "--jinja",
                "--reasoning",
                reasoning_mode,
                "--reasoning-format",
                "deepseek",
                "-np",
                "1",
                "--metrics",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ])
            return cmd, workdir, env

        raise ValueError(f"Unknown item_id: {item_id}")

    def _kill_orphaned_openclaw_processes(self) -> None:
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                name = (proc.info.get("name") or "").lower()
                cmdline = " ".join(proc.info.get("cmdline") or []).lower()
                if "node" in name and "openclaw" in cmdline:
                    proc.kill()
            except Exception:
                pass

    def start_service(self, item_id: str) -> bool:
        with self.lock:
            all_items = {**self.config["services"], **self.config.get("ai_models", {})}
            if item_id not in all_items:
                return False
            rt = self.runtimes[item_id]
            scfg = all_items[item_id]
            port = int(scfg["port"])

            existing_pid = self.find_listening_pid_on_port(port)
            if existing_pid is not None:
                rt.pid = existing_pid
                rt.status = "ONLINE"
                rt.started_at = rt.started_at or time.time()
                self._ensure_tailscale_bridge(port)
                self.log_hub(f"{scfg['name']} is already active on port {port} (PID {existing_pid}).")
                return True

            if rt.status == "STARTING" and (rt.process is None or rt.process.poll() is None):
                return True

            rt.status = "STARTING"
            rt.last_error = ""

        def _launch_worker() -> None:
            try:
                cmd, workdir, env = self._build_launch_command(item_id)
                self.log_hub(f"Starting {scfg['name']} on port {port} (hidden)...")
                self._rotate_log_if_large(rt.log_file_path)
                self._append_service_log(
                    item_id,
                    f"=== Starting {scfg['name']} on port {port} | CMD: {' '.join(cmd)} ===",
                )
                with open(rt.log_file_path, "a", encoding="utf-8", errors="replace", buffering=1) as log_handle:
                    proc = subprocess.Popen(
                        cmd,
                        cwd=workdir,
                        env=env,
                        stdout=log_handle,
                        stderr=subprocess.STDOUT,
                        stdin=subprocess.DEVNULL,
                        creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
                    )
                with self.lock:
                    rt.process = proc
                    rt.pid = proc.pid
                    rt.started_at = time.time()
                if item_id == "llamacpp":
                    self._llamacpp_cache_ts = 0.0
            except Exception as exc:
                with self.lock:
                    rt.status = "ERROR"
                    rt.last_error = str(exc)
                self.log_hub(f"Failed to start {scfg['name']}: {exc}")
                self._append_service_log(item_id, f"ERROR: {exc}")

        threading.Thread(target=_launch_worker, daemon=True).start()
        return True

    def stop_service(self, item_id: str) -> bool:
        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        if item_id not in all_items:
            return False
        scfg = all_items[item_id]
        port = int(scfg["port"])
        rt = self.runtimes[item_id]
        rt.status = "STOPPING"
        self.log_hub(f"Stopping {scfg['name']} (port {port})...")
        self._append_service_log(item_id, f"=== Stopping {scfg['name']} ===")

        pids_to_kill = set()
        if rt.pid:
            pids_to_kill.add(rt.pid)
        if rt.process and rt.process.poll() is None:
            pids_to_kill.add(rt.process.pid)

        port_pid = self.find_listening_pid_on_port(port)
        if port_pid:
            pids_to_kill.add(port_pid)

        for pid in list(pids_to_kill):
            self._kill_process_tree(pid)

        if item_id == "hermes":
            try:
                subprocess.run(
                    [HERMES_EXE, "dashboard", "--stop"],
                    creationflags=CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            except Exception:
                pass

        if item_id == "openclaw":
            self._kill_orphaned_openclaw_processes()

        if item_id == "autoclipper":
            vlm_pid = self.find_listening_pid_on_port(8081)
            if vlm_pid:
                self._kill_process_tree(vlm_pid)

        self._close_tailscale_bridge(port)

        with self.lock:
            rt.process = None
            rt.pid = None
            rt.started_at = None
            rt.cpu_percent = 0.0
            rt.memory_mb = 0.0
            rt.commit_mb = 0.0
            rt.vram_mb = 0.0
            rt.gpu_shared_mb = 0.0
            rt.gpu_percent = 0.0
            rt.est_watts = 0.0
            rt.status = "STOPPED"
            if item_id == "llamacpp":
                self._llamacpp_cache_ts = 0.0
                if self._llamacpp_status_cache:
                    self._llamacpp_status_cache["online"] = False
                    self._llamacpp_status_cache["status"] = "STOPPED"
                    self._llamacpp_status_cache["pid"] = None

        self.log_hub(f"Stopped {scfg['name']}.")
        return True

    def restart_service(self, item_id: str) -> None:
        def _restart() -> None:
            self.stop_service(item_id)
            time.sleep(0.8)
            self.start_service(item_id)

        threading.Thread(target=_restart, daemon=True).start()

    def start_all(self) -> None:
        if self.config.get("ai_models", {}).get("llamacpp"):
            self.start_service("llamacpp")
        for sid in self.config["services"]:
            self.start_service(sid)

    def stop_all(self) -> None:
        threads = []
        for sid in {**self.config["services"], **self.config.get("ai_models", {})}:
            t = threading.Thread(target=self.stop_service, args=(sid,), daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join(timeout=5.0)

    def auto_start_configured_services(self) -> None:
        for mid, mcfg in self.config.get("ai_models", {}).items():
            if mcfg.get("auto_start", False):
                self.start_service(mid)
        for sid, scfg in self.config["services"].items():
            if scfg.get("auto_start", False):
                self.start_service(sid)

    @staticmethod
    def _kill_process_tree(pid: int) -> None:
        try:
            parent = psutil.Process(pid)
            children = parent.children(recursive=True)
            for child in children:
                try:
                    child.terminate()
                except Exception:
                    pass
            parent.terminate()
            _, alive = psutil.wait_procs(children + [parent], timeout=2.5)
            for p in alive:
                try:
                    p.kill()
                except Exception:
                    pass
        except psutil.NoSuchProcess:
            pass
        except Exception:
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    creationflags=CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass

    # ------------------------------------------------------------------
    # llama.cpp Local MoE Server, Telemetry & Benchmark Management
    # ------------------------------------------------------------------
    def list_gguf_models(self, force: bool = False) -> List[Dict]:
        now = time.time()
        if not force and self._gguf_cache and (now - self._gguf_cache_ts) < 30.0:
            return list(self._gguf_cache)
        models: List[Dict] = []
        search_dirs = [Path(r"D:\models"), LLAMA_MODELS_DIR]
        seen_paths = set()
        for base_dir in search_dirs:
            if not base_dir.is_dir():
                continue
            try:
                for p in sorted(base_dir.rglob("*.gguf"), key=lambda x: x.name.lower()):
                    parts_lower = {pt.lower() for pt in p.parts}
                    if "hf" in parts_lower or ".cache" in parts_lower:
                        continue
                    resolved = str(p.resolve()).lower()
                    if resolved in seen_paths:
                        continue
                    seen_paths.add(resolved)
                    size_gb = round(p.stat().st_size / (1024 * 1024 * 1024), 2)
                    models.append({
                        "name": p.name,
                        "stem": p.stem,
                        "path": str(p),
                        "size_gb": size_gb,
                    })
            except Exception:
                pass
        self._gguf_cache = models
        self._gguf_cache_ts = now
        return list(models)

    def get_gpu_telemetry(self) -> Dict:
        info = self.telemetry.get_gpu_telemetry()
        if info:
            return info
        return {"name": "GPU", "vram_used_mb": 0, "vram_total_mb": 4096, "gpu_util": 0, "temp_c": 0}

    def _describe_managed_items(self) -> List[Dict]:
        items: List[Dict] = []
        with self.lock:
            svc_copy = dict(self.config.get("services", {}))
            mod_copy = dict(self.config.get("ai_models", {}))
            runtimes_copy = dict(self.runtimes)

        for sid, scfg in svc_copy.items():
            rt = runtimes_copy.get(sid)
            root_pids = []
            if rt:
                if rt.pid:
                    root_pids.append(rt.pid)
                if rt.process and rt.process.poll() is None:
                    root_pids.append(rt.process.pid)
            items.append({
                "id": sid,
                "name": scfg.get("name", sid),
                "category": "AI App",
                "workdir": scfg.get("workdir", ""),
                "port": int(scfg.get("port", 0)),
                "status": rt.status if rt else "STOPPED",
                "listening_pid": rt.pid if rt and rt.status == "ONLINE" else None,
                "root_pids": root_pids,
            })

        for mid, mcfg in mod_copy.items():
            rt = runtimes_copy.get(mid)
            root_pids = []
            if rt:
                if rt.pid:
                    root_pids.append(rt.pid)
                if rt.process and rt.process.poll() is None:
                    root_pids.append(rt.process.pid)
            items.append({
                "id": mid,
                "name": mcfg.get("name", mid),
                "category": "AI Model",
                "workdir": mcfg.get("workdir", ""),
                "port": int(mcfg.get("port", 0)),
                "status": rt.status if rt else "STOPPED",
                "listening_pid": rt.pid if rt and rt.status == "ONLINE" else None,
                "root_pids": root_pids,
            })

        return items

    def update_power_config(self, updates: Dict) -> Dict:
        cleaned = self.telemetry.update_power_config(updates)
        with self.lock:
            self.config["power_meter"] = cleaned
            self.save_config()
        return cleaned

    def reset_power_session(self) -> None:
        self.telemetry.reset_power_session()

    def shutdown_telemetry(self) -> None:
        try:
            self.telemetry.stop()
        except Exception:
            pass

    def _parse_llamacpp_log_metrics(self) -> Dict:
        metrics: Dict = {"prompt_tps": None, "eval_tps": None, "prompt_tokens": 0, "eval_tokens": 0}
        log_path = LOGS_DIR / "llamacpp.log"
        if not log_path.is_file():
            return metrics
        try:
            sz = log_path.stat().st_size
            with open(log_path, "rb") as f:
                if sz > 16384:
                    f.seek(sz - 16384)
                txt = f.read().decode("utf-8", errors="replace")
            for ln in reversed(txt.splitlines()):
                if metrics["eval_tps"] is None:
                    m_eval = re.search(
                        r"(?<!prompt )\beval time\s*=.*?/\s*(\d+)\s+(?:tokens|runs)\s*\(.*?,\s*([\d.]+)\s+tokens per second",
                        ln,
                    )
                    if m_eval:
                        metrics["eval_tokens"] = int(m_eval.group(1))
                        metrics["eval_tps"] = round(float(m_eval.group(2)), 2)
                if metrics["prompt_tps"] is None:
                    m_prompt = re.search(
                        r"prompt eval time\s*=.*?/\s*(\d+)\s+tokens\s*\(.*?,\s*([\d.]+)\s+tokens per second",
                        ln,
                    )
                    if m_prompt:
                        metrics["prompt_tokens"] = int(m_prompt.group(1))
                        metrics["prompt_tps"] = round(float(m_prompt.group(2)), 2)
                if metrics["prompt_tps"] is not None and metrics["eval_tps"] is not None:
                    break
        except Exception:
            pass
        return metrics

    def get_llamacpp_status(self, use_cache: bool = True, port_map: Optional[Dict[int, Tuple[int, set]]] = None) -> Dict:
        if use_cache and self._llamacpp_status_cache:
            snap = json.loads(json.dumps(self._llamacpp_status_cache))
            rt = self.runtimes.get("llamacpp")
            if rt:
                snap["status"] = rt.status
                snap["pid"] = rt.pid
                snap["online"] = rt.status == "ONLINE"
                snap["uptime_sec"] = (
                    int(time.time() - rt.started_at)
                    if rt.started_at and rt.status in ("ONLINE", "STARTING")
                    else 0
                )
                snap["memory_mb"] = rt.memory_mb
                snap["memory_gb"] = round(rt.memory_mb / 1024.0, 2) if rt.memory_mb else 0.0
            snap["gpu"] = self.get_gpu_telemetry()
            return snap
        return self._compute_llamacpp_status(port_map=port_map)

    def _compute_llamacpp_status(self, port_map: Optional[Dict[int, Tuple[int, set]]] = None) -> Dict:
        mcfg = self.config.get("ai_models", {}).get("llamacpp", {})
        port = int(mcfg.get("port", 8080))
        rt = self.runtimes.get("llamacpp") or ServiceRuntime("llamacpp", log_file_path=LOGS_DIR / "llamacpp.log")
        if port_map is not None:
            pid = port_map[port][0] if port in port_map else None
        else:
            pid = self.find_listening_pid_on_port(port)
        health_ok = False
        active_model = ""
        loaded_ctx = int(mcfg.get("ctx_size", 65536))
        slots_info: List[Dict] = []

        if pid is not None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.8) as resp:
                    health_ok = resp.status == 200
            except Exception:
                health_ok = False
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=0.8) as resp:
                    mdata = json.loads(resp.read().decode("utf-8"))
                    if mdata.get("data"):
                        active_model = str(mdata["data"][0].get("id", ""))
            except Exception:
                pass
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/props", timeout=0.8) as resp:
                    pdata = json.loads(resp.read().decode("utf-8"))
                    dgs = pdata.get("default_generation_settings") or {}
                    if isinstance(dgs, dict) and dgs.get("n_ctx"):
                        loaded_ctx = int(dgs["n_ctx"])
                    if not active_model and pdata.get("model_path"):
                        active_model = Path(str(pdata["model_path"])).name
            except Exception:
                pass
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/slots", timeout=0.8) as resp:
                    sdata = json.loads(resp.read().decode("utf-8"))
                    if isinstance(sdata, list):
                        slots_info = [
                            {
                                "id": sl.get("id", idx),
                                "is_processing": bool(sl.get("is_processing", False)),
                                "n_ctx": sl.get("n_ctx", loaded_ctx),
                            }
                            for idx, sl in enumerate(sdata)
                        ]
            except Exception:
                pass

        vm = psutil.virtual_memory()
        gpu = self.get_gpu_telemetry()
        log_metrics = self._parse_llamacpp_log_metrics()
        if pid is not None and (log_metrics.get("prompt_tps") is None or log_metrics.get("eval_tps") is None):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=0.6) as resp:
                    m_txt = resp.read().decode("utf-8", errors="replace")
                for ln in m_txt.splitlines():
                    if ln.startswith("llamacpp:prompt_tokens_seconds "):
                        val = float(ln.split()[-1])
                        if val > 0:
                            log_metrics["prompt_tps"] = round(val, 2)
                    elif ln.startswith("llamacpp:predicted_tokens_seconds "):
                        val = float(ln.split()[-1])
                        if val > 0:
                            log_metrics["eval_tps"] = round(val, 2)
            except Exception:
                pass
        uptime_sec = int(time.time() - rt.started_at) if rt.started_at and rt.status in ("ONLINE", "STARTING") else 0

        status_str = rt.status
        if pid is not None and health_ok:
            status_str = "ONLINE"
        elif pid is not None or rt.status == "STARTING":
            status_str = "STARTING"

        result = {
            "online": pid is not None and health_ok,
            "status": status_str,
            "pid": pid or rt.pid,
            "port": port,
            "uptime_sec": uptime_sec,
            "memory_mb": rt.memory_mb,
            "memory_gb": round(rt.memory_mb / 1024.0, 2) if rt.memory_mb else 0.0,
            "sys_ram_used_gb": round((vm.total - vm.available) / (1024 ** 3), 2),
            "sys_ram_total_gb": round(vm.total / (1024 ** 3), 2),
            "gpu": gpu,
            "active_model": active_model or str(mcfg.get("alias") or Path(str(mcfg.get("model_path", ""))).name),
            "loaded_ctx": loaded_ctx,
            "slots": slots_info,
            "metrics": log_metrics,
            "available_models": self.list_gguf_models(),
            "config": {
                "model_path": str(mcfg.get("model_path", "")),
                "alias": str(mcfg.get("alias", "Qwen3.6-35B-A3B")),
                "ctx_size": int(mcfg.get("ctx_size", 65536)),
                "kv_type": str(mcfg.get("kv_type", "q8_0")),
                "fit_target": int(mcfg.get("fit_target", 512)),
                "no_mmproj": bool(mcfg.get("no_mmproj", True)),
                "reasoning": str(mcfg.get("reasoning", "off")),
                "auto_start": bool(mcfg.get("auto_start", True)),
            },
            "webui_url": f"http://127.0.0.1:{port}",
        }
        self._llamacpp_status_cache = result
        self._llamacpp_cache_ts = time.time()
        return json.loads(json.dumps(result))

    def update_llamacpp_config(self, updates: Dict, restart: bool = True) -> Tuple[bool, str]:
        with self.lock:
            mcfg = self.config.setdefault("ai_models", {}).setdefault("llamacpp", {})
            if "model_path" in updates and updates["model_path"]:
                mp = str(updates["model_path"]).strip()
                if not os.path.isfile(mp):
                    return False, f"Model file not found: {mp}"
                mcfg["model_path"] = mp
                if not updates.get("alias"):
                    stem = Path(mp).stem
                    mcfg["alias"] = re.sub(r"-(UD-)?(IQ\d|Q\d).*$", "", stem) or stem
            if "alias" in updates and updates["alias"]:
                mcfg["alias"] = str(updates["alias"]).strip()
            if "ctx_size" in updates:
                mcfg["ctx_size"] = max(4096, int(updates["ctx_size"]))
            if "kv_type" in updates and updates["kv_type"]:
                mcfg["kv_type"] = str(updates["kv_type"]).strip()
            if "fit_target" in updates:
                mcfg["fit_target"] = max(128, int(updates["fit_target"]))
            if "no_mmproj" in updates:
                mcfg["no_mmproj"] = bool(updates["no_mmproj"])
            if "reasoning" in updates and updates["reasoning"] in ("off", "auto", "on"):
                mcfg["reasoning"] = str(updates["reasoning"]).strip().lower()
            if "auto_start" in updates:
                mcfg["auto_start"] = bool(updates["auto_start"])
            mcfg["subtitle"] = (
                f"{mcfg.get('alias', 'Local MoE')} ({int(mcfg.get('ctx_size', 65536)) // 1024}K • "
                f"KV {mcfg.get('kv_type', 'q8_0')} • Fit {mcfg.get('fit_target', 512)} MiB)"
            )
            self.save_config()
            self._gguf_cache_ts = 0.0
            self._llamacpp_cache_ts = 0.0

        if restart:
            self.restart_service("llamacpp")
            return True, "Saved llama.cpp config & restarting server..."
        threading.Thread(target=self._compute_llamacpp_status, daemon=True).start()
        return True, "Saved llama.cpp config."

    def run_llamacpp_test(self, prompt: str, max_tokens: int = 128) -> Dict:
        mcfg = self.config.get("ai_models", {}).get("llamacpp", {})
        port = int(mcfg.get("port", 8080))
        model_id = str(mcfg.get("alias", "Qwen3.6-35B-A3B"))
        t0 = time.time()
        try:
            payload = {
                "model": model_id,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max(16, min(1024, int(max_tokens))),
                "temperature": 0.2,
                "stream": False,
                "chat_template_kwargs": {"enable_thinking": False},
            }
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            elapsed_ms = int((time.time() - t0) * 1000)
            msg = (data.get("choices") or [{}])[0].get("message") or {}
            timings = data.get("timings") or {}
            return {
                "ok": True,
                "elapsed_ms": elapsed_ms,
                "prompt_tps": round(float(timings.get("prompt_per_second", 0.0)), 2) if timings else None,
                "eval_tps": round(float(timings.get("predicted_per_second", 0.0)), 2) if timings else None,
                "content": (msg.get("content") or msg.get("reasoning_content") or "").strip(),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc), "elapsed_ms": int((time.time() - t0) * 1000)}

    def test_qwen_tts_voice(self, text: str = "Qwen3-TTS GPU neural voice test successful.", voice: str = "ryan_documentary") -> Tuple[bool, str]:
        ensured = self.ensure_service_running("qwen3_tts", wait_ready_s=25.0)
        port = int(ensured.get("port") or self.config.get("ai_models", {}).get("qwen3_tts", {}).get("port", 8880))
        if not ensured.get("ready") and self.find_listening_pid_on_port(port) is None:
            return False, f"Failed to start Qwen3-TTS server on port {port}."

        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/audio/speech",
                data=json.dumps({"model": "qwen3-tts-0.6b", "input": text, "voice": voice, "response_format": "wav"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=120.0) as resp:
                data = resp.read()
                latency_ms = int((time.time() - t0) * 1000)
                if resp.status == 200 and len(data) > 500:
                    return True, f"Generated {len(data)} bytes WAV in {latency_ms}ms ({voice})"
                return False, f"HTTP status {resp.status}"
        except Exception as exc:
            return False, f"Speech test error: {exc}"

    # ------------------------------------------------------------------
    # Background Telemetry & Health Monitor Loop
    # ------------------------------------------------------------------
    def _monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                port_map = self._refresh_telemetry()
                if (time.time() - self._llamacpp_cache_ts) >= 3.0 or not self._llamacpp_status_cache:
                    self._compute_llamacpp_status(port_map=port_map)
            except Exception:
                pass
            if self._stop_event.wait(1.5):
                break

    def _refresh_telemetry(self) -> Dict[int, Tuple[int, set]]:
        port_map = self._snapshot_listening_ports()
        all_items = {**self.config["services"], **self.config.get("ai_models", {})}
        active_ports = set()

        for item_id, scfg in all_items.items():
            port = int(scfg["port"])
            active_ports.add(port)
            rt = self.runtimes.get(item_id)
            if not rt or rt.status == "STOPPING":
                continue

            entry = port_map.get(port)
            listening_pid = entry[0] if entry else None

            if listening_pid is not None:
                rt.status = "ONLINE"
                rt.pid = listening_pid
                self._ensure_tailscale_bridge(port, port_map=port_map)
                if rt.started_at is None:
                    try:
                        rt.started_at = psutil.Process(listening_pid).create_time()
                    except Exception:
                        rt.started_at = time.time()

                metrics = self.telemetry.get_managed_metrics(item_id)
                if metrics:
                    rt.cpu_percent = float(metrics.get("cpu_percent", 0.0))
                    rt.memory_mb = float(metrics.get("memory_mb", 0.0))
                    rt.commit_mb = float(metrics.get("commit_mb", 0.0))
                    rt.vram_mb = float(metrics.get("vram_mb", 0.0))
                    rt.gpu_shared_mb = float(metrics.get("gpu_shared_mb", 0.0))
                    rt.gpu_percent = float(metrics.get("gpu_percent", 0.0))
                    rt.est_watts = float(metrics.get("est_watts", 0.0))
                else:
                    try:
                        proc = psutil.Process(listening_pid)
                        mem_bytes = proc.memory_info().rss
                        for child in proc.children(recursive=True):
                            try:
                                mem_bytes += child.memory_info().rss
                            except Exception:
                                pass
                        rt.memory_mb = round(mem_bytes / (1024 * 1024), 1)
                    except Exception:
                        pass
            else:
                if rt.process is not None and rt.process.poll() is None:
                    rt.status = "STARTING"
                    rt.pid = rt.process.pid
                    metrics = self.telemetry.get_managed_metrics(item_id)
                    if metrics:
                        rt.cpu_percent = float(metrics.get("cpu_percent", 0.0))
                        rt.memory_mb = float(metrics.get("memory_mb", 0.0))
                        rt.commit_mb = float(metrics.get("commit_mb", 0.0))
                        rt.vram_mb = float(metrics.get("vram_mb", 0.0))
                        rt.gpu_shared_mb = float(metrics.get("gpu_shared_mb", 0.0))
                        rt.gpu_percent = float(metrics.get("gpu_percent", 0.0))
                        rt.est_watts = float(metrics.get("est_watts", 0.0))
                    else:
                        try:
                            proc = psutil.Process(rt.process.pid)
                            rt.memory_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
                        except Exception:
                            pass
                else:
                    if port in self._tailscale_proxies:
                        self._close_tailscale_bridge(port)
                    if rt.status in ("ONLINE", "STARTING"):
                        exit_code = rt.process.poll() if rt.process else None
                        if exit_code not in (0, None):
                            rt.status = "ERROR"
                            rt.last_error = f"Exited with code {exit_code}"
                        else:
                            rt.status = "STOPPED"
                    rt.pid = None
                    rt.process = None
                    rt.started_at = None
                    rt.cpu_percent = 0.0
                    rt.memory_mb = 0.0
                    rt.commit_mb = 0.0
                    rt.vram_mb = 0.0
                    rt.gpu_shared_mb = 0.0
                    rt.gpu_percent = 0.0
                    rt.est_watts = 0.0

        # Release any leftover Tailscale bridges whose ports are no longer listening
        for proxied_port in list(self._tailscale_proxies.keys()):
            if proxied_port not in port_map or proxied_port not in active_ports:
                self._close_tailscale_bridge(proxied_port)

        return port_map

    def get_snapshot(self) -> Dict:
        services_out = []
        online_count = 0
        for sid, scfg in self.config["services"].items():
            rt = self.runtimes[sid]
            if rt.status == "ONLINE":
                online_count += 1
            uptime_sec = int(time.time() - rt.started_at) if rt.started_at and rt.status in ("ONLINE", "STARTING") else 0
            services_out.append({
                "id": sid,
                "name": scfg["name"],
                "subtitle": scfg["subtitle"],
                "workdir": scfg["workdir"],
                "port": int(scfg["port"]),
                "auto_start": bool(scfg.get("auto_start", False)),
                "accent": scfg.get("accent", "#3b82f6"),
                "status": rt.status,
                "pid": rt.pid,
                "uptime_sec": uptime_sec,
                "cpu_percent": rt.cpu_percent,
                "memory_mb": rt.memory_mb,
                "commit_mb": rt.commit_mb,
                "vram_mb": rt.vram_mb,
                "gpu_shared_mb": rt.gpu_shared_mb,
                "gpu_percent": rt.gpu_percent,
                "est_watts": rt.est_watts,
                "last_error": rt.last_error,
                "dashboard_url": self.get_dashboard_url(sid),
            })

        # AI Models Snapshot
        ai_models_out = []
        for mid, mcfg in self.config.get("ai_models", {}).items():
            rt = self.runtimes[mid]
            uptime_sec = int(time.time() - rt.started_at) if rt.started_at and rt.status in ("ONLINE", "STARTING") else 0
            ai_models_out.append({
                "id": mid,
                "name": mcfg["name"],
                "subtitle": mcfg["subtitle"],
                "workdir": mcfg.get("workdir", ""),
                "port": int(mcfg["port"]),
                "auto_start": bool(mcfg.get("auto_start", False)),
                "accent": mcfg.get("accent", "#ec4899"),
                "status": rt.status,
                "pid": rt.pid,
                "uptime_sec": uptime_sec,
                "cpu_percent": rt.cpu_percent,
                "memory_mb": rt.memory_mb,
                "commit_mb": rt.commit_mb,
                "vram_mb": rt.vram_mb,
                "gpu_shared_mb": rt.gpu_shared_mb,
                "gpu_percent": rt.gpu_percent,
                "est_watts": rt.est_watts,
                "last_error": rt.last_error,
                "dashboard_url": self.get_dashboard_url(mid),
            })

        llamacpp_status = self.get_llamacpp_status(use_cache=True)

        return {
            "run_hub_on_startup": bool(self.config.get("run_hub_on_startup", True)),
            "online_count": online_count,
            "total_count": len(services_out),
            "tailscale_ip": self.tailscale_ip or "Not detected",
            "services": services_out,
            "ai_models": ai_models_out,
            "llamacpp": llamacpp_status,
            "system": self.telemetry.get_system_snapshot(),
            "power": self.telemetry.get_power_snapshot(),
        }
