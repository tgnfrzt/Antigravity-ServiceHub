# ⚡ Antigravity ServiceHub

![Status: Production Utility](https://img.shields.io/badge/Status-Active%20Utility-10b981?style=flat)
![Platform: Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11-3b82f6?style=flat)
![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab?style=flat)

**Antigravity ServiceHub** is a unified Windows background orchestrator, native Tkinter + System Tray controller, Tailscale TCP bridge, and hardware telemetry/power monitor for local AI agents and automation apps — running with **zero visible CMD windows**.

---

## ✨ Core Features

- **Zero-CMD Process Orchestration (`service_manager.py`)**: Starts, monitors, restarts, and cleanly stops child process trees (`AutoPoster`, `autoClipper`, `Argon Quant V5`, `Hermes Agent`, `OpenClaw`, `Phone Orchestrator`, `Qwen3-TTS`, and `llama-server`) using `pythonw.exe`, `CREATE_NO_WINDOW`, and automatic log rotation.
- **Automatic Tailscale Bridge & HTTP Host Normalization**: Detects localhost-only services (`127.0.0.1:<port>`) and exposes them seamlessly over your Tailscale interface, rewriting HTTP `Host:` headers on ingress so security-strict dashboards (like Hermes) load cleanly from remote laptops/phones.
- **On-Demand AI Engine Lifecycle (`/api/ensure`)**: Other apps wake `llamacpp` or `qwen3_tts` via ServiceHub (`GET/POST /api/ensure`) and cleanly release them afterward without spawning competing GPU servers.
- **Live Hardware Telemetry & Calibrated PC Power Meter (`system_telemetry.py`)**:
  - Reads NVIDIA NVML (`nvml.dll` with `nvidia-smi` fallback) + Windows PDH (`Intel RAPL` CPU package/cores power + per-PID GPU Dedicated/Shared VRAM & engine load).
  - Attributes CPU, RAM RSS/Commit, VRAM, GPU %, and estimated Watts per managed AI app and sub-model process.
  - Tracks session, daily, 7-day, 30-day, and all-time energy cost (`kWh`), plus an optional always-on-top floating desktop power widget.
- **Dual UI**: Native dark-mode desktop dashboard + Windows System Tray (`hub_main.pyw`) AND responsive Web Control Hub (`hub_web_server.py` on port `31950`, plus `/llamacpp` Studio UI).

---

## 🚀 Quick Setup

1. Copy the template config and set your local working directories, ports, and model paths:
   ```powershell
   copy config.example.json config.json
   ```
2. Install Python dependencies:
   ```powershell
   pip install psutil pillow pystray
   ```
3. Launch silently via `Launch_ServiceHub.vbs` or directly:
   ```powershell
   pythonw hub_main.pyw
   ```
4. Open the Web Control Hub at `http://127.0.0.1:31950` (or `http://<your-tailscale-ip>:31950`).

> All machine-specific paths (`config.json`), runtime logs (`logs/`), and energy history (`power_history.json`) stay local and are excluded from git.
