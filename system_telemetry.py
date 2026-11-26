import atexit
import ctypes
import json
import os
import re
import subprocess
import threading
import time
import winreg
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional, Set, Tuple

import psutil

CREATE_NO_WINDOW = 0x08000000

PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2

_PID_RE = re.compile(r"pid_(\d+)_", re.IGNORECASE)

_AI_MODEL_EXES = (
    "llama-server",
    "llama-cli",
    "ollama_llama_server",
    "ollama",
    "koboldcpp",
    "whisper",
    "comfyui",
    "lmstudio",
)

_AI_PROJECT_HINTS = (
    r"e:\unity\ai_workspace",
    r"e:\ai-agent",
    r"d:\autoposter",
    r"d:\autoclipper",
    r"\autoclipper",
    r"moneyprinterturbo",
    r"e:\llama-cpp",
    r".gemini\antigravity\scratch",
)

_FRIENDLY_APP_NAMES = {
    "brave.exe": "Brave Browser",
    "chrome.exe": "Google Chrome",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Mozilla Firefox",
    "discord.exe": "Discord",
    "antigravity.exe": "Antigravity IDE",
    "code.exe": "VS Code",
    "steam.exe": "Steam",
    "steamwebhelper.exe": "Steam",
    "epicgameslauncher.exe": "Epic Games Launcher",
    "epicwebhelper.exe": "Epic Games Launcher",
    "explorer.exe": "Windows Explorer",
    "razerappengine.exe": "Razer App Engine",
    "lghub_system_tray.exe": "Logitech G HUB",
    "lghub_agent.exe": "Logitech G HUB",
    "lghub.exe": "Logitech G HUB",
    "msedgewebview2.exe": "Edge WebView2",
    "dwm.exe": "Desktop Window Manager",
    "searchhost.exe": "Windows Search",
    "phoneexperiencehost.exe": "Phone Link",
}


def _read_cpu_brand() -> str:
    try:
        key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            cleaned = re.sub(r"\s+", " ", str(val)).strip()
            if cleaned:
                return cleaned
    except Exception:
        pass
    return "CPU"


class _NvmlUtil(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvmlMem(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class _NvmlReader:
    """Thread-safe 64-bit safe ctypes wrapper for NVIDIA NVML with nvidia-smi fallback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._lib = None
        self._initialized = False
        self._handle = None
        self._gpu_name = "NVIDIA GPU"
        self._smi_cache: Tuple[float, Dict] = (0.0, {})
        self._init_nvml()

    def _init_nvml(self) -> bool:
        if self._initialized and self._handle:
            return True
        candidates = [
            "nvml.dll",
            r"C:\Windows\System32\nvml.dll",
            r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll",
        ]
        for dll_path in candidates:
            try:
                lib = ctypes.WinDLL(dll_path)
                lib.nvmlInit_v2.argtypes = []
                lib.nvmlInit_v2.restype = ctypes.c_int
                lib.nvmlShutdown.argtypes = []
                lib.nvmlShutdown.restype = ctypes.c_int
                lib.nvmlDeviceGetHandleByIndex_v2.argtypes = [
                    ctypes.c_uint,
                    ctypes.POINTER(ctypes.c_void_p),
                ]
                lib.nvmlDeviceGetHandleByIndex_v2.restype = ctypes.c_int
                lib.nvmlDeviceGetName.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_char_p,
                    ctypes.c_uint,
                ]
                lib.nvmlDeviceGetName.restype = ctypes.c_int
                lib.nvmlDeviceGetPowerUsage.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_uint),
                ]
                lib.nvmlDeviceGetPowerUsage.restype = ctypes.c_int
                lib.nvmlDeviceGetPowerManagementLimit.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_uint),
                ]
                lib.nvmlDeviceGetPowerManagementLimit.restype = ctypes.c_int
                lib.nvmlDeviceGetTemperature.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint,
                    ctypes.POINTER(ctypes.c_uint),
                ]
                lib.nvmlDeviceGetTemperature.restype = ctypes.c_int
                lib.nvmlDeviceGetUtilizationRates.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(_NvmlUtil),
                ]
                lib.nvmlDeviceGetUtilizationRates.restype = ctypes.c_int
                lib.nvmlDeviceGetMemoryInfo.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(_NvmlMem),
                ]
                lib.nvmlDeviceGetMemoryInfo.restype = ctypes.c_int

                if lib.nvmlInit_v2() != 0:
                    continue
                handle = ctypes.c_void_p()
                if lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle)) != 0 or not handle.value:
                    try:
                        lib.nvmlShutdown()
                    except Exception:
                        pass
                    continue

                name_buf = ctypes.create_string_buffer(96)
                if lib.nvmlDeviceGetName(handle, name_buf, 96) == 0:
                    self._gpu_name = name_buf.value.decode("utf-8", errors="replace").strip() or "NVIDIA GPU"

                self._lib = lib
                self._handle = handle
                self._initialized = True
                return True
            except Exception:
                continue
        return False

    def read(self) -> Dict:
        with self._lock:
            if not self._initialized:
                self._init_nvml()

            if self._initialized and self._lib and self._handle:
                try:
                    lib = self._lib
                    h = self._handle

                    mw = ctypes.c_uint(0)
                    rc_p = lib.nvmlDeviceGetPowerUsage(h, ctypes.byref(mw))
                    if rc_p != 0:
                        # Retry init once in case driver reset or sleep/resume invalidated handle
                        self.close_unlocked()
                        if self._init_nvml():
                            lib = self._lib
                            h = self._handle
                            rc_p = lib.nvmlDeviceGetPowerUsage(h, ctypes.byref(mw))

                    limit_mw = ctypes.c_uint(0)
                    rc_lim = lib.nvmlDeviceGetPowerManagementLimit(h, ctypes.byref(limit_mw))

                    temp = ctypes.c_uint(0)
                    rc_t = lib.nvmlDeviceGetTemperature(h, 0, ctypes.byref(temp))

                    util = _NvmlUtil()
                    rc_u = lib.nvmlDeviceGetUtilizationRates(h, ctypes.byref(util))

                    mem = _NvmlMem()
                    rc_m = lib.nvmlDeviceGetMemoryInfo(h, ctypes.byref(mem))

                    if rc_m == 0 or rc_u == 0 or rc_p == 0:
                        vram_used = int(mem.used // (1024 * 1024)) if rc_m == 0 else 0
                        vram_total = int(mem.total // (1024 * 1024)) if rc_m == 0 and mem.total > 0 else 4096
                        power_w = round(mw.value / 1000.0, 2) if rc_p == 0 else None
                        power_limit_w = round(limit_mw.value / 1000.0, 1) if rc_lim == 0 and limit_mw.value > 0 else 75.0
                        return {
                            "name": self._gpu_name,
                            "vram_used_mb": vram_used,
                            "vram_total_mb": vram_total,
                            "gpu_util": int(util.gpu) if rc_u == 0 else 0,
                            "mem_util": int(util.memory) if rc_u == 0 else 0,
                            "temp_c": int(temp.value) if rc_t == 0 else 0,
                            "power_w": power_w,
                            "power_limit_w": power_limit_w,
                            "power_source": "NVIDIA NVML" if power_w is not None else "unavailable",
                        }
                except Exception:
                    self.close_unlocked()

            return self._read_nvidia_smi_fallback()

    def _read_nvidia_smi_fallback(self) -> Dict:
        now = time.time()
        last_ts, cached = self._smi_cache
        if (now - last_ts) < 2.2 and cached:
            return cached

        info: Dict = {
            "name": self._gpu_name or "GPU",
            "vram_used_mb": 0,
            "vram_total_mb": 4096,
            "gpu_util": 0,
            "mem_util": 0,
            "temp_c": 0,
            "power_w": None,
            "power_limit_w": 75.0,
            "power_source": "unavailable",
        }
        try:
            res = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,memory.used,memory.total,utilization.gpu,utilization.memory,temperature.gpu,power.draw,power.limit",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                creationflags=CREATE_NO_WINDOW,
                timeout=1.8,
            )
            if res.returncode == 0 and res.stdout.strip():
                parts = [x.strip() for x in res.stdout.strip().splitlines()[0].split(",")]
                if len(parts) >= 8:
                    def _flt(idx: int, default: Optional[float] = 0.0) -> Optional[float]:
                        try:
                            return float(parts[idx])
                        except Exception:
                            return default

                    p_draw = _flt(6, None)
                    p_lim = _flt(7, 75.0)
                    info = {
                        "name": parts[0] or "NVIDIA GPU",
                        "vram_used_mb": int(_flt(1, 0.0) or 0),
                        "vram_total_mb": int(_flt(2, 4096.0) or 4096),
                        "gpu_util": int(_flt(3, 0.0) or 0),
                        "mem_util": int(_flt(4, 0.0) or 0),
                        "temp_c": int(_flt(5, 0.0) or 0),
                        "power_w": round(p_draw, 2) if p_draw is not None else None,
                        "power_limit_w": round(p_lim, 1) if p_lim is not None else 75.0,
                        "power_source": "nvidia-smi" if p_draw is not None else "unavailable",
                    }
        except Exception:
            pass

        self._smi_cache = (now, info)
        return info

    def close_unlocked(self) -> None:
        if self._initialized and self._lib:
            try:
                self._lib.nvmlShutdown()
            except Exception:
                pass
        self._initialized = False
        self._handle = None

    def close(self) -> None:
        with self._lock:
            self.close_unlocked()


class _PdhFmtCounterValue(ctypes.Structure):
    _fields_ = [("CStatus", ctypes.c_ulong), ("doubleValue", ctypes.c_double)]


class _PdhFmtCounterValueItemW(ctypes.Structure):
    _fields_ = [("szName", ctypes.c_wchar_p), ("FmtValue", _PdhFmtCounterValue)]


class _PdhMonitor:
    """Thread-safe Windows PDH monitor for Intel RAPL energy/power & per-PID GPU VRAM/Engine."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pdh = None
        self._query = None
        self._c_pkg_power = None
        self._c_pp0_power = None
        self._c_gpu_ded = None
        self._c_gpu_shr = None
        self._c_gpu_eng = None
        self._available = False
        self._init_pdh()

    def _init_pdh(self) -> bool:
        self._close_unlocked()
        try:
            pdh = ctypes.WinDLL("pdh.dll")
            pdh.PdhOpenQueryW.argtypes = [
                ctypes.c_wchar_p,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            pdh.PdhOpenQueryW.restype = ctypes.c_ulong

            pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
            pdh.PdhCloseQuery.restype = ctypes.c_ulong

            pdh.PdhAddEnglishCounterW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_void_p),
            ]
            pdh.PdhAddEnglishCounterW.restype = ctypes.c_ulong

            pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            pdh.PdhCollectQueryData.restype = ctypes.c_ulong

            pdh.PdhGetFormattedCounterValue.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(_PdhFmtCounterValue),
            ]
            pdh.PdhGetFormattedCounterValue.restype = ctypes.c_ulong

            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.c_void_p,
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_ulong

            query = ctypes.c_void_p()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != 0 or not query.value:
                return False

            def _add(path: str) -> Optional[ctypes.c_void_p]:
                c = ctypes.c_void_p()
                rc = pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(c))
                return c if rc == 0 and c.value else None

            self._c_pkg_power = _add(r"\Energy Meter(RAPL_Package0_PKG)\Power")
            self._c_pp0_power = _add(r"\Energy Meter(RAPL_Package0_PP0)\Power")
            self._c_gpu_ded = _add(r"\GPU Process Memory(*)\Dedicated Usage")
            self._c_gpu_shr = _add(r"\GPU Process Memory(*)\Shared Usage")
            self._c_gpu_eng = _add(r"\GPU Engine(*)\Utilization Percentage")

            if not any([self._c_pkg_power, self._c_pp0_power, self._c_gpu_ded, self._c_gpu_shr, self._c_gpu_eng]):
                pdh.PdhCloseQuery(query)
                return False

            # Prime query so rate counters & array counters have initial baseline
            pdh.PdhCollectQueryData(query)
            self._pdh = pdh
            self._query = query
            self._available = True
            return True
        except Exception:
            self._close_unlocked()
            return False

    def _read_scalar(self, counter: Optional[ctypes.c_void_p]) -> Optional[float]:
        if not counter or not self._pdh:
            return None
        val = _PdhFmtCounterValue()
        rc = self._pdh.PdhGetFormattedCounterValue(counter, PDH_FMT_DOUBLE, None, ctypes.byref(val))
        if rc == 0 and val.CStatus == 0:
            return float(val.doubleValue)
        return None

    def _read_array(self, counter: Optional[ctypes.c_void_p]) -> List[Tuple[str, float]]:
        if not counter or not self._pdh:
            return []
        buf_sz = ctypes.c_ulong(0)
        item_cnt = ctypes.c_ulong(0)
        rc = self._pdh.PdhGetFormattedCounterArrayW(
            counter,
            PDH_FMT_DOUBLE,
            ctypes.byref(buf_sz),
            ctypes.byref(item_cnt),
            None,
        )
        if rc != PDH_MORE_DATA or buf_sz.value == 0:
            return []
        buf = ctypes.create_string_buffer(buf_sz.value)
        rc = self._pdh.PdhGetFormattedCounterArrayW(
            counter,
            PDH_FMT_DOUBLE,
            ctypes.byref(buf_sz),
            ctypes.byref(item_cnt),
            buf,
        )
        if rc != 0:
            return []
        items = ctypes.cast(buf, ctypes.POINTER(_PdhFmtCounterValueItemW))
        out: List[Tuple[str, float]] = []
        for i in range(item_cnt.value):
            if items[i].FmtValue.CStatus == 0 and items[i].szName:
                out.append((items[i].szName, float(items[i].FmtValue.doubleValue)))
        return out

    def sample(self) -> Dict:
        with self._lock:
            empty = {
                "cpu_pkg_w": None,
                "cpu_cores_w": None,
                "pid_vram_mb": {},
                "pid_gpu_shared_mb": {},
                "pid_gpu_util": {},
            }
            if not self._available or not self._query or not self._pdh:
                if not self._init_pdh():
                    return empty

            rc = self._pdh.PdhCollectQueryData(self._query)
            if rc != 0:
                if not self._init_pdh():
                    return empty
                rc = self._pdh.PdhCollectQueryData(self._query)
                if rc != 0:
                    return empty

            pkg_mw = self._read_scalar(self._c_pkg_power)
            pp0_mw = self._read_scalar(self._c_pp0_power)

            cpu_pkg_w: Optional[float] = None
            if pkg_mw is not None:
                w = pkg_mw / 1000.0
                if 0.0 <= w < 400.0:
                    cpu_pkg_w = round(w, 2)

            cpu_cores_w: Optional[float] = None
            if pp0_mw is not None:
                w_cores = pp0_mw / 1000.0
                if 0.0 <= w_cores < 400.0:
                    cpu_cores_w = round(w_cores, 2)

            pid_vram_mb: Dict[int, float] = {}
            for name, val in self._read_array(self._c_gpu_ded):
                if val <= 0:
                    continue
                m = _PID_RE.search(name)
                if m:
                    pid = int(m.group(1))
                    pid_vram_mb[pid] = pid_vram_mb.get(pid, 0.0) + val / (1024.0 * 1024.0)

            pid_gpu_shared_mb: Dict[int, float] = {}
            for name, val in self._read_array(self._c_gpu_shr):
                if val <= 0:
                    continue
                m = _PID_RE.search(name)
                if m:
                    pid = int(m.group(1))
                    pid_gpu_shared_mb[pid] = pid_gpu_shared_mb.get(pid, 0.0) + val / (1024.0 * 1024.0)

            pid_gpu_util: Dict[int, float] = {}
            for name, val in self._read_array(self._c_gpu_eng):
                if val <= 0:
                    continue
                m = _PID_RE.search(name)
                if m:
                    pid = int(m.group(1))
                    pid_gpu_util[pid] = min(100.0, pid_gpu_util.get(pid, 0.0) + val)

            return {
                "cpu_pkg_w": cpu_pkg_w,
                "cpu_cores_w": cpu_cores_w,
                "pid_vram_mb": pid_vram_mb,
                "pid_gpu_shared_mb": pid_gpu_shared_mb,
                "pid_gpu_util": pid_gpu_util,
            }

    def _close_unlocked(self) -> None:
        if self._query and self._pdh:
            try:
                self._pdh.PdhCloseQuery(self._query)
            except Exception:
                pass
        self._query = None
        self._c_pkg_power = None
        self._c_pp0_power = None
        self._c_gpu_ded = None
        self._c_gpu_shr = None
        self._c_gpu_eng = None
        self._available = False

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()


class SystemTelemetryMonitor:
    """
    Continuous background monitor for CPU, RAM, GPU, top AI/system resource consumers,
    and an always-on calibrated PC power meter (Intel RAPL + NVIDIA NVML + system model).
    """

    SAMPLE_INTERVAL_SEC = 1.5
    HISTORY_MAX_POINTS = 120

    def __init__(
        self,
        base_dir: Path,
        power_config: Dict,
        get_managed_items: Callable[[], List[Dict]],
        on_log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.history_path = self.base_dir / "power_history.json"
        self.get_managed_items = get_managed_items
        self.on_log = on_log
        self._lock = threading.RLock()

        self.power_config = self._sanitize_power_config(power_config)
        self.cpu_name = _read_cpu_brand()
        self.logical_cpus = max(1, psutil.cpu_count(logical=True) or 1)
        self.physical_cores = psutil.cpu_count(logical=False) or self.logical_cpus

        self._nvml = _NvmlReader()
        self._pdh = _PdhMonitor()

        # Process cache for accurate cpu_percent(interval=None) across ticks
        self._proc_cache: Dict[int, Tuple[float, psutil.Process]] = {}

        # Prime psutil system counters using cpu_times delta (avoids 0.0% glitches)
        try:
            ct = psutil.cpu_times()
            self._last_cpu_total = float(sum(ct))
            self._last_cpu_idle = float(ct.idle)
        except Exception:
            self._last_cpu_total = 0.0
            self._last_cpu_idle = 0.0
        try:
            dio = psutil.disk_io_counters()
            self._last_disk_bytes = (dio.read_bytes + dio.write_bytes) if dio else 0
            self._last_disk_ts = time.time()
        except Exception:
            self._last_disk_bytes = 0
            self._last_disk_ts = time.time()

        # Energy & power tracking
        self._history_points: Deque[Dict] = deque(maxlen=self.HISTORY_MAX_POINTS)
        self._rolling_1m: Deque[Tuple[float, float]] = deque(maxlen=60)
        self._persistent = self._load_persistent_history()
        self._last_energy_ts = time.time()
        self._last_save_ts = time.time()

        self._session_started_at = time.time()
        self._session_wh = 0.0
        self._session_cpu_wh = 0.0
        self._session_gpu_wh = 0.0
        self._session_seconds = 0.0
        self._session_peak_w = 0.0
        self._session_min_w = 9999.0

        self._managed_metrics: Dict[str, Dict] = {}
        self._system_snapshot: Dict = self._empty_system_snapshot()
        self._power_snapshot: Dict = self._empty_power_snapshot()

        self._stop_event = threading.Event()
        atexit.register(self.stop)

        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    @staticmethod
    def _sanitize_power_config(raw: Optional[Dict]) -> Dict:
        src = raw or {}
        try:
            base_w = max(5.0, min(200.0, float(src.get("base_system_watts", 30.0))))
        except Exception:
            base_w = 30.0
        try:
            eff = max(0.60, min(0.98, float(src.get("psu_efficiency", 0.86))))
        except Exception:
            eff = 0.86
        try:
            cost = max(0.0, min(100.0, float(src.get("kwh_cost", 0.18))))
        except Exception:
            cost = 0.18
        currency = str(src.get("currency", "€") or "€").strip()[:4]
        fx = src.get("floating_x")
        fy = src.get("floating_y")
        return {
            "base_system_watts": round(base_w, 1),
            "psu_efficiency": round(eff, 3),
            "kwh_cost": round(cost, 4),
            "currency": currency,
            "show_floating_meter": bool(src.get("show_floating_meter", False)),
            "floating_x": int(fx) if isinstance(fx, (int, float)) else None,
            "floating_y": int(fy) if isinstance(fy, (int, float)) else None,
        }

    def update_power_config(self, updates: Dict) -> Dict:
        with self._lock:
            merged = dict(self.power_config)
            for k in (
                "base_system_watts",
                "psu_efficiency",
                "kwh_cost",
                "currency",
                "show_floating_meter",
                "floating_x",
                "floating_y",
            ):
                if k in updates:
                    merged[k] = updates[k]
            self.power_config = self._sanitize_power_config(merged)
            return dict(self.power_config)

    def reset_power_session(self) -> None:
        with self._lock:
            self._session_started_at = time.time()
            self._session_wh = 0.0
            self._session_cpu_wh = 0.0
            self._session_gpu_wh = 0.0
            self._session_seconds = 0.0
            self._session_peak_w = 0.0
            self._session_min_w = 9999.0

    def _empty_system_snapshot(self) -> Dict:
        vm = psutil.virtual_memory()
        return {
            "cpu_name": self.cpu_name,
            "cpu_percent": 0.0,
            "cpu_cores_physical": self.physical_cores,
            "cpu_cores_logical": self.logical_cpus,
            "cpu_freq_mhz": 0,
            "ram_used_gb": round((vm.total - vm.available) / (1024 ** 3), 2),
            "ram_total_gb": round(vm.total / (1024 ** 3), 2),
            "ram_percent": round(vm.percent, 1),
            "swap_used_gb": 0.0,
            "swap_total_gb": 0.0,
            "disk_mb_s": 0.0,
            "gpu": {
                "name": "NVIDIA GPU",
                "vram_used_mb": 0,
                "vram_total_mb": 4096,
                "gpu_util": 0,
                "mem_util": 0,
                "temp_c": 0,
                "power_w": None,
                "power_limit_w": 75.0,
                "power_source": "initializing",
            },
            "ai_totals": {
                "count": 0,
                "cpu_percent": 0.0,
                "memory_mb": 0.0,
                "commit_mb": 0.0,
                "vram_mb": 0.0,
                "gpu_percent": 0.0,
                "est_watts": 0.0,
            },
            "top_ai_consumer": None,
            "top_ai_consumers": [],
            "top_system_processes": [],
        }

    def _empty_power_snapshot(self) -> Dict:
        return {
            "wall_watts": 0.0,
            "wall_avg_1m": 0.0,
            "dc_total_watts": 0.0,
            "cpu_watts": 0.0,
            "cpu_cores_watts": 0.0,
            "gpu_watts": 0.0,
            "rest_watts": 30.0,
            "ram_active_watts": 0.0,
            "disk_active_watts": 0.0,
            "psu_loss_watts": 0.0,
            "cpu_power_source": "Initializing",
            "gpu_power_source": "Initializing",
            "sensor_summary": "Initializing...",
            "session": {
                "wh": 0.0,
                "kwh": 0.0,
                "cost": 0.0,
                "seconds": 0,
                "avg_watts": 0.0,
                "peak_watts": 0.0,
                "min_watts": 0.0,
            },
            "today": {
                "date": datetime.now().strftime("%Y-%m-%d"),
                "wh": 0.0,
                "kwh": 0.0,
                "cost": 0.0,
                "cpu_wh": 0.0,
                "gpu_wh": 0.0,
                "tracked_seconds": 0,
                "avg_watts": 0.0,
                "peak_watts": 0.0,
                "min_watts": 0.0,
            },
            "totals": {
                "last_7d_kwh": 0.0,
                "last_7d_cost": 0.0,
                "last_30d_kwh": 0.0,
                "last_30d_cost": 0.0,
                "all_time_kwh": 0.0,
                "all_time_cost": 0.0,
                "all_time_hours": 0.0,
                "est_monthly_kwh_24_7": 0.0,
                "est_monthly_cost_24_7": 0.0,
                "est_monthly_kwh_usage": 0.0,
                "est_monthly_cost_usage": 0.0,
            },
            "daily_history": [],
            "history": [],
            "config": dict(self.power_config),
        }

    def _load_persistent_history(self) -> Dict:
        default_data = {
            "version": 1,
            "all_time_wh": 0.0,
            "all_time_cpu_wh": 0.0,
            "all_time_gpu_wh": 0.0,
            "all_time_seconds": 0.0,
            "daily": {},
        }
        if not self.history_path.is_file():
            return default_data
        try:
            loaded = json.loads(self.history_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                default_data["all_time_wh"] = float(loaded.get("all_time_wh", 0.0) or 0.0)
                default_data["all_time_cpu_wh"] = float(loaded.get("all_time_cpu_wh", 0.0) or 0.0)
                default_data["all_time_gpu_wh"] = float(loaded.get("all_time_gpu_wh", 0.0) or 0.0)
                default_data["all_time_seconds"] = float(loaded.get("all_time_seconds", 0.0) or 0.0)
                if isinstance(loaded.get("daily"), dict):
                    default_data["daily"] = loaded["daily"]
        except Exception:
            pass
        return default_data

    def _save_persistent_history(self) -> None:
        with self._lock:
            # Prune daily entries older than 90 days
            cutoff = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
            daily = self._persistent.get("daily", {})
            keys_to_del = [k for k in daily.keys() if k < cutoff]
            for k in keys_to_del:
                daily.pop(k, None)
            payload = json.dumps(self._persistent, indent=2)

        tmp_path = self.history_path.with_suffix(".json.tmp")
        try:
            tmp_path.write_text(payload, encoding="utf-8")
            os.replace(tmp_path, self.history_path)
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except Exception:
                pass

    def _loop(self) -> None:
        try:
            self._sample_once()
        except Exception:
            pass
        while not self._stop_event.wait(self.SAMPLE_INTERVAL_SEC):
            try:
                self._sample_once()
            except Exception:
                pass

    def stop(self) -> None:
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        try:
            self._save_persistent_history()
        except Exception:
            pass
        try:
            self._pdh.close()
        except Exception:
            pass
        try:
            self._nvml.close()
        except Exception:
            pass

    def _get_cached_proc(self, pid: int, create_time: Optional[float] = None) -> Optional[psutil.Process]:
        cached = self._proc_cache.get(pid)
        if cached:
            ct, proc = cached
            if create_time is None or abs(ct - create_time) < 0.05:
                return proc
        try:
            proc = psutil.Process(pid)
            ct = create_time if create_time is not None else proc.create_time()
            proc.cpu_percent(interval=None)
            self._proc_cache[pid] = (ct, proc)
            return proc
        except Exception:
            self._proc_cache.pop(pid, None)
            return None

    @staticmethod
    def _extract_model_label(cmdline: List[str], fallback: str) -> str:
        alias_val = ""
        model_val = ""
        for idx, tok in enumerate(cmdline):
            low = tok.lower()
            if low in ("--alias", "-a") and idx + 1 < len(cmdline):
                alias_val = cmdline[idx + 1].strip()
            elif low in ("-m", "--model") and idx + 1 < len(cmdline):
                model_val = Path(cmdline[idx + 1].strip()).stem
        if alias_val:
            return alias_val
        if model_val:
            return re.sub(r"-(UD-)?(IQ\d|Q\d).*$", "", model_val) or model_val
        return fallback

    @staticmethod
    def _is_ai_model_exe(proc_name_low: str, cmd_low: str) -> bool:
        for exe in _AI_MODEL_EXES:
            if exe in proc_name_low:
                return True
        if "python" in proc_name_low and (
            "qwen_tts_server" in cmd_low
            or "kokoro_server" in cmd_low
            or "faster_whisper" in cmd_low
            or "vllm" in cmd_low
        ):
            return True
        return False

    def _sample_once(self) -> None:
        now = time.time()

        # 1. System CPU, RAM, Swap, Disk IO
        sys_cpu_pct = 0.0
        try:
            ct = psutil.cpu_times()
            cur_tot = float(sum(ct))
            cur_idle = float(ct.idle)
            dt_tot = cur_tot - self._last_cpu_total
            dt_idle = cur_idle - self._last_cpu_idle
            if dt_tot > 0.0:
                sys_cpu_pct = round(max(0.0, min(100.0, ((dt_tot - dt_idle) / dt_tot) * 100.0)), 1)
            self._last_cpu_total = cur_tot
            self._last_cpu_idle = cur_idle
        except Exception:
            sys_cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
        cpu_freq_mhz = 0
        try:
            cf = psutil.cpu_freq()
            if cf and cf.current:
                cpu_freq_mhz = int(round(cf.current))
        except Exception:
            pass

        vm = psutil.virtual_memory()
        ram_total_mb = vm.total / (1024.0 * 1024.0)
        ram_used_gb = (vm.total - vm.available) / (1024.0 * 1024.0 * 1024.0)
        ram_total_gb = vm.total / (1024.0 * 1024.0 * 1024.0)
        ram_percent = round(float(vm.percent), 1)

        swap_used_gb = 0.0
        swap_total_gb = 0.0
        try:
            sw = psutil.swap_memory()
            swap_used_gb = round(sw.used / (1024.0 ** 3), 2)
            swap_total_gb = round(sw.total / (1024.0 ** 3), 2)
        except Exception:
            pass

        disk_mb_s = 0.0
        try:
            dio = psutil.disk_io_counters()
            if dio:
                cur_bytes = dio.read_bytes + dio.write_bytes
                dt_disk = max(0.2, now - self._last_disk_ts)
                delta = max(0, cur_bytes - self._last_disk_bytes)
                disk_mb_s = round((delta / (1024.0 * 1024.0)) / dt_disk, 2)
                self._last_disk_bytes = cur_bytes
                self._last_disk_ts = now
        except Exception:
            pass

        # 2. Hardware Sensors: NVML + PDH (Intel RAPL & GPU per-PID)
        gpu = self._nvml.read()
        pdh_data = self._pdh.sample()
        pid_vram_mb: Dict[int, float] = pdh_data["pid_vram_mb"]
        pid_gpu_shared_mb: Dict[int, float] = pdh_data["pid_gpu_shared_mb"]
        pid_gpu_util: Dict[int, float] = pdh_data["pid_gpu_util"]

        # 3. Power Calculation
        with self._lock:
            pcfg = dict(self.power_config)

        if pdh_data["cpu_pkg_w"] is not None:
            cpu_watts = float(pdh_data["cpu_pkg_w"])
            cpu_power_source = "Intel RAPL"
        else:
            cpu_watts = round(12.0 + (sys_cpu_pct / 100.0) * 113.0, 2)
            cpu_power_source = "Estimated (CPU%)"

        cpu_cores_watts = (
            float(pdh_data["cpu_cores_w"])
            if pdh_data["cpu_cores_w"] is not None
            else round(cpu_watts * 0.85, 2)
        )

        if gpu.get("power_w") is not None:
            gpu_watts = float(gpu["power_w"])
            gpu_power_source = str(gpu.get("power_source", "NVIDIA NVML"))
        else:
            gpu_watts = round(7.0 + (float(gpu.get("gpu_util", 0)) / 100.0) * 68.0, 2)
            gpu_power_source = "Estimated (GPU%)"

        base_system_watts = float(pcfg["base_system_watts"])
        psu_efficiency = float(pcfg["psu_efficiency"])
        kwh_cost = float(pcfg["kwh_cost"])
        currency = str(pcfg["currency"])

        ram_active_w = round(ram_used_gb * 0.06, 2)
        disk_active_w = round(min(6.0, disk_mb_s * 0.015), 2)
        rest_watts = round(base_system_watts + ram_active_w + disk_active_w, 2)
        dc_total_watts = round(cpu_watts + gpu_watts + rest_watts, 2)
        wall_watts = round(dc_total_watts / psu_efficiency, 1)
        psu_loss_watts = round(wall_watts - dc_total_watts, 2)

        # 4. Snapshot all processes once (using cached psutil.Process for accurate CPU%)
        proc_info: Dict[int, Dict] = {}
        active_pids: Set[int] = set()
        children_map: Dict[int, List[int]] = {}

        for p in psutil.process_iter(["pid", "ppid", "name", "create_time"]):
            try:
                pid = p.info["pid"]
                if pid <= 4:
                    continue
                ppid = p.info.get("ppid") or 0
                ct = p.info.get("create_time")
                name = p.info.get("name") or f"pid_{pid}"
                active_pids.add(pid)
                children_map.setdefault(ppid, []).append(pid)

                cached_p = self._get_cached_proc(pid, ct)
                if cached_p is None:
                    continue

                raw_cpu = cached_p.cpu_percent(interval=None)
                cpu_pct = min(100.0, max(0.0, raw_cpu / self.logical_cpus))
                mi = cached_p.memory_info()
                rss_mb = mi.rss / (1024.0 * 1024.0)
                priv_bytes = getattr(mi, "private", getattr(mi, "pagefile", mi.rss))
                commit_mb = priv_bytes / (1024.0 * 1024.0)
                try:
                    cmdline = cached_p.cmdline() or []
                except Exception:
                    cmdline = []

                proc_info[pid] = {
                    "pid": pid,
                    "ppid": ppid,
                    "name": name,
                    "name_low": name.lower(),
                    "rss_mb": rss_mb,
                    "commit_mb": commit_mb,
                    "cpu_pct": cpu_pct,
                    "vram_mb": pid_vram_mb.get(pid, 0.0),
                    "gpu_shared_mb": pid_gpu_shared_mb.get(pid, 0.0),
                    "gpu_pct": pid_gpu_util.get(pid, 0.0),
                    "cmdline": cmdline,
                    "cmd_low": " ".join(cmdline).lower(),
                }
            except Exception:
                continue

        # Prune dead PIDs from cache
        for dead_pid in list(self._proc_cache.keys()):
            if dead_pid not in active_pids:
                self._proc_cache.pop(dead_pid, None)

        total_proc_cpu = sum(pi["cpu_pct"] for pi in proc_info.values())
        total_proc_gpu = sum(pi["gpu_pct"] for pi in proc_info.values())
        cpu_watt_denom = max(sys_cpu_pct, total_proc_cpu, 1.0)
        gpu_watt_denom = max(float(gpu.get("gpu_util", 0) or 0), total_proc_gpu, 1.0)

        def _expand_tree(seed_pids: Set[int]) -> Set[int]:
            visited: Set[int] = set()
            stack = [p for p in seed_pids if p and p in proc_info]
            while stack:
                cur = stack.pop()
                if cur in visited:
                    continue
                visited.add(cur)
                for ch in children_map.get(cur, []):
                    if ch not in visited and ch in proc_info:
                        stack.append(ch)
            return visited

        def _aggregate_pids(pids: Set[int]) -> Dict:
            cpu_sum = 0.0
            rss_sum = 0.0
            commit_sum = 0.0
            vram_sum = 0.0
            gshr_sum = 0.0
            gpu_sum = 0.0
            for pid in pids:
                pi = proc_info.get(pid)
                if not pi:
                    continue
                cpu_sum += pi["cpu_pct"]
                rss_sum += pi["rss_mb"]
                commit_sum += pi["commit_mb"]
                vram_sum += pi["vram_mb"]
                gshr_sum += pi["gpu_shared_mb"]
                gpu_sum += pi["gpu_pct"]

            cpu_sum = round(min(100.0, cpu_sum), 1)
            rss_sum = round(rss_sum, 1)
            commit_sum = round(commit_sum, 1)
            eff_ram = round(max(rss_sum, commit_sum), 1)
            vram_sum = round(vram_sum, 1)
            gshr_sum = round(gshr_sum, 1)
            gpu_sum = round(min(100.0, gpu_sum), 1)

            sys_gpu_pct = float(gpu.get("gpu_util", 0) or 0)
            vram_total_mb = max(1.0, float(gpu.get("vram_total_mb", 4096) or 4096))

            cpu_share = min(1.0, cpu_sum / cpu_watt_denom) if cpu_sum > 0 else 0.0
            if gpu_sum > 0:
                gpu_share = min(1.0, gpu_sum / gpu_watt_denom)
            elif vram_sum > 0 and sys_gpu_pct < 5.0:
                gpu_share = min(0.5, (vram_sum / vram_total_mb) * 0.5)
            else:
                gpu_share = 0.0
            est_watts = round(cpu_share * cpu_watts + gpu_share * gpu_watts, 1)

            ram_pct_of_sys = min(100.0, (eff_ram / max(ram_total_mb, 1.0)) * 100.0)
            vram_pct_of_gpu = min(100.0, (vram_sum / vram_total_mb) * 100.0)
            impact_score = round(
                min(100.0, ram_pct_of_sys * 0.40 + cpu_sum * 0.35 + max(vram_pct_of_gpu, gpu_sum) * 0.25),
                1,
            )
            return {
                "cpu_percent": cpu_sum,
                "memory_mb": rss_sum,
                "commit_mb": commit_sum,
                "effective_ram_mb": eff_ram,
                "vram_mb": vram_sum,
                "gpu_shared_mb": gshr_sum,
                "gpu_percent": gpu_sum,
                "est_watts": est_watts,
                "impact_score": impact_score,
                "pid_count": len(pids),
                "pids": sorted(pids),
            }

        # 5. Managed Services & AI Models Attribution
        managed_items = []
        try:
            managed_items = self.get_managed_items() or []
        except Exception:
            managed_items = []

        my_pid = os.getpid()
        managed_metrics: Dict[str, Dict] = {}
        ai_consumers: List[Dict] = []
        claimed_ai_pids: Set[int] = {my_pid}
        pid_to_ai_label: Dict[int, Tuple[str, str]] = {my_pid: ("Antigravity ServiceHub", "Hub")}

        for item in managed_items:
            iid = str(item.get("id", ""))
            name = str(item.get("name", iid))
            category = str(item.get("category", "AI App"))
            workdir_low = str(item.get("workdir", "")).lower()
            port_str = str(item.get("port", ""))
            l_pid = item.get("listening_pid")
            r_pids = [p for p in (item.get("root_pids") or []) if p and p != my_pid]

            seed_pids: Set[int] = set(r_pids)
            if l_pid and l_pid != my_pid:
                seed_pids.add(int(l_pid))
                l_info = proc_info.get(int(l_pid))
                if l_info:
                    ppid = l_info["ppid"]
                    if ppid and ppid != my_pid and ppid in proc_info:
                        p_info = proc_info[ppid]
                        p_cmd = p_info["cmd_low"]
                        p_name = p_info["name_low"]
                        if (
                            (workdir_low and workdir_low in p_cmd)
                            or (port_str and (f":{port_str}" in p_cmd or f" {port_str}" in p_cmd))
                            or (iid == "hermes" and "hermes" in p_name)
                            or (iid in p_cmd)
                        ):
                            seed_pids.add(ppid)

            tree_pids = _expand_tree(seed_pids)
            full_agg = _aggregate_pids(tree_pids)
            managed_metrics[iid] = {
                "cpu_percent": full_agg["cpu_percent"],
                "memory_mb": full_agg["memory_mb"],
                "commit_mb": full_agg["commit_mb"],
                "vram_mb": full_agg["vram_mb"],
                "gpu_shared_mb": full_agg["gpu_shared_mb"],
                "gpu_percent": full_agg["gpu_percent"],
                "est_watts": full_agg["est_watts"],
            }

            if not tree_pids:
                continue

            # Split out child AI models inside AI apps (e.g. AutoClipper's Qwen2.5-VL llama-server)
            submodel_pids: Set[int] = set()
            if category == "AI App":
                sub_roots: List[int] = []
                for pid in sorted(tree_pids):
                    pi = proc_info.get(pid)
                    if not pi:
                        continue
                    if self._is_ai_model_exe(pi["name_low"], pi["cmd_low"]):
                        sub_roots.append(pid)
                for sr in sub_roots:
                    if sr in submodel_pids:
                        continue
                    sub_tree = _expand_tree({sr})
                    submodel_pids.update(sub_tree)
                    sr_info = proc_info[sr]
                    model_lbl = self._extract_model_label(sr_info["cmdline"], sr_info["name"])
                    short_parent = name.split(" ")[0]
                    if "AutoClipper" in name:
                        short_parent = "AutoClipper"
                    elif "AutoPoster" in name:
                        short_parent = "AutoPoster"
                    display_lbl = f"{model_lbl} ({short_parent})"
                    sub_agg = _aggregate_pids(sub_tree)
                    ai_consumers.append({
                        "id": f"{iid}_model_{sr}",
                        "name": display_lbl,
                        "category": "AI Model",
                        "status": "ONLINE",
                        "is_ai": True,
                        **sub_agg,
                    })
                    for sp in sub_tree:
                        claimed_ai_pids.add(sp)
                        pid_to_ai_label[sp] = (display_lbl, "AI Model")

            app_only_pids = tree_pids - submodel_pids
            if app_only_pids:
                display_name = name
                if iid == "llamacpp":
                    # Show active model hint if running
                    for pid in app_only_pids:
                        pi = proc_info.get(pid)
                        if pi and "llama-server" in pi["name_low"]:
                            ml = self._extract_model_label(pi["cmdline"], "llama.cpp")
                            display_name = f"{ml} (llama.cpp)"
                            break
                app_agg = _aggregate_pids(app_only_pids)
                ai_consumers.append({
                    "id": iid,
                    "name": display_name,
                    "category": category,
                    "status": item.get("status", "ONLINE"),
                    "is_ai": True,
                    **app_agg,
                })
                for ap in app_only_pids:
                    claimed_ai_pids.add(ap)
                    pid_to_ai_label[ap] = (display_name, category)

        # Add ServiceHub itself as a clean Hub entry
        if my_pid in proc_info:
            hub_agg = _aggregate_pids({my_pid})
            ai_consumers.append({
                "id": "servicehub",
                "name": "Antigravity ServiceHub",
                "category": "Hub",
                "status": "ONLINE",
                "is_ai": True,
                **hub_agg,
            })

        # 6. Auto-discover unmanaged AI models & AI-made apps
        for pid, pi in list(proc_info.items()):
            if pid in claimed_ai_pids:
                continue
            p_name_low = pi["name_low"]
            cmd_low = pi["cmd_low"]

            if self._is_ai_model_exe(p_name_low, cmd_low):
                tree = _expand_tree({pid}) - claimed_ai_pids
                if not tree:
                    continue
                claimed_ai_pids.update(tree)
                lbl = self._extract_model_label(pi["cmdline"], pi["name"])
                agg = _aggregate_pids(tree)
                ai_consumers.append({
                    "id": f"unmanaged_model_{pid}",
                    "name": f"{lbl} (Local Model)",
                    "category": "AI Model",
                    "status": "ONLINE",
                    "is_ai": True,
                    **agg,
                })
                for tp in tree:
                    pid_to_ai_label[tp] = (f"{lbl} (Local Model)", "AI Model")
                continue

            if p_name_low in ("conhost.exe", "powershell.exe", "pwsh.exe", "cmd.exe", "windowsterminal.exe"):
                continue

            if any(hint in cmd_low for hint in _AI_PROJECT_HINTS):
                tree = _expand_tree({pid}) - claimed_ai_pids
                if not tree:
                    continue
                claimed_ai_pids.update(tree)
                script_hint = pi["name"]
                for tok in pi["cmdline"]:
                    if tok.endswith((".py", ".js", ".mjs", ".ts")):
                        script_hint = Path(tok).name
                        break
                lbl = f"AI App ({script_hint})"
                agg = _aggregate_pids(tree)
                ai_consumers.append({
                    "id": f"unmanaged_app_{pid}",
                    "name": lbl,
                    "category": "AI App",
                    "status": "ONLINE",
                    "is_ai": True,
                    **agg,
                })
                for tp in tree:
                    pid_to_ai_label[tp] = (lbl, "AI App")

        # Sort AI consumers by impact_score descending
        ai_consumers.sort(
            key=lambda x: (x["impact_score"], x["effective_ram_mb"], x["cpu_percent"]),
            reverse=True,
        )

        # Compute AI Totals (sum of AI Apps + AI Models + Hub)
        ai_totals = {
            "count": len(ai_consumers),
            "cpu_percent": round(min(100.0, sum(x["cpu_percent"] for x in ai_consumers)), 1),
            "memory_mb": round(sum(x["memory_mb"] for x in ai_consumers), 1),
            "commit_mb": round(sum(x["commit_mb"] for x in ai_consumers), 1),
            "vram_mb": round(sum(x["vram_mb"] for x in ai_consumers), 1),
            "gpu_percent": round(min(100.0, sum(x["gpu_percent"] for x in ai_consumers)), 1),
            "est_watts": round(sum(x["est_watts"] for x in ai_consumers), 1),
        }

        top_ai_candidates = [x for x in ai_consumers if x["category"] in ("AI Model", "AI App")]
        top_ai = top_ai_candidates[0] if top_ai_candidates else (ai_consumers[0] if ai_consumers else None)

        # 7. Group all PC processes into friendly top system processes (top 15)
        grouped_pids: Dict[str, Tuple[str, bool, Set[int]]] = {}
        for pid, pi in proc_info.items():
            if pid in pid_to_ai_label:
                lbl, cat = pid_to_ai_label[pid]
                key = f"ai::{lbl}"
                is_ai = True
            else:
                n_low = pi["name_low"]
                lbl = _FRIENDLY_APP_NAMES.get(n_low)
                if not lbl:
                    lbl = Path(pi["name"]).stem
                cat = "System"
                key = f"sys::{lbl.lower()}"
                is_ai = False
            if key not in grouped_pids:
                grouped_pids[key] = (lbl, is_ai, set())
            grouped_pids[key][2].add(pid)

        sys_consumers: List[Dict] = []
        for key, (lbl, is_ai, pids) in grouped_pids.items():
            agg = _aggregate_pids(pids)
            if agg["effective_ram_mb"] < 5.0 and agg["cpu_percent"] < 0.2 and agg["vram_mb"] < 1.0:
                continue
            cat = "System"
            if is_ai:
                # Find matching category
                for c in ai_consumers:
                    if c["name"] == lbl:
                        cat = c["category"]
                        break
            sys_consumers.append({
                "id": key,
                "name": lbl,
                "category": cat,
                "status": "ONLINE",
                "is_ai": is_ai,
                **agg,
            })

        sys_consumers.sort(
            key=lambda x: (x["impact_score"], x["effective_ram_mb"], x["cpu_percent"]),
            reverse=True,
        )
        top_system_processes = sys_consumers[:15]

        # 8. Integrate energy into session + persistent history (guarded against sleep/hibernation gaps)
        with self._lock:
            dt = now - self._last_energy_ts
            self._last_energy_ts = now
            today_key = datetime.now().strftime("%Y-%m-%d")
            day_rec = self._persistent["daily"].setdefault(
                today_key,
                {
                    "wh": 0.0,
                    "cpu_wh": 0.0,
                    "gpu_wh": 0.0,
                    "tracked_seconds": 0.0,
                    "peak_watts": 0.0,
                    "min_watts": 9999.0,
                },
            )

            if 0.0 < dt <= 15.0:
                dt_h = dt / 3600.0
                d_wh = wall_watts * dt_h
                d_cpu_wh = cpu_watts * dt_h
                d_gpu_wh = gpu_watts * dt_h

                self._session_wh += d_wh
                self._session_cpu_wh += d_cpu_wh
                self._session_gpu_wh += d_gpu_wh
                self._session_seconds += dt

                self._persistent["all_time_wh"] += d_wh
                self._persistent["all_time_cpu_wh"] += d_cpu_wh
                self._persistent["all_time_gpu_wh"] += d_gpu_wh
                self._persistent["all_time_seconds"] += dt

                day_rec["wh"] += d_wh
                day_rec["cpu_wh"] += d_cpu_wh
                day_rec["gpu_wh"] += d_gpu_wh
                day_rec["tracked_seconds"] += dt

            self._session_peak_w = max(self._session_peak_w, wall_watts)
            self._session_min_w = min(self._session_min_w, wall_watts)
            day_rec["peak_watts"] = max(float(day_rec.get("peak_watts", 0.0)), wall_watts)
            day_rec["min_watts"] = min(float(day_rec.get("min_watts", 9999.0)), wall_watts)

            self._rolling_1m.append((now, wall_watts))
            cutoff_1m = now - 60.0
            vals_1m = [w for ts_val, w in self._rolling_1m if ts_val >= cutoff_1m]
            wall_avg_1m = round(sum(vals_1m) / len(vals_1m), 1) if vals_1m else wall_watts

            self._history_points.append({
                "ts": int(now),
                "wall_w": wall_watts,
                "cpu_w": round(cpu_watts, 1),
                "gpu_w": round(gpu_watts, 1),
                "cpu_pct": sys_cpu_pct,
                "gpu_pct": int(gpu.get("gpu_util", 0)),
                "ram_pct": ram_percent,
            })

            # Summaries
            sess_avg_w = round((self._session_wh * 3600.0) / self._session_seconds, 1) if self._session_seconds > 1 else wall_watts
            sess_kwh = self._session_wh / 1000.0
            today_sec = float(day_rec.get("tracked_seconds", 0.0))
            today_wh = float(day_rec.get("wh", 0.0))
            today_kwh = today_wh / 1000.0
            today_avg_w = round((today_wh * 3600.0) / today_sec, 1) if today_sec > 1 else wall_watts

            # 7d, 30d, daily list
            d_7_cutoff = (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d")
            d_30_cutoff = (datetime.now() - timedelta(days=29)).strftime("%Y-%m-%d")
            last_7d_wh = 0.0
            last_30d_wh = 0.0
            active_days_30 = 0
            daily_list = []
            for d_str in sorted(self._persistent["daily"].keys(), reverse=True):
                dr = self._persistent["daily"][d_str]
                d_wh = float(dr.get("wh", 0.0))
                d_sec = float(dr.get("tracked_seconds", 0.0))
                if d_str >= d_7_cutoff:
                    last_7d_wh += d_wh
                if d_str >= d_30_cutoff:
                    last_30d_wh += d_wh
                    if d_sec >= 60.0:
                        active_days_30 += 1
                if len(daily_list) < 30:
                    d_avg_w = round((d_wh * 3600.0) / d_sec, 1) if d_sec > 1 else 0.0
                    d_min_w = float(dr.get("min_watts", 0.0))
                    if d_min_w >= 9000.0:
                        d_min_w = 0.0
                    daily_list.append({
                        "date": d_str,
                        "wh": round(d_wh, 2),
                        "kwh": round(d_wh / 1000.0, 4),
                        "cost": round((d_wh / 1000.0) * kwh_cost, 3),
                        "avg_watts": d_avg_w,
                        "peak_watts": round(float(dr.get("peak_watts", 0.0)), 1),
                        "min_watts": round(d_min_w, 1),
                        "tracked_seconds": int(d_sec),
                    })

            all_time_kwh = self._persistent["all_time_wh"] / 1000.0
            est_monthly_kwh_24_7 = round((today_avg_w * 730.0) / 1000.0, 2)
            if active_days_30 > 0:
                est_monthly_kwh_usage = round(((last_30d_wh / 1000.0) / active_days_30) * 30.0, 2)
            else:
                est_monthly_kwh_usage = round((today_avg_w * 12.0 * 30.0) / 1000.0, 2)

            self._managed_metrics = managed_metrics
            self._system_snapshot = {
                "cpu_name": self.cpu_name,
                "cpu_percent": sys_cpu_pct,
                "cpu_cores_physical": self.physical_cores,
                "cpu_cores_logical": self.logical_cpus,
                "cpu_freq_mhz": cpu_freq_mhz,
                "ram_used_gb": round(ram_used_gb, 2),
                "ram_total_gb": round(ram_total_gb, 2),
                "ram_percent": ram_percent,
                "swap_used_gb": swap_used_gb,
                "swap_total_gb": swap_total_gb,
                "disk_mb_s": disk_mb_s,
                "gpu": gpu,
                "ai_totals": ai_totals,
                "top_ai_consumer": top_ai,
                "top_ai_consumers": ai_consumers,
                "top_system_processes": top_system_processes,
            }
            self._power_snapshot = {
                "wall_watts": wall_watts,
                "wall_avg_1m": wall_avg_1m,
                "dc_total_watts": dc_total_watts,
                "cpu_watts": round(cpu_watts, 1),
                "cpu_cores_watts": round(cpu_cores_watts, 1),
                "gpu_watts": round(gpu_watts, 1),
                "rest_watts": round(rest_watts, 1),
                "ram_active_watts": ram_active_w,
                "disk_active_watts": disk_active_w,
                "psu_loss_watts": round(psu_loss_watts, 1),
                "cpu_power_source": cpu_power_source,
                "gpu_power_source": gpu_power_source,
                "sensor_summary": f"CPU: {cpu_power_source} • GPU: {gpu_power_source} • Platform: Calibrated Est.",
                "session": {
                    "wh": round(self._session_wh, 2),
                    "kwh": round(sess_kwh, 4),
                    "cost": round(sess_kwh * kwh_cost, 3),
                    "seconds": int(self._session_seconds),
                    "avg_watts": sess_avg_w,
                    "peak_watts": round(self._session_peak_w, 1),
                    "min_watts": round(self._session_min_w if self._session_min_w < 9000 else wall_watts, 1),
                },
                "today": {
                    "date": today_key,
                    "wh": round(today_wh, 2),
                    "kwh": round(today_kwh, 4),
                    "cost": round(today_kwh * kwh_cost, 3),
                    "cpu_wh": round(float(day_rec.get("cpu_wh", 0.0)), 2),
                    "gpu_wh": round(float(day_rec.get("gpu_wh", 0.0)), 2),
                    "tracked_seconds": int(today_sec),
                    "avg_watts": today_avg_w,
                    "peak_watts": round(float(day_rec.get("peak_watts", wall_watts)), 1),
                    "min_watts": round(float(day_rec.get("min_watts", wall_watts)) if float(day_rec.get("min_watts", 9999.0)) < 9000 else wall_watts, 1),
                },
                "totals": {
                    "last_7d_kwh": round(last_7d_wh / 1000.0, 3),
                    "last_7d_cost": round((last_7d_wh / 1000.0) * kwh_cost, 2),
                    "last_30d_kwh": round(last_30d_wh / 1000.0, 3),
                    "last_30d_cost": round((last_30d_wh / 1000.0) * kwh_cost, 2),
                    "all_time_kwh": round(all_time_kwh, 3),
                    "all_time_cost": round(all_time_kwh * kwh_cost, 2),
                    "all_time_hours": round(self._persistent["all_time_seconds"] / 3600.0, 2),
                    "est_monthly_kwh_24_7": est_monthly_kwh_24_7,
                    "est_monthly_cost_24_7": round(est_monthly_kwh_24_7 * kwh_cost, 2),
                    "est_monthly_kwh_usage": est_monthly_kwh_usage,
                    "est_monthly_cost_usage": round(est_monthly_kwh_usage * kwh_cost, 2),
                },
                "daily_history": daily_list,
                "history": list(self._history_points),
                "config": dict(pcfg),
            }

            should_save = (now - self._last_save_ts) >= 30.0
            if should_save:
                self._last_save_ts = now

        if should_save:
            self._save_persistent_history()

    def get_managed_metrics(self, item_id: str) -> Dict:
        with self._lock:
            return dict(self._managed_metrics.get(item_id, {}))

    def get_gpu_telemetry(self) -> Dict:
        with self._lock:
            return dict(self._system_snapshot.get("gpu", {}))

    def get_system_snapshot(self) -> Dict:
        with self._lock:
            return json.loads(json.dumps(self._system_snapshot))

    def get_power_snapshot(self) -> Dict:
        with self._lock:
            return json.loads(json.dumps(self._power_snapshot))
