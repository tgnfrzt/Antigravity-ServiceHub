import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import urllib.request
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image, ImageDraw
import pystray

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from service_manager import HUB_CONTROL_PORT, ServiceHubManager
from hub_web_server import start_hub_http_server


def notify_existing_instance() -> bool:
    """If ServiceHub is already running, tell it to show its window and return True."""
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{HUB_CONTROL_PORT}/api/show-window",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=0.8) as resp:
            if resp.status == 200:
                return True
    except Exception:
        pass
    return False


def create_tray_icon_image(online_count: int = 0) -> Image.Image:
    """Draws a crisp 64x64 system tray icon with status indicator."""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (4, 4, 60, 60),
        radius=14,
        fill=(15, 23, 42, 255),
        outline=(59, 130, 246, 255),
        width=3,
    )
    colors = [
        (16, 185, 129, 255) if online_count >= 1 else (100, 116, 139, 255),
        (59, 130, 246, 255) if online_count >= 2 else (100, 116, 139, 255),
        (245, 158, 11, 255) if online_count >= 3 else (100, 116, 139, 255),
        (168, 85, 247, 255) if online_count >= 4 else (100, 116, 139, 255),
    ]
    for idx, col in enumerate(colors):
        y = 14 + idx * 11
        draw.rounded_rectangle((16, y, 48, y + 6), radius=3, fill=col)
    return img


def format_uptime(seconds: int) -> str:
    if not seconds or seconds <= 0:
        return "—"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h}h {m}m"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def format_mb(mb: float) -> str:
    if not mb or mb <= 0:
        return "—"
    if mb >= 1024.0:
        return f"{mb / 1024.0:.2f} GB"
    return f"{mb:.0f} MB"


def format_duration_hm(seconds: int) -> str:
    if not seconds or seconds <= 0:
        return "0m"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    if h > 0:
        return f"{h}h {m}m"
    return f"{m}m"


class FloatingPowerWidget:
    """Always-on-top compact dark-mode mini power meter window."""

    WIDTH = 282
    HEIGHT = 98

    def __init__(self, app: "ServiceHubApp") -> None:
        self.app = app
        self.win: Optional[tk.Toplevel] = None
        self._drag_x = 0
        self._drag_y = 0
        self.lbl_wall: Optional[tk.Label] = None
        self.lbl_parts: Optional[tk.Label] = None
        self.lbl_today: Optional[tk.Label] = None
        self.canvas_spark: Optional[tk.Canvas] = None

    def is_visible(self) -> bool:
        return self.win is not None and bool(self.win.winfo_exists())

    def show(self) -> None:
        if self.is_visible():
            self.win.deiconify()
            self.win.lift()
            return

        win = tk.Toplevel(self.app.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.attributes("-alpha", 0.94)
        except Exception:
            pass
        win.configure(bg="#334155")

        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        pcfg = self.app.manager.config.get("power_meter", {})
        fx = pcfg.get("floating_x")
        fy = pcfg.get("floating_y")
        if isinstance(fx, (int, float)) and isinstance(fy, (int, float)):
            x = max(0, min(sw - self.WIDTH, int(fx)))
            y = max(0, min(sh - self.HEIGHT, int(fy)))
        else:
            x = max(0, sw - self.WIDTH - 20)
            y = max(0, sh - self.HEIGHT - 64)
        win.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")

        inner = tk.Frame(win, bg="#0b0f19", padx=10, pady=7)
        inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        top = tk.Frame(inner, bg="#0b0f19")
        top.pack(fill=tk.X)

        lbl_title = tk.Label(
            top,
            text="⚡ PC POWER",
            font=("Segoe UI", 8, "bold"),
            fg="#94a3b8",
            bg="#0b0f19",
        )
        lbl_title.pack(side=tk.LEFT)

        btn_close = tk.Label(
            top,
            text="✕",
            font=("Segoe UI", 9, "bold"),
            fg="#94a3b8",
            bg="#0b0f19",
            cursor="hand2",
            padx=3,
        )
        btn_close.pack(side=tk.RIGHT)
        btn_close.bind("<Button-1>", lambda e: self.app.set_floating_meter_visible(False))

        btn_open = tk.Label(
            top,
            text="↗",
            font=("Segoe UI", 9, "bold"),
            fg="#38bdf8",
            bg="#0b0f19",
            cursor="hand2",
            padx=4,
        )
        btn_open.pack(side=tk.RIGHT)
        btn_open.bind("<Button-1>", lambda e: self._open_power_tab())

        self.lbl_wall = tk.Label(
            top,
            text="~-- W",
            font=("Consolas", 13, "bold"),
            fg="#fbbf24",
            bg="#0b0f19",
        )
        self.lbl_wall.pack(side=tk.RIGHT, padx=(0, 8))

        self.lbl_parts = tk.Label(
            inner,
            text="CPU --W  •  GPU --W",
            font=("Consolas", 8),
            fg="#cbd5e1",
            bg="#0b0f19",
            anchor="w",
        )
        self.lbl_parts.pack(fill=tk.X, pady=(2, 2))

        bot = tk.Frame(inner, bg="#0b0f19")
        bot.pack(fill=tk.X)

        self.lbl_today = tk.Label(
            bot,
            text="Today: -- kWh  •  Peak --W",
            font=("Consolas", 8),
            fg="#94a3b8",
            bg="#0b0f19",
            anchor="w",
        )
        self.lbl_today.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.canvas_spark = tk.Canvas(
            bot,
            width=72,
            height=22,
            bg="#070a12",
            highlightthickness=1,
            highlightbackground="#1e293b",
        )
        self.canvas_spark.pack(side=tk.RIGHT, padx=(4, 0))

        for widget in (win, inner, top, lbl_title, self.lbl_wall, self.lbl_parts, bot, self.lbl_today, self.canvas_spark):
            widget.bind("<ButtonPress-1>", self._on_drag_start)
            widget.bind("<B1-Motion>", self._on_drag_motion)
            widget.bind("<ButtonRelease-1>", self._on_drag_end)

        self.win = win

    def _open_power_tab(self) -> None:
        self.app._restore_window()
        self.app.switch_main_tab("power")

    def _on_drag_start(self, event: tk.Event) -> None:
        if not self.win:
            return
        self._drag_x = event.x_root - self.win.winfo_x()
        self._drag_y = event.y_root - self.win.winfo_y()

    def _on_drag_motion(self, event: tk.Event) -> None:
        if not self.win:
            return
        nx = event.x_root - self._drag_x
        ny = event.y_root - self._drag_y
        self.win.geometry(f"+{nx}+{ny}")

    def _on_drag_end(self, _event: tk.Event) -> None:
        if not self.win:
            return
        nx = self.win.winfo_x()
        ny = self.win.winfo_y()
        self.app.manager.update_power_config({"floating_x": nx, "floating_y": ny})

    def hide(self) -> None:
        if self.win and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def update(self, pwr: Dict) -> None:
        if not self.is_visible():
            return
        cur = pwr.get("config", {}).get("currency", "€")
        today = pwr.get("today", {})
        wall_w = pwr.get("wall_watts", 0.0)
        cpu_w = pwr.get("cpu_watts", 0.0)
        gpu_w = pwr.get("gpu_watts", 0.0)
        cpu_src = "RAPL" if "RAPL" in str(pwr.get("cpu_power_source", "")) else "Est"
        gpu_src = "NVML" if "NVML" in str(pwr.get("gpu_power_source", "")) else "Est"

        if self.lbl_wall:
            self.lbl_wall.configure(text=f"~{wall_w:.0f} W")
        if self.lbl_parts:
            self.lbl_parts.configure(text=f"CPU {cpu_w:.1f}W ({cpu_src}) • GPU {gpu_w:.1f}W ({gpu_src})")
        if self.lbl_today:
            self.lbl_today.configure(
                text=f"{today.get('kwh', 0.0):.3f}kWh ({cur}{today.get('cost', 0.0):.2f}) • Pk {today.get('peak_watts', 0.0):.0f}W"
            )
        if self.canvas_spark:
            self.canvas_spark.delete("all")
            pts = (pwr.get("history") or [])[-36:]
            if len(pts) >= 2:
                cw, ch = 72, 22
                max_w = max(80.0, max(float(p.get("wall_w", 0.0)) for p in pts) * 1.1)
                coords = []
                for idx, pt in enumerate(pts):
                    x = 2 + (idx / (len(pts) - 1)) * (cw - 4)
                    y = ch - 2 - (float(pt.get("wall_w", 0.0)) / max_w) * (ch - 4)
                    coords.extend([x, y])
                self.canvas_spark.create_line(*coords, fill="#fbbf24", width=1.6, smooth=False)


class ServiceHubApp:
    """Native Dark-Mode Desktop GUI + Windows System Tray Controller for Antigravity ServiceHub."""

    BG_MAIN = "#0b0f19"
    BG_CARD = "#131b2e"
    BG_METRIC = "#0f172a"
    BORDER_COLOR = "#1e293b"
    TEXT_PRIMARY = "#f8fafc"
    TEXT_MUTED = "#94a3b8"
    GREEN = "#10b981"
    AMBER = "#f59e0b"
    RED = "#ef4444"
    BLUE = "#3b82f6"
    PURPLE = "#8b5cf6"
    CYAN = "#06b6d4"
    PINK = "#ec4899"

    def __init__(self, start_minimized: bool = False) -> None:
        self.manager = ServiceHubManager()
        self.root = tk.Tk()
        self.root.title("Antigravity ServiceHub — Background Process, Telemetry & Power Meter")
        self.root.geometry("1320x910")
        self.root.minsize(1040, 760)
        self.root.configure(bg=self.BG_MAIN)

        try:
            icon_img = create_tray_icon_image(3)
            ico_path = BASE_DIR / "hub_icon.ico"
            if not ico_path.is_file():
                icon_img.save(ico_path, format="ICO")
            self.root.iconbitmap(default=str(ico_path))
        except Exception:
            pass

        self._setup_ttk_theme()

        self.current_log_target = "hermes"
        self.active_tab = "services"
        self.consumer_scope = "ai"
        self.consumer_sort = "impact"
        self.card_widgets: Dict[str, Dict] = {}
        self.tray_icon: Optional[pystray.Icon] = None
        self._last_online_count = -1
        self._last_tray_power = -99.0
        self._last_snapshot: Optional[Dict] = None
        self.floating_widget = FloatingPowerWidget(self)

        self._build_ui()

        # Intercept window close ('X') to minimize to System Tray
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        # Start embedded HTTP control server
        self.http_server = start_hub_http_server(
            self.manager,
            on_show_window=self.show_window_threadsafe,
            on_toggle_power_widget=self.toggle_floating_meter_threadsafe,
        )

        # Start System Tray icon
        self._start_tray_icon()

        # Restore floating power meter if enabled
        if bool(self.manager.config.get("power_meter", {}).get("show_floating_meter", False)):
            self.root.after(200, self.floating_widget.show)

        # Auto-start configured services
        self.root.after(300, self.manager.auto_start_configured_services)

        # Start periodic UI refresh
        self._refresh_ui_loop()
        self._refresh_logs_loop()

        if start_minimized:
            self.root.withdraw()

    def _setup_ttk_theme(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Dark.Treeview",
            background=self.BG_METRIC,
            foreground=self.TEXT_PRIMARY,
            fieldbackground=self.BG_METRIC,
            bordercolor=self.BORDER_COLOR,
            rowheight=24,
            font=("Consolas", 9),
        )
        style.configure(
            "Dark.Treeview.Heading",
            background="#162036",
            foreground=self.TEXT_MUTED,
            bordercolor=self.BORDER_COLOR,
            relief="flat",
            font=("Segoe UI", 8, "bold"),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", "#1e3a8a")],
            foreground=[("selected", "#ffffff")],
        )
        style.map(
            "Dark.Treeview.Heading",
            background=[("active", "#1e293b")],
        )

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        # Top Header Bar
        header = tk.Frame(self.root, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1)
        header.pack(fill=tk.X, padx=14, pady=(10, 6))

        left_hdr = tk.Frame(header, bg=self.BG_CARD)
        left_hdr.pack(side=tk.LEFT, padx=12, pady=8)

        tk.Label(
            left_hdr,
            text="⚡ Antigravity ServiceHub",
            font=("Segoe UI", 14, "bold"),
            fg=self.TEXT_PRIMARY,
            bg=self.BG_CARD,
        ).pack(anchor="w")

        self.lbl_summary = tk.Label(
            left_hdr,
            text="Initializing background process monitor...",
            font=("Segoe UI", 9),
            fg=self.TEXT_MUTED,
            bg=self.BG_CARD,
        )
        self.lbl_summary.pack(anchor="w", pady=(1, 0))

        right_hdr = tk.Frame(header, bg=self.BG_CARD)
        right_hdr.pack(side=tk.RIGHT, padx=12, pady=8)

        self.var_hub_startup = tk.BooleanVar(value=bool(self.manager.config.get("run_hub_on_startup", True)))
        tk.Checkbutton(
            right_hdr,
            text="Run on Startup",
            variable=self.var_hub_startup,
            command=self._on_toggle_hub_startup,
            font=("Segoe UI", 8, "bold"),
            fg=self.TEXT_PRIMARY,
            bg=self.BG_CARD,
            selectcolor=self.BG_METRIC,
            activebackground=self.BG_CARD,
            activeforeground=self.TEXT_PRIMARY,
            cursor="hand2",
        ).pack(side=tk.LEFT, padx=(0, 8))

        self._make_button(right_hdr, "▶ Start All", self.manager.start_all, bg="#059669", fg="#ffffff").pack(
            side=tk.LEFT, padx=2
        )
        self._make_button(
            right_hdr,
            "■ Stop All",
            lambda: threading.Thread(target=self.manager.stop_all, daemon=True).start(),
            bg="#991b1b",
            fg="#ffffff",
        ).pack(side=tk.LEFT, padx=2)
        self.btn_float_hdr = self._make_button(
            right_hdr,
            "📌 Power Widget",
            self.toggle_floating_meter,
            bg="#1e293b",
            fg="#fbbf24",
        )
        self.btn_float_hdr.pack(side=tk.LEFT, padx=2)
        self._make_button(
            right_hdr,
            "🌐 Web Hub",
            lambda: webbrowser.open(f"http://127.0.0.1:{HUB_CONTROL_PORT}"),
            bg="#1e293b",
            fg=self.TEXT_PRIMARY,
        ).pack(side=tk.LEFT, padx=2)
        self._make_button(
            right_hdr,
            "⬇ Tray",
            self.hide_to_tray,
            bg="#1e293b",
            fg=self.TEXT_MUTED,
        ).pack(side=tk.LEFT, padx=(2, 0))

        # Always-Visible Hardware & Power Strip (4 Cards Across)
        strip = tk.Frame(self.root, bg=self.BG_MAIN)
        strip.pack(fill=tk.X, padx=10, pady=(0, 6))
        for i in range(4):
            strip.columnconfigure(i, weight=1)

        # Card 0: CPU
        c_cpu = self._make_strip_card(strip, 0, "🖥 CPU USAGE", self.BLUE)
        self.lbl_strip_cpu_val = c_cpu["val"]
        self.lbl_strip_cpu_sub = c_cpu["sub"]
        self.bar_strip_cpu = c_cpu["bar"]

        # Card 1: RAM
        c_ram = self._make_strip_card(strip, 1, "🧠 SYSTEM RAM", self.PURPLE)
        self.lbl_strip_ram_val = c_ram["val"]
        self.lbl_strip_ram_sub = c_ram["sub"]
        self.bar_strip_ram = c_ram["bar"]

        # Card 2: GPU
        c_gpu = self._make_strip_card(strip, 2, "🎮 GPU & VRAM", self.GREEN)
        self.lbl_strip_gpu_val = c_gpu["val"]
        self.lbl_strip_gpu_sub = c_gpu["sub"]
        self.bar_strip_gpu = c_gpu["bar"]

        # Card 3: Power Meter
        c_pwr = self._make_strip_card(strip, 3, "⚡ PC POWER METER", self.AMBER, clickable=True)
        self.lbl_strip_pwr_val = c_pwr["val"]
        self.lbl_strip_pwr_sub = c_pwr["sub"]
        self.bar_strip_pwr = c_pwr["bar"]

        # 3-Tab Navigation Bar
        tab_bar = tk.Frame(self.root, bg=self.BG_MAIN)
        tab_bar.pack(fill=tk.X, padx=14, pady=(0, 6))

        self.main_tab_buttons: Dict[str, tk.Button] = {}
        for tid, label in [
            ("services", "🚀 Services & AI Models"),
            ("consumers", "📊 Top Consumers"),
            ("power", "⚡ Power Meter & History"),
        ]:
            btn = self._make_button(
                tab_bar,
                label,
                lambda t=tid: self.switch_main_tab(t),
                bg="#2563eb" if tid == self.active_tab else "#131b2e",
                fg="#ffffff",
                padx=14,
                pady=6,
            )
            btn.pack(side=tk.LEFT, padx=(0, 6))
            self.main_tab_buttons[tid] = btn

        # Tab Body Container
        self.tab_container = tk.Frame(self.root, bg=self.BG_MAIN)
        self.tab_container.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 10))

        self.tab_frames: Dict[str, tk.Frame] = {
            "services": tk.Frame(self.tab_container, bg=self.BG_MAIN),
            "consumers": tk.Frame(self.tab_container, bg=self.BG_MAIN),
            "power": tk.Frame(self.tab_container, bg=self.BG_MAIN),
        }

        self._build_services_tab(self.tab_frames["services"])
        self._build_consumers_tab(self.tab_frames["consumers"])
        self._build_power_tab(self.tab_frames["power"])

        self.switch_main_tab("services")

    def _make_strip_card(
        self,
        parent: tk.Frame,
        col: int,
        title: str,
        accent: str,
        clickable: bool = False,
    ) -> Dict:
        card = tk.Frame(
            parent,
            bg=self.BG_CARD,
            highlightbackground=accent if clickable else self.BORDER_COLOR,
            highlightthickness=1,
            padx=10,
            pady=7,
            cursor="hand2" if clickable else "",
        )
        card.grid(row=0, column=col, sticky="nsew", padx=4)

        top = tk.Frame(card, bg=self.BG_CARD)
        top.pack(fill=tk.X)

        lbl_t = tk.Label(top, text=title, font=("Segoe UI", 8, "bold"), fg=self.TEXT_MUTED, bg=self.BG_CARD)
        lbl_t.pack(side=tk.LEFT)

        lbl_val = tk.Label(top, text="—", font=("Consolas", 11, "bold"), fg=accent, bg=self.BG_CARD)
        lbl_val.pack(side=tk.RIGHT)

        bar = tk.Canvas(card, height=6, bg=self.BG_METRIC, highlightthickness=0)
        bar.pack(fill=tk.X, pady=(4, 4))

        lbl_sub = tk.Label(
            card,
            text="Sampling...",
            font=("Consolas", 8),
            fg=self.TEXT_MUTED,
            bg=self.BG_CARD,
            anchor="w",
        )
        lbl_sub.pack(fill=tk.X)

        if clickable:
            for w in (card, top, lbl_t, lbl_val, bar, lbl_sub):
                w.bind("<Button-1>", lambda e: self.switch_main_tab("power"))

        return {"card": card, "val": lbl_val, "sub": lbl_sub, "bar": bar, "accent": accent}

    @staticmethod
    def _draw_bar(canvas: tk.Canvas, pct: float, color: str) -> None:
        try:
            canvas.delete("all")
            w = max(40, canvas.winfo_width())
            h = max(4, canvas.winfo_height())
            fill_w = max(0, min(w, int(round(w * (max(0.0, min(100.0, pct)) / 100.0)))))
            if fill_w > 0:
                canvas.create_rectangle(0, 0, fill_w, h, fill=color, outline="")
        except Exception:
            pass

    def switch_main_tab(self, tab_id: str) -> None:
        self.active_tab = tab_id
        for tid, frame in self.tab_frames.items():
            if tid == tab_id:
                frame.pack(fill=tk.BOTH, expand=True)
            else:
                frame.pack_forget()
        for tid, btn in self.main_tab_buttons.items():
            btn.configure(bg="#2563eb" if tid == tab_id else "#131b2e")
        if self._last_snapshot:
            self._render_active_tab_details(self._last_snapshot)

    # ------------------------------------------------------------------
    # Tab 1: Services & AI Models + Logs
    # ------------------------------------------------------------------
    def _build_services_tab(self, parent: tk.Frame) -> None:
        tk.Label(
            parent,
            text="⚡ AUTONOMOUS AGENTS & APPLICATIONS",
            font=("Segoe UI", 8, "bold"),
            fg=self.TEXT_MUTED,
            bg=self.BG_MAIN,
        ).pack(anchor="w", pady=(0, 3))

        cards_frame = tk.Frame(parent, bg=self.BG_MAIN)
        cards_frame.pack(fill=tk.X, pady=(0, 6))
        for col_i in range(3):
            cards_frame.columnconfigure(col_i, weight=1)

        for idx, (sid, scfg) in enumerate(self.manager.config["services"].items()):
            self._build_service_card(cards_frame, idx // 3, idx % 3, sid, scfg)

        tk.Label(
            parent,
            text="🧠 AI MODELS & LOCAL INFERENCE ENGINES",
            font=("Segoe UI", 8, "bold"),
            fg=self.TEXT_MUTED,
            bg=self.BG_MAIN,
        ).pack(anchor="w", pady=(2, 3))

        models_frame = tk.Frame(parent, bg=self.BG_MAIN)
        models_frame.pack(fill=tk.X, pady=(0, 6))
        models_frame.columnconfigure(0, weight=1)
        models_frame.columnconfigure(1, weight=1)

        self._build_qwen_tts_card(models_frame, 0)
        self._build_llamacpp_card(models_frame, 1)

        # Bottom Live Log Console
        log_frame = tk.Frame(parent, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1)
        log_frame.pack(fill=tk.BOTH, expand=True)

        log_bar = tk.Frame(log_frame, bg=self.BG_CARD)
        log_bar.pack(fill=tk.X, padx=10, pady=(6, 4))

        tk.Label(
            log_bar,
            text="Live Output Console:",
            font=("Segoe UI", 9, "bold"),
            fg=self.TEXT_PRIMARY,
            bg=self.BG_CARD,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.log_tab_buttons: Dict[str, tk.Button] = {}
        for target_id, label in [
            ("hermes", "Hermes"),
            ("llamacpp", "llama.cpp"),
            ("autoposter", "AutoPoster"),
            ("autoclipper", "AutoClipper"),
            ("trading_bot", "Trading Bot"),
            ("openclaw", "OpenClaw"),
            ("orchestrator", "Orchestrator"),
            ("qwen3_tts", "Qwen3-TTS"),
            ("hub", "ServiceHub"),
        ]:
            btn = self._make_button(
                log_bar,
                label,
                lambda t=target_id: self.switch_log_target(t),
                bg="#2563eb" if target_id == self.current_log_target else "#1e293b",
                fg="#ffffff",
                padx=7,
                pady=2,
            )
            btn.pack(side=tk.LEFT, padx=2)
            self.log_tab_buttons[target_id] = btn

        self._make_button(
            log_bar,
            "✕ Quit Completely",
            self.confirm_quit_all,
            bg="#7f1d1d",
            fg="#fca5a5",
            padx=8,
            pady=2,
        ).pack(side=tk.RIGHT, padx=(5, 0))

        self._make_button(
            log_bar,
            "🗑 Clear",
            self._clear_current_log,
            bg="#1e293b",
            fg=self.TEXT_MUTED,
            padx=7,
            pady=2,
        ).pack(side=tk.RIGHT)

        text_container = tk.Frame(log_frame, bg="#070a12")
        text_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(2, 8))

        scrollbar = tk.Scrollbar(text_container)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.txt_logs = tk.Text(
            text_container,
            bg="#070a12",
            fg="#cbd5e1",
            insertbackground="#ffffff",
            font=("Consolas", 9),
            relief=tk.FLAT,
            wrap=tk.WORD,
            yscrollcommand=scrollbar.set,
            padx=8,
            pady=5,
        )
        self.txt_logs.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.txt_logs.yview)

    # ------------------------------------------------------------------
    # Tab 2: Top Resource Consumers
    # ------------------------------------------------------------------
    def _build_consumers_tab(self, parent: tk.Frame) -> None:
        spot = tk.Frame(parent, bg="#1f1a10", highlightbackground="#b45309", highlightthickness=1, padx=12, pady=8)
        spot.pack(fill=tk.X, pady=(0, 8))

        self.lbl_top_ai_spot = tk.Label(
            spot,
            text="🔥 #1 Top AI Consumer: Scanning...",
            font=("Segoe UI", 10, "bold"),
            fg="#fbbf24",
            bg="#1f1a10",
            anchor="w",
        )
        self.lbl_top_ai_spot.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lbl_ai_stack_tot = tk.Label(
            spot,
            text="AI Stack Total: —",
            font=("Consolas", 9, "bold"),
            fg="#e2e8f0",
            bg="#1f1a10",
        )
        self.lbl_ai_stack_tot.pack(side=tk.RIGHT)

        ctrl = tk.Frame(parent, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=10, pady=7)
        ctrl.pack(fill=tk.X, pady=(0, 8))

        self.scope_btns: Dict[str, tk.Button] = {}
        for sk, lbl in [("ai", "🤖 AI Apps & Models"), ("all", "💻 All PC Processes")]:
            b = self._make_button(
                ctrl,
                lbl,
                lambda k=sk: self._set_consumer_scope(k),
                bg="#2563eb" if sk == self.consumer_scope else "#1e293b",
                fg="#ffffff",
                padx=10,
                pady=4,
            )
            b.pack(side=tk.LEFT, padx=(0, 4))
            self.scope_btns[sk] = b

        tk.Label(ctrl, text="Sort by:", font=("Segoe UI", 8, "bold"), fg=self.TEXT_MUTED, bg=self.BG_CARD).pack(
            side=tk.LEFT, padx=(16, 6)
        )

        self.sort_btns: Dict[str, tk.Button] = {}
        for sk, lbl in [("impact", "Impact"), ("ram", "RAM / Commit"), ("cpu", "CPU %"), ("gpu", "GPU / VRAM"), ("power", "Est. W")]:
            b = self._make_button(
                ctrl,
                lbl,
                lambda k=sk: self._set_consumer_sort(k),
                bg="#2563eb" if sk == self.consumer_sort else "#1e293b",
                fg="#ffffff",
                padx=8,
                pady=4,
            )
            b.pack(side=tk.LEFT, padx=2)
            self.sort_btns[sk] = b

        tree_wrap = tk.Frame(parent, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=8, pady=8)
        tree_wrap.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        cols = ("name", "type", "cpu", "ram", "commit", "gpu", "vram", "watts", "impact")
        self.tree_consumers = ttk.Treeview(tree_wrap, columns=cols, show="headings", style="Dark.Treeview")
        headings = {
            "name": ("App / AI Model", 270, "w"),
            "type": ("Type", 90, "center"),
            "cpu": ("CPU %", 75, "e"),
            "ram": ("RAM (RSS)", 100, "e"),
            "commit": ("Commit RAM", 105, "e"),
            "gpu": ("GPU %", 75, "e"),
            "vram": ("VRAM", 90, "e"),
            "watts": ("Est. Power", 90, "e"),
            "impact": ("Impact", 80, "e"),
        }
        for c, (txt, w, anc) in headings.items():
            self.tree_consumers.heading(c, text=txt)
            self.tree_consumers.column(c, width=w, anchor=anc, minwidth=60)

        sb = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.tree_consumers.yview)
        self.tree_consumers.configure(yscrollcommand=sb.set)
        self.tree_consumers.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        # Compact Live Load Chart (CPU%, RAM%, GPU%)
        chart_box = tk.Frame(parent, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=10, pady=8)
        chart_box.pack(fill=tk.X)

        ch_hdr = tk.Frame(chart_box, bg=self.BG_CARD)
        ch_hdr.pack(fill=tk.X, pady=(0, 4))
        tk.Label(ch_hdr, text="📈 Live System Load (CPU% Blue • RAM% Purple • GPU% Green)", font=("Segoe UI", 9, "bold"), fg=self.TEXT_PRIMARY, bg=self.BG_CARD).pack(side=tk.LEFT)
        self.lbl_load_chart_info = tk.Label(ch_hdr, text="", font=("Consolas", 8), fg=self.TEXT_MUTED, bg=self.BG_CARD)
        self.lbl_load_chart_info.pack(side=tk.RIGHT)

        self.canvas_load = tk.Canvas(chart_box, height=110, bg="#070a12", highlightthickness=1, highlightbackground=self.BORDER_COLOR)
        self.canvas_load.pack(fill=tk.X)

    def _set_consumer_scope(self, scope: str) -> None:
        self.consumer_scope = scope
        for k, b in self.scope_btns.items():
            b.configure(bg="#2563eb" if k == scope else "#1e293b")
        if self._last_snapshot:
            self._render_consumers_tab(self._last_snapshot)

    def _set_consumer_sort(self, sort_key: str) -> None:
        self.consumer_sort = sort_key
        for k, b in self.sort_btns.items():
            b.configure(bg="#2563eb" if k == sort_key else "#1e293b")
        if self._last_snapshot:
            self._render_consumers_tab(self._last_snapshot)

    # ------------------------------------------------------------------
    # Tab 3: Power Meter & History
    # ------------------------------------------------------------------
    def _build_power_tab(self, parent: tk.Frame) -> None:
        top_grid = tk.Frame(parent, bg=self.BG_MAIN)
        top_grid.pack(fill=tk.X, pady=(0, 8))
        top_grid.columnconfigure(0, weight=2)
        top_grid.columnconfigure(1, weight=3)

        # Left Hero + Breakdown
        hero_card = tk.Frame(top_grid, bg=self.BG_CARD, highlightbackground="#b45309", highlightthickness=1, padx=14, pady=12)
        hero_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        tk.Label(hero_card, text="⚡ LIVE ESTIMATED WALL POWER DRAW", font=("Segoe UI", 8, "bold"), fg="#fbbf24", bg=self.BG_CARD).pack(anchor="w")
        self.lbl_pwr_hero_watts = tk.Label(hero_card, text="~-- W", font=("Consolas", 28, "bold"), fg="#fbbf24", bg=self.BG_CARD)
        self.lbl_pwr_hero_watts.pack(anchor="w", pady=(2, 2))
        self.lbl_pwr_sensors = tk.Label(hero_card, text="CPU: — • GPU: —", font=("Segoe UI", 8), fg="#38bdf8", bg=self.BG_CARD)
        self.lbl_pwr_sensors.pack(anchor="w", pady=(0, 8))

        self.pwr_bars: Dict[str, Dict] = {}
        for key, label, col in [
            ("cpu", "CPU Package (RAPL)", self.BLUE),
            ("gpu", "GPU Board (NVML)", self.GREEN),
            ("rest", "Platform / RAM / SSDs / Fans", self.PURPLE),
            ("psu", "PSU Conversion Loss", self.AMBER),
        ]:
            row = tk.Frame(hero_card, bg=self.BG_CARD)
            row.pack(fill=tk.X, pady=2)
            r_top = tk.Frame(row, bg=self.BG_CARD)
            r_top.pack(fill=tk.X)
            tk.Label(r_top, text=label, font=("Segoe UI", 8), fg=self.TEXT_MUTED, bg=self.BG_CARD).pack(side=tk.LEFT)
            lbl_v = tk.Label(r_top, text="-- W", font=("Consolas", 8, "bold"), fg=self.TEXT_PRIMARY, bg=self.BG_CARD)
            lbl_v.pack(side=tk.RIGHT)
            cv = tk.Canvas(row, height=6, bg=self.BG_METRIC, highlightthickness=0)
            cv.pack(fill=tk.X, pady=(1, 1))
            self.pwr_bars[key] = {"lbl": lbl_v, "bar": cv, "col": col}

        # Right Live Power Graph
        graph_card = tk.Frame(top_grid, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=12, pady=10)
        graph_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        g_top = tk.Frame(graph_card, bg=self.BG_CARD)
        g_top.pack(fill=tk.X, pady=(0, 6))
        tk.Label(g_top, text="📈 Live Wattage Graph (Wall Amber • CPU Blue • GPU Green)", font=("Segoe UI", 9, "bold"), fg=self.TEXT_PRIMARY, bg=self.BG_CARD).pack(side=tk.LEFT)
        self.lbl_pwr_graph_stats = tk.Label(g_top, text="", font=("Consolas", 8), fg=self.TEXT_MUTED, bg=self.BG_CARD)
        self.lbl_pwr_graph_stats.pack(side=tk.RIGHT)

        self.canvas_power = tk.Canvas(graph_card, height=168, bg="#070a12", highlightthickness=1, highlightbackground=self.BORDER_COLOR)
        self.canvas_power.pack(fill=tk.BOTH, expand=True)

        # Energy & Cost Summary Cards (4 Across)
        sum_grid = tk.Frame(parent, bg=self.BG_MAIN)
        sum_grid.pack(fill=tk.X, pady=(0, 8))
        for i in range(4):
            sum_grid.columnconfigure(i, weight=1)

        self.pwr_summary_cards: Dict[str, Dict] = {}
        for idx, (key, title) in enumerate([
            ("session", "CURRENT SESSION"),
            ("today", "TODAY'S ENERGY"),
            ("week", "LAST 7 DAYS & ALL-TIME"),
            ("monthly", "PROJECTED MONTHLY"),
        ]):
            sc = tk.Frame(sum_grid, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=10, pady=8)
            sc.grid(row=0, column=idx, sticky="nsew", padx=4)
            tk.Label(sc, text=title, font=("Segoe UI", 8, "bold"), fg=self.TEXT_MUTED, bg=self.BG_CARD).pack(anchor="w")
            lv = tk.Label(sc, text="—", font=("Consolas", 13, "bold"), fg=self.TEXT_PRIMARY, bg=self.BG_CARD)
            lv.pack(anchor="w", pady=(2, 1))
            ls = tk.Label(sc, text="—", font=("Consolas", 8), fg=self.TEXT_MUTED, bg=self.BG_CARD)
            ls.pack(anchor="w")
            self.pwr_summary_cards[key] = {"val": lv, "sub": ls}

        # Bottom Split: Daily History Table + Calibration Panel
        bot_grid = tk.Frame(parent, bg=self.BG_MAIN)
        bot_grid.pack(fill=tk.BOTH, expand=True)
        bot_grid.columnconfigure(0, weight=3)
        bot_grid.columnconfigure(1, weight=2)

        hist_card = tk.Frame(bot_grid, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=10, pady=8)
        hist_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(hist_card, text="📅 DAILY POWER & COST LOG (PERSISTENT ACROSS REBOOTS)", font=("Segoe UI", 8, "bold"), fg=self.TEXT_MUTED, bg=self.BG_CARD).pack(anchor="w", pady=(0, 6))

        d_cols = ("date", "kwh", "cost", "avg", "peak", "time")
        self.tree_daily = ttk.Treeview(hist_card, columns=d_cols, show="headings", style="Dark.Treeview", height=6)
        for c, txt, w, anc in [
            ("date", "Date", 100, "w"),
            ("kwh", "Energy (kWh)", 95, "e"),
            ("cost", "Est. Cost", 85, "e"),
            ("avg", "Avg W", 75, "e"),
            ("peak", "Peak W", 75, "e"),
            ("time", "Tracked", 80, "e"),
        ]:
            self.tree_daily.heading(c, text=txt)
            self.tree_daily.column(c, width=w, anchor=anc, minwidth=60)
        self.tree_daily.pack(fill=tk.BOTH, expand=True)

        cal_card = tk.Frame(bot_grid, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=12, pady=10)
        cal_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(cal_card, text="⚙ POWER METER CALIBRATION & CONTROLS", font=("Segoe UI", 8, "bold"), fg=self.TEXT_MUTED, bg=self.BG_CARD).pack(anchor="w", pady=(0, 8))

        pcfg = self.manager.config.get("power_meter", {})

        form = tk.Frame(cal_card, bg=self.BG_CARD)
        form.pack(fill=tk.X)
        for c in range(2):
            form.columnconfigure(c, weight=1)

        self.ent_kwh_cost = self._make_labeled_entry(form, 0, 0, "Electricity Rate (/kWh)", str(pcfg.get("kwh_cost", 0.18)))
        self.ent_currency = self._make_labeled_entry(form, 0, 1, "Currency Symbol", str(pcfg.get("currency", "€")))
        self.ent_base_w = self._make_labeled_entry(form, 1, 0, "Base Platform Watts (MB/RAM/Fans)", str(pcfg.get("base_system_watts", 30.0)))
        self.ent_psu_eff = self._make_labeled_entry(form, 1, 1, "PSU Efficiency (%)", str(int(round(float(pcfg.get("psu_efficiency", 0.86)) * 100))))

        self.var_show_float = tk.BooleanVar(value=bool(pcfg.get("show_floating_meter", False)))
        tk.Checkbutton(
            cal_card,
            text="Show Always-On Floating Mini Power Widget on Boot",
            variable=self.var_show_float,
            command=lambda: self.set_floating_meter_visible(bool(self.var_show_float.get())),
            font=("Segoe UI", 8, "bold"),
            fg=self.TEXT_PRIMARY,
            bg=self.BG_CARD,
            selectcolor=self.BG_METRIC,
            activebackground=self.BG_CARD,
            activeforeground=self.TEXT_PRIMARY,
            cursor="hand2",
        ).pack(anchor="w", pady=(8, 8))

        btn_row = tk.Frame(cal_card, bg=self.BG_CARD)
        btn_row.pack(fill=tk.X)
        self._make_button(btn_row, "💾 Save Calibration", self._on_save_power_cal, bg="#059669", fg="#ffffff", padx=10, pady=5).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(btn_row, "↺ Reset Session", self._on_reset_power_session, bg="#1e293b", fg=self.TEXT_PRIMARY, padx=10, pady=5).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(btn_row, "📌 Toggle Floating Widget", self.toggle_floating_meter, bg="#d97706", fg="#ffffff", padx=10, pady=5).pack(side=tk.LEFT)

        self.lbl_cal_status = tk.Label(cal_card, text="", font=("Segoe UI", 8, "bold"), fg="#34d399", bg=self.BG_CARD)
        self.lbl_cal_status.pack(anchor="w", pady=(6, 0))

    def _make_labeled_entry(self, parent: tk.Frame, row: int, col: int, label: str, initial: str) -> tk.Entry:
        box = tk.Frame(parent, bg=self.BG_CARD)
        box.grid(row=row, column=col, sticky="ew", padx=4, pady=4)
        tk.Label(box, text=label, font=("Segoe UI", 8), fg=self.TEXT_MUTED, bg=self.BG_CARD).pack(anchor="w")
        ent = tk.Entry(
            box,
            font=("Consolas", 9, "bold"),
            bg=self.BG_METRIC,
            fg=self.TEXT_PRIMARY,
            insertbackground=self.TEXT_PRIMARY,
            relief=tk.FLAT,
            highlightbackground="#334155",
            highlightthickness=1,
        )
        ent.insert(0, initial)
        ent.pack(fill=tk.X, pady=(2, 0))
        return ent

    def _on_save_power_cal(self) -> None:
        try:
            updates = {
                "kwh_cost": float(self.ent_kwh_cost.get().strip() or 0.18),
                "currency": self.ent_currency.get().strip() or "€",
                "base_system_watts": float(self.ent_base_w.get().strip() or 30.0),
                "psu_efficiency": max(60.0, min(98.0, float(self.ent_psu_eff.get().strip() or 86.0))) / 100.0,
            }
            self.manager.update_power_config(updates)
            self.lbl_cal_status.configure(text="✓ Calibration saved!", fg="#34d399")
            self.root.after(3000, lambda: self.lbl_cal_status.configure(text=""))
        except Exception as exc:
            self.lbl_cal_status.configure(text=f"✖ Invalid input: {exc}", fg="#f87171")

    def _on_reset_power_session(self) -> None:
        self.manager.reset_power_session()
        self.lbl_cal_status.configure(text="✓ Session counters reset.", fg="#34d399")
        self.root.after(3000, lambda: self.lbl_cal_status.configure(text=""))

    # ------------------------------------------------------------------
    # Card Builders (3-col x 2-row Service Cards + Models)
    # ------------------------------------------------------------------
    def _build_service_card(self, parent: tk.Frame, row_idx: int, col_idx: int, sid: str, scfg: Dict) -> None:
        card = tk.Frame(
            parent,
            bg=self.BG_CARD,
            highlightbackground=self.BORDER_COLOR,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        card.grid(row=row_idx, column=col_idx, sticky="nsew", padx=4, pady=3)

        top_row = tk.Frame(card, bg=self.BG_CARD)
        top_row.pack(fill=tk.X)

        title_col = tk.Frame(top_row, bg=self.BG_CARD)
        title_col.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(
            title_col,
            text=scfg["name"],
            font=("Segoe UI", 10, "bold"),
            fg=self.TEXT_PRIMARY,
            bg=self.BG_CARD,
            anchor="w",
        ).pack(fill=tk.X)

        tk.Label(
            title_col,
            text=scfg["subtitle"],
            font=("Segoe UI", 7),
            fg=self.TEXT_MUTED,
            bg=self.BG_CARD,
            anchor="w",
        ).pack(fill=tk.X)

        lbl_status = tk.Label(
            top_row,
            text="STOPPED",
            font=("Segoe UI", 7, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
            padx=6,
            pady=2,
        )
        lbl_status.pack(side=tk.RIGHT, anchor="ne")

        metrics_box = tk.Frame(
            card,
            bg=self.BG_METRIC,
            highlightbackground=self.BORDER_COLOR,
            highlightthickness=1,
            padx=6,
            pady=4,
        )
        metrics_box.pack(fill=tk.X, pady=(5, 5))
        for i in range(6):
            metrics_box.columnconfigure(i, weight=1)

        lbl_cpu_val = self._make_metric_cell(metrics_box, 0, "CPU", "—")
        lbl_ram_val = self._make_metric_cell(metrics_box, 1, "RAM / CMT", "—")
        lbl_vram_val = self._make_metric_cell(metrics_box, 2, "VRAM", "—")
        lbl_port_val = self._make_metric_cell(metrics_box, 3, "PORT", f":{scfg['port']}")
        lbl_pid_val = self._make_metric_cell(metrics_box, 4, "PID", "—")
        lbl_up_val = self._make_metric_cell(metrics_box, 5, "UPTIME", "—")

        cfg_row = tk.Frame(card, bg=self.BG_CARD)
        cfg_row.pack(fill=tk.X, pady=(1, 3))

        tk.Label(cfg_row, text="Port:", font=("Segoe UI", 8), fg=self.TEXT_MUTED, bg=self.BG_CARD).pack(side=tk.LEFT)

        ent_port = tk.Entry(
            cfg_row,
            width=6,
            font=("Consolas", 8, "bold"),
            bg=self.BG_METRIC,
            fg=self.TEXT_PRIMARY,
            insertbackground=self.TEXT_PRIMARY,
            relief=tk.FLAT,
            highlightbackground="#334155",
            highlightthickness=1,
        )
        ent_port.insert(0, str(scfg["port"]))
        ent_port.pack(side=tk.LEFT, padx=(2, 2))

        self._make_button(
            cfg_row,
            "Set",
            lambda s=sid, e=ent_port: self._on_set_port(s, e),
            bg="#1e293b",
            fg=self.TEXT_PRIMARY,
            padx=4,
            pady=1,
        ).pack(side=tk.LEFT, padx=1)

        self._make_button(
            cfg_row,
            "🎲",
            lambda s=sid, e=ent_port: self._on_randomize_port(s, e),
            bg="#1e293b",
            fg="#38bdf8",
            padx=4,
            pady=1,
        ).pack(side=tk.LEFT, padx=1)

        var_auto = tk.BooleanVar(value=bool(scfg.get("auto_start", False)))
        tk.Checkbutton(
            cfg_row,
            text="Boot",
            variable=var_auto,
            command=lambda s=sid, v=var_auto: self.manager.set_service_auto_start(s, v.get()),
            font=("Segoe UI", 7),
            fg=self.TEXT_MUTED,
            bg=self.BG_CARD,
            selectcolor=self.BG_METRIC,
            activebackground=self.BG_CARD,
            activeforeground=self.TEXT_PRIMARY,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        act_row1 = tk.Frame(card, bg=self.BG_CARD)
        act_row1.pack(fill=tk.X)

        self._make_button(
            act_row1,
            "▶ Start",
            lambda s=sid: self.manager.start_service(s),
            bg="#059669",
            fg="#ffffff",
            padx=7,
            pady=2,
        ).pack(side=tk.LEFT, padx=(0, 2))

        self._make_button(
            act_row1,
            "■ Stop",
            lambda s=sid: threading.Thread(target=self.manager.stop_service, args=(s,), daemon=True).start(),
            bg="#991b1b",
            fg="#ffffff",
            padx=7,
            pady=2,
        ).pack(side=tk.LEFT, padx=2)

        self._make_button(
            act_row1,
            "↻",
            lambda s=sid: self.manager.restart_service(s),
            bg="#1e293b",
            fg=self.TEXT_PRIMARY,
            padx=5,
            pady=2,
        ).pack(side=tk.LEFT, padx=2)

        btn_dash = self._make_button(
            act_row1,
            f"🌐 :{scfg['port']}",
            lambda s=sid: self.manager.open_dashboard(s),
            bg="#2563eb",
            fg="#ffffff",
            padx=8,
            pady=2,
        )
        btn_dash.pack(side=tk.LEFT, padx=4, fill=tk.X, expand=True)

        self._make_button(
            act_row1,
            "📁",
            lambda s=sid: self.manager.open_folder(s),
            bg="#1e293b",
            fg=self.TEXT_MUTED,
            padx=5,
            pady=2,
        ).pack(side=tk.RIGHT)

        self.card_widgets[sid] = {
            "lbl_status": lbl_status,
            "lbl_cpu_val": lbl_cpu_val,
            "lbl_ram_val": lbl_ram_val,
            "lbl_vram_val": lbl_vram_val,
            "lbl_port_val": lbl_port_val,
            "lbl_pid_val": lbl_pid_val,
            "lbl_up_val": lbl_up_val,
            "ent_port": ent_port,
            "var_auto": var_auto,
            "btn_dash": btn_dash,
        }

    def _build_qwen_tts_card(self, parent: tk.Frame, col_idx: int) -> None:
        mcfg = self.manager.config.get("ai_models", {}).get("qwen3_tts", {
            "name": "Qwen3-TTS 0.6B GPU Server",
            "subtitle": "Local CUDA Neural Voice Server (Lazy-Load + Auto-Unload)",
            "port": 8880,
        })
        card = tk.Frame(parent, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=10, pady=8)
        card.grid(row=0, column=col_idx, sticky="nsew", padx=4)

        top_row = tk.Frame(card, bg=self.BG_CARD)
        top_row.pack(fill=tk.X)

        title_col = tk.Frame(top_row, bg=self.BG_CARD)
        title_col.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(title_col, text="🔊 " + mcfg["name"], font=("Segoe UI", 10, "bold"), fg=self.TEXT_PRIMARY, bg=self.BG_CARD, anchor="w").pack(fill=tk.X)
        tk.Label(title_col, text=mcfg["subtitle"], font=("Segoe UI", 7), fg=self.TEXT_MUTED, bg=self.BG_CARD, anchor="w").pack(fill=tk.X)

        lbl_status = tk.Label(top_row, text="STOPPED", font=("Segoe UI", 7, "bold"), fg="#94a3b8", bg="#1e293b", padx=6, pady=2)
        lbl_status.pack(side=tk.RIGHT, anchor="ne")

        metrics_box = tk.Frame(card, bg=self.BG_METRIC, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=6, pady=4)
        metrics_box.pack(fill=tk.X, pady=(5, 5))
        for i in range(5):
            metrics_box.columnconfigure(i, weight=1)

        lbl_cpu_val = self._make_metric_cell(metrics_box, 0, "CPU", "—")
        lbl_ram_val = self._make_metric_cell(metrics_box, 1, "RAM", "—")
        lbl_port_val = self._make_metric_cell(metrics_box, 2, "PORT", f":{mcfg['port']}")
        lbl_pid_val = self._make_metric_cell(metrics_box, 3, "PID", "—")
        lbl_up_val = self._make_metric_cell(metrics_box, 4, "UPTIME", "—")

        act_row = tk.Frame(card, bg=self.BG_CARD)
        act_row.pack(fill=tk.X)

        var_auto = tk.BooleanVar(value=bool(mcfg.get("auto_start", False)))

        self._make_button(act_row, "▶ Start", lambda: self.manager.start_service("qwen3_tts"), bg="#059669", fg="#ffffff", padx=8, pady=2).pack(side=tk.LEFT, padx=(0, 2))
        self._make_button(act_row, "■ Stop", lambda: threading.Thread(target=self.manager.stop_service, args=("qwen3_tts",), daemon=True).start(), bg="#991b1b", fg="#ffffff", padx=8, pady=2).pack(side=tk.LEFT, padx=2)
        self._make_button(act_row, "↻", lambda: self.manager.restart_service("qwen3_tts"), bg="#1e293b", fg=self.TEXT_PRIMARY, padx=6, pady=2).pack(side=tk.LEFT, padx=2)
        self._make_button(act_row, "🔊 Test Voice API", self._on_test_qwen_tts_gui, bg=self.PINK, fg="#ffffff", padx=8, pady=2).pack(side=tk.LEFT, padx=4)
        self._make_button(act_row, "Endpoints", lambda: self.manager.open_dashboard("qwen3_tts"), bg="#1e293b", fg=self.TEXT_MUTED, padx=6, pady=2).pack(side=tk.RIGHT)
        tk.Checkbutton(
            act_row,
            text="Boot",
            variable=var_auto,
            command=lambda v=var_auto: self.manager.set_service_auto_start("qwen3_tts", v.get()),
            font=("Segoe UI", 7),
            fg=self.TEXT_MUTED,
            bg=self.BG_CARD,
            selectcolor=self.BG_METRIC,
            activebackground=self.BG_CARD,
            activeforeground=self.TEXT_PRIMARY,
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(0, 4))

        self.card_widgets["qwen3_tts"] = {
            "lbl_status": lbl_status,
            "lbl_cpu_val": lbl_cpu_val,
            "lbl_ram_val": lbl_ram_val,
            "lbl_port_val": lbl_port_val,
            "lbl_pid_val": lbl_pid_val,
            "lbl_up_val": lbl_up_val,
            "var_auto": var_auto,
        }

    def _build_llamacpp_card(self, parent: tk.Frame, col_idx: int) -> None:
        mcfg = self.manager.config.get("ai_models", {}).get("llamacpp", {})
        card = tk.Frame(parent, bg=self.BG_CARD, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=10, pady=8)
        card.grid(row=0, column=col_idx, sticky="nsew", padx=4)

        top_row = tk.Frame(card, bg=self.BG_CARD)
        top_row.pack(fill=tk.X)

        title_col = tk.Frame(top_row, bg=self.BG_CARD)
        title_col.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(title_col, text="🦙 llama.cpp Local MoE Server", font=("Segoe UI", 10, "bold"), fg=self.TEXT_PRIMARY, bg=self.BG_CARD, anchor="w").pack(fill=tk.X)
        self.lbl_llama_sub = tk.Label(title_col, text=mcfg.get("subtitle", "Qwen3.6-35B-A3B • 64K Context • Port 8080"), font=("Segoe UI", 7), fg=self.TEXT_MUTED, bg=self.BG_CARD, anchor="w")
        self.lbl_llama_sub.pack(fill=tk.X)

        self.lbl_llama_status = tk.Label(top_row, text="STOPPED", font=("Segoe UI", 7, "bold"), fg="#94a3b8", bg="#1e293b", padx=6, pady=2)
        self.lbl_llama_status.pack(side=tk.RIGHT, anchor="ne")

        metrics_box = tk.Frame(card, bg=self.BG_METRIC, highlightbackground=self.BORDER_COLOR, highlightthickness=1, padx=6, pady=4)
        metrics_box.pack(fill=tk.X, pady=(5, 4))
        for i in range(4):
            metrics_box.columnconfigure(i, weight=1)

        self.lbl_llama_vram = self._make_metric_cell(metrics_box, 0, "GPU VRAM", "—")
        self.lbl_llama_ram = self._make_metric_cell(metrics_box, 1, "PROC RAM", "—")
        self.lbl_llama_speed = self._make_metric_cell(metrics_box, 2, "PREFILL / GEN", "—")
        self.lbl_llama_pid = self._make_metric_cell(metrics_box, 3, "PID / CTX", "—")

        cfg_row = tk.Frame(card, bg=self.BG_CARD)
        cfg_row.pack(fill=tk.X, pady=(1, 3))

        self._llama_model_paths: Dict[str, str] = {}
        self.cbo_models = ttk.Combobox(cfg_row, state="readonly", width=28)
        self.cbo_models.pack(side=tk.LEFT, padx=(0, 4))

        self.cbo_llama_ctx = ttk.Combobox(cfg_row, state="readonly", width=7, values=["65536", "32768", "16384", "8192"])
        self.cbo_llama_ctx.set(str(mcfg.get("ctx_size", 65536)))
        self.cbo_llama_ctx.pack(side=tk.LEFT, padx=2)

        self.var_llama_auto = tk.BooleanVar(value=bool(mcfg.get("auto_start", False)))
        tk.Checkbutton(
            cfg_row,
            text="Boot",
            variable=self.var_llama_auto,
            command=lambda: self.manager.set_service_auto_start("llamacpp", bool(self.var_llama_auto.get())),
            font=("Segoe UI", 7),
            fg=self.TEXT_MUTED,
            bg=self.BG_CARD,
            selectcolor=self.BG_METRIC,
            activebackground=self.BG_CARD,
            activeforeground=self.TEXT_PRIMARY,
            cursor="hand2",
        ).pack(side=tk.RIGHT)

        ctrl_row = tk.Frame(card, bg=self.BG_CARD)
        ctrl_row.pack(fill=tk.X)

        self._make_button(ctrl_row, "▶ Start / Apply", self._on_start_llamacpp_gui, bg="#059669", fg="#ffffff", padx=8, pady=2).pack(side=tk.LEFT, padx=(0, 2))
        self._make_button(ctrl_row, "■ Stop / Free RAM", lambda: threading.Thread(target=self.manager.stop_service, args=("llamacpp",), daemon=True).start(), bg="#991b1b", fg="#ffffff", padx=8, pady=2).pack(side=tk.LEFT, padx=2)
        self._make_button(ctrl_row, "🌐 Web Chat", lambda: webbrowser.open(f"http://127.0.0.1:{int(mcfg.get('port', 8080))}"), bg="#0891b2", fg="#ffffff", padx=8, pady=2).pack(side=tk.LEFT, padx=2)
        self._make_button(ctrl_row, "🎛 Studio UI", lambda: webbrowser.open(f"http://127.0.0.1:{HUB_CONTROL_PORT}/llamacpp"), bg="#1e293b", fg=self.TEXT_PRIMARY, padx=7, pady=2).pack(side=tk.RIGHT)

    def _make_metric_cell(self, parent: tk.Frame, col: int, title: str, initial: str) -> tk.Label:
        cell = tk.Frame(parent, bg=self.BG_METRIC)
        cell.grid(row=0, column=col, sticky="w", padx=3)
        tk.Label(cell, text=title, font=("Segoe UI", 7, "bold"), fg=self.TEXT_MUTED, bg=self.BG_METRIC).pack(anchor="w")
        val_lbl = tk.Label(cell, text=initial, font=("Consolas", 8, "bold"), fg=self.TEXT_PRIMARY, bg=self.BG_METRIC)
        val_lbl.pack(anchor="w")
        return val_lbl

    @staticmethod
    def _make_button(
        parent: tk.Widget,
        text: str,
        command,
        bg: str = "#1e293b",
        fg: str = "#f8fafc",
        padx: int = 10,
        pady: int = 5,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=bg,
            activeforeground=fg,
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            bd=0,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )

    # ------------------------------------------------------------------
    # UI Actions & Floating Widget Controls
    # ------------------------------------------------------------------
    def set_floating_meter_visible(self, visible: bool) -> bool:
        if visible:
            self.floating_widget.show()
        else:
            self.floating_widget.hide()
        self.manager.update_power_config({"show_floating_meter": bool(visible)})
        if hasattr(self, "var_show_float"):
            self.var_show_float.set(bool(visible))
        return bool(visible)

    def toggle_floating_meter(self) -> bool:
        target = not self.floating_widget.is_visible()
        return self.set_floating_meter_visible(target)

    def toggle_floating_meter_threadsafe(self) -> bool:
        done = threading.Event()
        result = {"visible": False}

        def _do() -> None:
            result["visible"] = self.toggle_floating_meter()
            done.set()

        self.root.after(0, _do)
        done.wait(timeout=1.5)
        return bool(result["visible"])

    def _on_toggle_hub_startup(self) -> None:
        enabled = bool(self.var_hub_startup.get())
        self.manager.set_run_on_windows_startup(enabled)

    def _on_set_port(self, sid: str, entry: tk.Entry) -> None:
        raw = entry.get().strip()
        if not raw.isdigit():
            messagebox.showerror("Invalid Port", "Please enter a valid numeric port (1024 - 65535).")
            return
        ok, msg = self.manager.change_service_port(sid, int(raw))
        if not ok:
            messagebox.showwarning("Port Change", msg)
        else:
            self.switch_log_target("hub")

    def _on_randomize_port(self, sid: str, entry: tk.Entry) -> None:
        ok, new_port, msg = self.manager.randomize_service_port(sid)
        if ok:
            entry.delete(0, tk.END)
            entry.insert(0, str(new_port))
            self.switch_log_target("hub")
        else:
            messagebox.showwarning("Randomize Port", msg)

    def _on_test_qwen_tts_gui(self) -> None:
        def _test() -> None:
            ok, msg = self.manager.test_qwen_tts_voice()
            if ok:
                messagebox.showinfo("Qwen3-TTS GPU Test", f"✓ {msg}")
            else:
                messagebox.showerror("Qwen3-TTS GPU Test", f"✖ {msg}")

        threading.Thread(target=_test, daemon=True).start()

    def _on_start_llamacpp_gui(self) -> None:
        sel = self.cbo_models.get().strip()
        ctx_raw = self.cbo_llama_ctx.get().strip()
        updates = {}
        if sel and sel in self._llama_model_paths:
            updates["model_path"] = self._llama_model_paths[sel]
        if ctx_raw.isdigit():
            updates["ctx_size"] = int(ctx_raw)
        if updates:
            self.manager.update_llamacpp_config(updates, restart=True)
        else:
            self.manager.start_service("llamacpp")
        self.switch_log_target("llamacpp")

    def switch_log_target(self, target: str) -> None:
        self.current_log_target = target
        for tid, btn in self.log_tab_buttons.items():
            btn.configure(bg="#2563eb" if tid == target else "#1e293b")
        self._update_log_box(force_scroll=True)

    def _clear_current_log(self) -> None:
        self.manager.clear_logs(self.current_log_target)
        self._update_log_box(force_scroll=True)

    # ------------------------------------------------------------------
    # Refresh Loops
    # ------------------------------------------------------------------
    def _refresh_ui_loop(self) -> None:
        try:
            snap = self.manager.get_snapshot()
            self._last_snapshot = snap

            sys_s = snap.get("system", {})
            pwr = snap.get("power", {})
            gpu = sys_s.get("gpu", {})
            ai_tot = sys_s.get("ai_totals", {})
            pcfg = pwr.get("config", {})
            cur = pcfg.get("currency", "€")

            ts_str = f"Tailscale: {snap['tailscale_ip']}" if snap.get("tailscale_ip") else "Local"
            self.lbl_summary.configure(
                text=f"{snap['online_count']} / {snap['total_count']} Apps Online   •   {ts_str}   •   Port: {HUB_CONTROL_PORT}   •   Power: ~{pwr.get('wall_watts', '--')} W"
            )
            self.var_hub_startup.set(snap["run_hub_on_startup"])

            # Update Header floating widget button label
            if self.floating_widget.is_visible():
                self.btn_float_hdr.configure(text="📌 Power Widget (ON)", bg="#1e3a8a")
            else:
                self.btn_float_hdr.configure(text="📌 Power Widget", bg="#1e293b")

            # Always-Visible Top Telemetry Strip
            cpu_pct = float(sys_s.get("cpu_percent", 0.0))
            self.lbl_strip_cpu_val.configure(text=f"{cpu_pct:.1f}% • {pwr.get('cpu_watts', 0):.1f}W")
            self.lbl_strip_cpu_sub.configure(
                text=f"{sys_s.get('cpu_name', 'CPU')[:28]} ({sys_s.get('cpu_cores_physical', '?')}C/{sys_s.get('cpu_cores_logical', '?')}T) • {pwr.get('cpu_power_source', '')}"
            )
            self._draw_bar(self.bar_strip_cpu, cpu_pct, self.BLUE)

            ram_pct = float(sys_s.get("ram_percent", 0.0))
            self.lbl_strip_ram_val.configure(text=f"{sys_s.get('ram_used_gb', 0)}/{sys_s.get('ram_total_gb', 32)} GB")
            self.lbl_strip_ram_sub.configure(
                text=f"{ram_pct:.1f}% • AI RSS {format_mb(ai_tot.get('memory_mb', 0))} / Cmt {format_mb(ai_tot.get('commit_mb', 0))}"
            )
            self._draw_bar(self.bar_strip_ram, ram_pct, self.PURPLE)

            v_used = gpu.get("vram_used_mb", 0)
            v_tot = gpu.get("vram_total_mb", 4096)
            v_pct = min(100.0, (v_used * 100.0) / max(1, v_tot))
            self.lbl_strip_gpu_val.configure(text=f"{gpu.get('gpu_util', 0)}% • {pwr.get('gpu_watts', 0):.1f}W")
            self.lbl_strip_gpu_sub.configure(
                text=f"{gpu.get('name', 'GPU').replace('NVIDIA GeForce ', '')} • {v_used}/{v_tot}MB • {gpu.get('temp_c', 0)}°C"
            )
            self._draw_bar(self.bar_strip_gpu, v_pct, self.GREEN)

            wall_w = float(pwr.get("wall_watts", 0.0))
            today = pwr.get("today", {})
            sess = pwr.get("session", {})
            self.lbl_strip_pwr_val.configure(text=f"~{wall_w:.1f} W")
            self.lbl_strip_pwr_sub.configure(
                text=f"Today {today.get('kwh', 0):.3f}kWh ({cur}{today.get('cost', 0):.2f}) • Peak {sess.get('peak_watts', 0):.0f}W"
            )
            self._draw_bar(self.bar_strip_pwr, min(100.0, (wall_w / 320.0) * 100.0), self.AMBER)

            # Update Floating Power Meter Widget
            self.floating_widget.update(pwr)

            # System Tray Icon & Live Power Tooltip
            if self.tray_icon:
                need_icon = snap["online_count"] != self._last_online_count
                need_title = need_icon or abs(wall_w - self._last_tray_power) >= 2.0
                if need_icon:
                    self._last_online_count = snap["online_count"]
                    try:
                        self.tray_icon.icon = create_tray_icon_image(snap["online_count"])
                    except Exception:
                        pass
                if need_title:
                    self._last_tray_power = wall_w
                    tip = (
                        f"ServiceHub • ~{wall_w:.0f}W (CPU {pwr.get('cpu_watts',0):.0f}W | "
                        f"GPU {pwr.get('gpu_watts',0):.0f}W) • Today {today.get('kwh',0):.2f}kWh • "
                        f"{snap['online_count']}/{snap['total_count']} Online"
                    )
                    try:
                        self.tray_icon.title = tip[:120]
                    except Exception:
                        pass

            self._render_active_tab_details(snap)

        except Exception:
            pass
        self.root.after(1200, self._refresh_ui_loop)

    def _render_active_tab_details(self, snap: Dict) -> None:
        if self.active_tab == "services":
            self._render_services_tab(snap)
        elif self.active_tab == "consumers":
            self._render_consumers_tab(snap)
        elif self.active_tab == "power":
            self._render_power_tab(snap)

    def _render_services_tab(self, snap: Dict) -> None:
        for s in snap["services"]:
            w = self.card_widgets.get(s["id"])
            if not w:
                continue
            status = s["status"]
            if status == "ONLINE":
                w["lbl_status"].configure(text="● ONLINE", fg="#34d399", bg="#064e3b")
            elif status == "STARTING":
                w["lbl_status"].configure(text="◐ STARTING", fg="#fbbf24", bg="#78350f")
            elif status == "ERROR":
                w["lbl_status"].configure(text="✖ ERROR", fg="#f87171", bg="#7f1d1d")
            else:
                w["lbl_status"].configure(text="○ STOPPED", fg="#94a3b8", bg="#1e293b")

            w["lbl_cpu_val"].configure(text=f"{s.get('cpu_percent', 0.0)}%" if status == "ONLINE" else "—")
            mem_mb = float(s.get("memory_mb", 0.0) or 0.0)
            cmt_mb = float(s.get("commit_mb", 0.0) or 0.0)
            if mem_mb > 0 and cmt_mb > mem_mb * 1.5 and cmt_mb > 200:
                ram_txt = f"{format_mb(mem_mb)} ({format_mb(cmt_mb)})"
            else:
                ram_txt = format_mb(mem_mb)
            w["lbl_ram_val"].configure(text=ram_txt)

            vram_mb = float(s.get("vram_mb", 0.0) or 0.0)
            gpu_pct = float(s.get("gpu_percent", 0.0) or 0.0)
            w["lbl_vram_val"].configure(
                text=f"{vram_mb:.0f}M" if vram_mb > 0 else (f"{gpu_pct:.0f}%" if gpu_pct > 0 else "—")
            )

            w["lbl_port_val"].configure(text=f":{s['port']}")
            w["lbl_pid_val"].configure(text=str(s["pid"]) if s["pid"] else "—")
            w["lbl_up_val"].configure(text=format_uptime(s["uptime_sec"]))
            w["btn_dash"].configure(text=f"🌐 :{s['port']}")
            w["var_auto"].set(s["auto_start"])

            if self.root.focus_get() != w["ent_port"]:
                cur_txt = w["ent_port"].get().strip()
                if cur_txt != str(s["port"]):
                    w["ent_port"].delete(0, tk.END)
                    w["ent_port"].insert(0, str(s["port"]))

        # Qwen3-TTS updates
        qwen_info = next((m for m in snap.get("ai_models", []) if m["id"] == "qwen3_tts"), None)
        if qwen_info and "qwen3_tts" in self.card_widgets:
            qw = self.card_widgets["qwen3_tts"]
            q_status = qwen_info["status"]
            if q_status == "ONLINE":
                qw["lbl_status"].configure(text="● ONLINE", fg="#34d399", bg="#064e3b")
            else:
                qw["lbl_status"].configure(text="○ STOPPED", fg="#94a3b8", bg="#1e293b")
            qw["lbl_cpu_val"].configure(text=f"{qwen_info.get('cpu_percent', 0.0)}%" if q_status == "ONLINE" else "—")
            qw["lbl_ram_val"].configure(text=format_mb(qwen_info.get("memory_mb", 0)))
            qw["lbl_port_val"].configure(text=f":{qwen_info['port']}")
            qw["lbl_pid_val"].configure(text=str(qwen_info["pid"]) if qwen_info["pid"] else "—")
            qw["lbl_up_val"].configure(text=format_uptime(qwen_info["uptime_sec"]))
            if "var_auto" in qw:
                qw["var_auto"].set(bool(qwen_info.get("auto_start", False)))

        # llama.cpp updates
        lc = snap.get("llamacpp", {})
        l_status = lc.get("status", "STOPPED")
        if l_status == "ONLINE":
            self.lbl_llama_status.configure(text="● ONLINE", fg="#34d399", bg="#064e3b")
        elif l_status == "STARTING":
            self.lbl_llama_status.configure(text="◐ LOADING", fg="#fbbf24", bg="#78350f")
        else:
            self.lbl_llama_status.configure(text="○ STOPPED", fg="#94a3b8", bg="#1e293b")

        gpu = lc.get("gpu", {})
        v_used = gpu.get("vram_used_mb", 0)
        v_tot = gpu.get("vram_total_mb", 4096)
        self.lbl_llama_vram.configure(text=f"{v_used}/{v_tot} MB")
        self.lbl_llama_ram.configure(text=f"{lc.get('memory_gb', 0.0)} GB" if lc.get("memory_gb") else "—")

        met = lc.get("metrics", {})
        p_tps = met.get("prompt_tps")
        e_tps = met.get("eval_tps")
        self.lbl_llama_speed.configure(text=f"{p_tps or '--'} / {e_tps or '--'} t/s")
        pid_txt = str(lc.get("pid")) if lc.get("pid") else "—"
        ctx_k = int(lc.get("loaded_ctx", 65536)) // 1024
        self.lbl_llama_pid.configure(text=f"{pid_txt} / {ctx_k}K")
        self.var_llama_auto.set(bool(lc.get("config", {}).get("auto_start", False)))

        avail = lc.get("available_models", [])
        display_names = [f"{m['name']} ({m['size_gb']} GB)" for m in avail]
        self._llama_model_paths = {f"{m['name']} ({m['size_gb']} GB)": m["path"] for m in avail}
        if display_names and tuple(display_names) != tuple(self.cbo_models["values"] or ()):
            self.cbo_models["values"] = display_names
            cur_mp = lc.get("config", {}).get("model_path", "")
            matched = next((dn for dn, mp in self._llama_model_paths.items() if mp.lower() == cur_mp.lower()), "")
            if matched:
                self.cbo_models.set(matched)
            elif not self.cbo_models.get():
                self.cbo_models.set(display_names[0])

    def _render_consumers_tab(self, snap: Dict) -> None:
        sys_s = snap.get("system", {})
        pwr = snap.get("power", {})
        top_ai = sys_s.get("top_ai_consumer")
        ai_tot = sys_s.get("ai_totals", {})

        if top_ai:
            self.lbl_top_ai_spot.configure(
                text=f"🔥 #1 Top AI Consumer: {top_ai['name']} [{top_ai['category']}] — CPU {top_ai['cpu_percent']}% • RSS {format_mb(top_ai['memory_mb'])} / Commit {format_mb(top_ai['commit_mb'])} • VRAM {top_ai['vram_mb']:.0f}MB • ~{top_ai['est_watts']}W"
            )
        else:
            self.lbl_top_ai_spot.configure(text="No active AI apps or models detected.")

        self.lbl_ai_stack_tot.configure(
            text=f"AI Stack ({ai_tot.get('count', 0)}): CPU {ai_tot.get('cpu_percent', 0)}% • RSS {format_mb(ai_tot.get('memory_mb', 0))} • Cmt {format_mb(ai_tot.get('commit_mb', 0))} • VRAM {ai_tot.get('vram_mb', 0):.0f}MB • ~{ai_tot.get('est_watts', 0)}W"
        )

        items = list(sys_s.get("top_ai_consumers", []) if self.consumer_scope == "ai" else sys_s.get("top_system_processes", []))
        sorters = {
            "impact": lambda x: (x.get("impact_score", 0), x.get("effective_ram_mb", 0)),
            "ram": lambda x: (x.get("effective_ram_mb", 0), x.get("cpu_percent", 0)),
            "cpu": lambda x: (x.get("cpu_percent", 0), x.get("effective_ram_mb", 0)),
            "gpu": lambda x: (x.get("vram_mb", 0), x.get("gpu_percent", 0)),
            "power": lambda x: (x.get("est_watts", 0), x.get("impact_score", 0)),
        }
        items.sort(key=sorters.get(self.consumer_sort, sorters["impact"]), reverse=True)

        for iid in self.tree_consumers.get_children():
            self.tree_consumers.delete(iid)

        for idx, it in enumerate(items):
            prefix = "🏆 " if idx == 0 and self.consumer_scope == "ai" else ""
            gpu_str = f"{it.get('gpu_percent', 0):.1f}%" if it.get("gpu_percent", 0) > 0 else "0.0%"
            vram_str = f"{it.get('vram_mb', 0):.0f} MB" if it.get("vram_mb", 0) > 0 else (
                f"{it.get('gpu_shared_mb', 0):.0f}M shr" if it.get("gpu_shared_mb", 0) > 5 else "—"
            )
            self.tree_consumers.insert(
                "",
                tk.END,
                values=(
                    f"{prefix}{it.get('name', '?')} ({it.get('pid_count', 1)}p)",
                    it.get("category", "System"),
                    f"{it.get('cpu_percent', 0):.1f}%",
                    format_mb(it.get("memory_mb", 0)),
                    format_mb(it.get("commit_mb", 0)),
                    gpu_str,
                    vram_str,
                    f"~{it.get('est_watts', 0):.1f} W",
                    f"{it.get('impact_score', 0):.1f}%",
                ),
            )

        # Draw Load Chart (CPU%, RAM%, GPU%)
        pts = pwr.get("history", [])
        cv = self.canvas_load
        cv.delete("all")
        cw = max(200, cv.winfo_width())
        ch = max(80, cv.winfo_height())
        if len(pts) >= 2:
            for pct_line in (25, 50, 75):
                y = ch - 8 - (pct_line / 100.0) * (ch - 16)
                cv.create_line(30, y, cw - 6, y, fill="#1e293b", dash=(3, 3))
                cv.create_text(4, y, text=f"{pct_line}%", anchor="w", fill="#64748b", font=("Consolas", 7))

            for key, col in [("cpu_pct", self.BLUE), ("ram_pct", self.PURPLE), ("gpu_pct", self.GREEN)]:
                coords = []
                for idx, pt in enumerate(pts):
                    x = 32 + (idx / (len(pts) - 1)) * (cw - 40)
                    val = max(0.0, min(100.0, float(pt.get(key, 0.0))))
                    y = ch - 8 - (val / 100.0) * (ch - 16)
                    coords.extend([x, y])
                cv.create_line(*coords, fill=col, width=2.0)

            last = pts[-1]
            self.lbl_load_chart_info.configure(
                text=f"Now: CPU {last.get('cpu_pct',0)}% • RAM {last.get('ram_pct',0)}% • GPU {last.get('gpu_pct',0)}%"
            )

    def _render_power_tab(self, snap: Dict) -> None:
        pwr = snap.get("power", {})
        pcfg = pwr.get("config", {})
        cur = pcfg.get("currency", "€")

        wall_w = float(pwr.get("wall_watts", 0.0))
        cpu_w = float(pwr.get("cpu_watts", 0.0))
        gpu_w = float(pwr.get("gpu_watts", 0.0))
        rest_w = float(pwr.get("rest_watts", 30.0))
        psu_w = float(pwr.get("psu_loss_watts", 0.0))

        self.lbl_pwr_hero_watts.configure(text=f"~{wall_w:.1f} W")
        self.lbl_pwr_sensors.configure(text=pwr.get("sensor_summary", ""))

        denom = max(wall_w, 1.0)
        for key, val in [("cpu", cpu_w), ("gpu", gpu_w), ("rest", rest_w), ("psu", psu_w)]:
            b = self.pwr_bars[key]
            b["lbl"].configure(text=f"{val:.1f} W ({(val * 100.0 / denom):.0f}%)")
            self._draw_bar(b["bar"], (val * 100.0) / denom, b["col"])

        # Power Graph
        pts = pwr.get("history", [])
        cv = self.canvas_power
        cv.delete("all")
        cw = max(240, cv.winfo_width())
        ch = max(100, cv.winfo_height())
        if len(pts) >= 2:
            vals = [float(p.get("wall_w", 0.0)) for p in pts]
            max_w = max(100.0, max(vals) * 1.12)
            min_w = min(vals)
            avg_w = sum(vals) / len(vals)
            peak_w = max(vals)
            self.lbl_pwr_graph_stats.configure(
                text=f"Min {min_w:.0f}W • Avg {avg_w:.0f}W • Peak {peak_w:.0f}W • 1m Avg {pwr.get('wall_avg_1m', wall_w):.0f}W"
            )
            for frac in (0.25, 0.5, 0.75, 1.0):
                y = ch - 10 - frac * (ch - 20)
                cv.create_line(40, y, cw - 8, y, fill="#1e293b", dash=(3, 3))
                cv.create_text(4, y, text=f"{int(round(max_w * frac))}W", anchor="w", fill="#64748b", font=("Consolas", 7))

            for key, col, w_px in [("wall_w", "#fbbf24", 2.4), ("cpu_w", self.BLUE, 1.6), ("gpu_w", self.GREEN, 1.6)]:
                coords = []
                for idx, pt in enumerate(pts):
                    x = 42 + (idx / (len(pts) - 1)) * (cw - 52)
                    v = max(0.0, float(pt.get(key, 0.0)))
                    y = ch - 10 - (v / max_w) * (ch - 20)
                    coords.extend([x, y])
                cv.create_line(*coords, fill=col, width=w_px)

        sess = pwr.get("session", {})
        today = pwr.get("today", {})
        tot = pwr.get("totals", {})

        self.pwr_summary_cards["session"]["val"].configure(
            text=f"{sess.get('kwh', 0):.4f} kWh ({cur}{sess.get('cost', 0):.2f})"
        )
        self.pwr_summary_cards["session"]["sub"].configure(
            text=f"Avg {sess.get('avg_watts', 0)}W • Peak {sess.get('peak_watts', 0)}W • {format_duration_hm(sess.get('seconds', 0))}"
        )

        self.pwr_summary_cards["today"]["val"].configure(
            text=f"{today.get('kwh', 0):.4f} kWh ({cur}{today.get('cost', 0):.2f})"
        )
        self.pwr_summary_cards["today"]["sub"].configure(
            text=f"Avg {today.get('avg_watts', 0)}W • Peak {today.get('peak_watts', 0)}W • {format_duration_hm(today.get('tracked_seconds', 0))}"
        )

        self.pwr_summary_cards["week"]["val"].configure(
            text=f"7d: {tot.get('last_7d_kwh', 0):.2f} kWh ({cur}{tot.get('last_7d_cost', 0):.2f})"
        )
        self.pwr_summary_cards["week"]["sub"].configure(
            text=f"All-time: {tot.get('all_time_kwh', 0):.2f} kWh ({cur}{tot.get('all_time_cost', 0):.2f} • {tot.get('all_time_hours', 0):.1f}h)"
        )

        self.pwr_summary_cards["monthly"]["val"].configure(
            text=f"{tot.get('est_monthly_kwh_24_7', 0):.1f} kWh ({cur}{tot.get('est_monthly_cost_24_7', 0):.2f})"
        )
        self.pwr_summary_cards["monthly"]["sub"].configure(
            text=f"24/7 rate • Usage est: {tot.get('est_monthly_kwh_usage', 0):.1f} kWh ({cur}{tot.get('est_monthly_cost_usage', 0):.2f})"
        )

        # Daily history tree
        for iid in self.tree_daily.get_children():
            self.tree_daily.delete(iid)
        for d in pwr.get("daily_history", []):
            self.tree_daily.insert(
                "",
                tk.END,
                values=(
                    d.get("date", ""),
                    f"{d.get('kwh', 0):.4f}",
                    f"{cur}{d.get('cost', 0):.2f}",
                    f"{d.get('avg_watts', 0):.1f} W",
                    f"{d.get('peak_watts', 0):.1f} W",
                    format_duration_hm(d.get("tracked_seconds", 0)),
                ),
            )

        self.var_show_float.set(bool(pcfg.get("show_floating_meter", False)))
        focus_w = self.root.focus_get()
        if focus_w not in (self.ent_kwh_cost, self.ent_currency, self.ent_base_w, self.ent_psu_eff):
            self._sync_entry(self.ent_kwh_cost, str(pcfg.get("kwh_cost", 0.18)))
            self._sync_entry(self.ent_currency, str(cur))
            self._sync_entry(self.ent_base_w, str(pcfg.get("base_system_watts", 30.0)))
            self._sync_entry(self.ent_psu_eff, str(int(round(float(pcfg.get("psu_efficiency", 0.86)) * 100))))

    @staticmethod
    def _sync_entry(entry: tk.Entry, value: str) -> None:
        if entry.get().strip() != value:
            entry.delete(0, tk.END)
            entry.insert(0, value)

    def _refresh_logs_loop(self) -> None:
        self._update_log_box(force_scroll=False)
        self.root.after(1800, self._refresh_logs_loop)

    def _update_log_box(self, force_scroll: bool = False) -> None:
        try:
            content = self.manager.read_tail_logs(self.current_log_target)
            current_view = self.txt_logs.get("1.0", tk.END)
            if content.strip() != current_view.strip():
                yview = self.txt_logs.yview()
                at_bottom = force_scroll or (yview[1] >= 0.96)
                self.txt_logs.delete("1.0", tk.END)
                self.txt_logs.insert(tk.END, content)
                if at_bottom:
                    self.txt_logs.see(tk.END)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # System Tray & Window Visibility
    # ------------------------------------------------------------------
    def _start_tray_icon(self) -> None:
        menu = pystray.Menu(
            pystray.MenuItem("Open ServiceHub Control Center", lambda icon, item: self.show_window_threadsafe(), default=True),
            pystray.MenuItem("Open Hub in Browser", lambda icon, item: webbrowser.open(f"http://127.0.0.1:{HUB_CONTROL_PORT}")),
            pystray.MenuItem("⚡ Toggle Floating Power Meter", lambda icon, item: self.toggle_floating_meter_threadsafe()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Hermes Agent",
                pystray.Menu(
                    pystray.MenuItem("Open Dashboard", lambda icon, item: self.manager.open_dashboard("hermes")),
                    pystray.MenuItem("Start Hermes", lambda icon, item: self.manager.start_service("hermes")),
                    pystray.MenuItem("Stop Hermes", lambda icon, item: self.manager.stop_service("hermes")),
                ),
            ),
            pystray.MenuItem(
                "AutoPoster Studio",
                pystray.Menu(
                    pystray.MenuItem("Open Dashboard", lambda icon, item: self.manager.open_dashboard("autoposter")),
                    pystray.MenuItem("Start AutoPoster", lambda icon, item: self.manager.start_service("autoposter")),
                    pystray.MenuItem("Stop AutoPoster", lambda icon, item: self.manager.stop_service("autoposter")),
                ),
            ),
            pystray.MenuItem(
                "GTA VI AutoClipper",
                pystray.Menu(
                    pystray.MenuItem("Open Dashboard", lambda icon, item: self.manager.open_dashboard("autoclipper")),
                    pystray.MenuItem("Start AutoClipper", lambda icon, item: self.manager.start_service("autoclipper")),
                    pystray.MenuItem("Stop AutoClipper", lambda icon, item: self.manager.stop_service("autoclipper")),
                ),
            ),
            pystray.MenuItem(
                "Argon Quant Trading Bot",
                pystray.Menu(
                    pystray.MenuItem("Open Dashboard", lambda icon, item: self.manager.open_dashboard("trading_bot")),
                    pystray.MenuItem("Start Trading Bot", lambda icon, item: self.manager.start_service("trading_bot")),
                    pystray.MenuItem("Stop Trading Bot", lambda icon, item: self.manager.stop_service("trading_bot")),
                ),
            ),
            pystray.MenuItem(
                "OpenClaw Agent",
                pystray.Menu(
                    pystray.MenuItem("Open Dashboard", lambda icon, item: self.manager.open_dashboard("openclaw")),
                    pystray.MenuItem("Start OpenClaw", lambda icon, item: self.manager.start_service("openclaw")),
                    pystray.MenuItem("Stop OpenClaw", lambda icon, item: self.manager.stop_service("openclaw")),
                ),
            ),
            pystray.MenuItem(
                "Phone Orchestrator",
                pystray.Menu(
                    pystray.MenuItem("Open Dashboard", lambda icon, item: self.manager.open_dashboard("orchestrator")),
                    pystray.MenuItem("Start Orchestrator", lambda icon, item: self.manager.start_service("orchestrator")),
                    pystray.MenuItem("Stop Orchestrator", lambda icon, item: self.manager.stop_service("orchestrator")),
                ),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "AI Models",
                pystray.Menu(
                    pystray.MenuItem("Start llama.cpp Server", lambda icon, item: self.manager.start_service("llamacpp")),
                    pystray.MenuItem("Stop llama.cpp Server (Free RAM/VRAM)", lambda icon, item: self.manager.stop_service("llamacpp")),
                    pystray.MenuItem("Open llama.cpp Studio UI", lambda icon, item: webbrowser.open(f"http://127.0.0.1:{HUB_CONTROL_PORT}/llamacpp")),
                    pystray.MenuItem("Open llama.cpp Chat UI (:8080)", lambda icon, item: self.manager.open_dashboard("llamacpp")),
                    pystray.MenuItem("Start Qwen3-TTS GPU", lambda icon, item: self.manager.start_service("qwen3_tts")),
                    pystray.MenuItem("Stop Qwen3-TTS GPU", lambda icon, item: self.manager.stop_service("qwen3_tts")),
                ),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("▶ Start All Services", lambda icon, item: self.manager.start_all()),
            pystray.MenuItem("■ Stop All Services", lambda icon, item: self.manager.stop_all()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit (Stop All & Exit)", lambda icon, item: self.quit_completely(stop_services=True)),
            pystray.MenuItem("Quit Hub Only", lambda icon, item: self.quit_completely(stop_services=False)),
        )
        self.tray_icon = pystray.Icon(
            "AntigravityServiceHub",
            create_tray_icon_image(3),
            "Antigravity ServiceHub",
            menu,
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def hide_to_tray(self) -> None:
        self.root.withdraw()
        self.manager.log_hub("Window minimized to System Tray.")

    def show_window_threadsafe(self) -> None:
        self.root.after(0, self._restore_window)

    def _restore_window(self) -> None:
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        self.root.focus_force()

    def confirm_quit_all(self) -> None:
        ans = messagebox.askyesnocancel(
            "Quit Antigravity ServiceHub",
            "Do you want to stop all running background apps before exiting ServiceHub?\n\n"
            "• Click YES to stop all services and exit.\n"
            "• Click NO to exit ServiceHub but leave apps running.\n"
            "• Click CANCEL to stay in ServiceHub.",
        )
        if ans is None:
            return
        self.quit_completely(stop_services=bool(ans))

    def quit_completely(self, stop_services: bool = True) -> None:
        def _shutdown() -> None:
            self.manager.shutdown_telemetry()
            if stop_services:
                self.manager.stop_all()
            if self.tray_icon:
                try:
                    self.tray_icon.stop()
                except Exception:
                    pass
            self.root.after(0, self.root.destroy)
            os._exit(0)

        threading.Thread(target=_shutdown, daemon=True).start()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    if notify_existing_instance():
        sys.exit(0)
    minimized = "--startup" in sys.argv or "--tray" in sys.argv
    app = ServiceHubApp(start_minimized=minimized)
    app.run()
