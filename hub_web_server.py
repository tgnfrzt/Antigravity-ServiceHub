import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

from service_manager import HUB_CONTROL_PORT, ServiceHubManager

WEB_HUB_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Antigravity ServiceHub — Unified Background & AI Model Manager</title>
<style>
  :root {
    --bg: #0b0f19;
    --card: #131b2e;
    --card-border: #1e293b;
    --text: #f8fafc;
    --muted: #94a3b8;
    --green: #10b981;
    --amber: #f59e0b;
    --red: #ef4444;
    --blue: #3b82f6;
    --purple: #a855f7;
    --pink: #ec4899;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: var(--bg);
    color: var(--text);
    padding: 24px;
    max-width: 1280px;
    margin: 0 auto;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: var(--card);
    border: 1px solid var(--card-border);
    padding: 18px 24px;
    border-radius: 14px;
    margin-bottom: 22px;
    flex-wrap: wrap;
    gap: 14px;
  }
  .brand h1 { font-size: 20px; font-weight: 700; letter-spacing: -0.3px; }
  .brand p { font-size: 13px; color: var(--muted); margin-top: 3px; }
  .top-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  button {
    background: #1e293b;
    color: var(--text);
    border: 1px solid #334155;
    padding: 7px 13px;
    border-radius: 8px;
    cursor: pointer;
    font-size: 13px;
    font-weight: 600;
    transition: all 0.15s;
  }
  button:hover { background: #334155; }
  button.primary { background: var(--blue); border-color: #2563eb; color: #fff; }
  button.primary:hover { background: #2563eb; }
  button.success { background: #059669; border-color: #10b981; color: #fff; }
  button.success:hover { background: #047857; }
  button.danger { background: #991b1b; border-color: #dc2626; color: #fff; }
  button.danger:hover { background: #7f1d1d; }
  button.amber { background: #d97706; border-color: #f59e0b; color: #fff; }
  button.amber:hover { background: #b45309; }
  button.pink { background: #db2777; border-color: #ec4899; color: #fff; }
  button.pink:hover { background: #be185d; }
  .section-title {
    font-size: 14px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: var(--muted);
    margin: 20px 0 12px 4px;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: 16px;
    margin-bottom: 22px;
  }
  .card-item {
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 14px;
    padding: 18px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
  .card-title { font-size: 16px; font-weight: 700; }
  .card-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .badge {
    font-size: 11px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 999px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    white-space: nowrap;
  }
  .badge.ONLINE { background: rgba(16,185,129,0.18); color: #34d399; border: 1px solid rgba(16,185,129,0.4); }
  .badge.STARTING { background: rgba(245,158,11,0.18); color: #fbbf24; border: 1px solid rgba(245,158,11,0.4); }
  .badge.STOPPED, .badge.STOPPING { background: rgba(148,163,184,0.15); color: #94a3b8; border: 1px solid rgba(148,163,184,0.3); }
  .badge.ERROR { background: rgba(239,68,68,0.18); color: #f87171; border: 1px solid rgba(239,68,68,0.4); }
  .metrics {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 6px;
    background: #0f172a;
    padding: 9px 10px;
    border-radius: 10px;
    border: 1px solid #1e293b;
  }
  .metric-label { font-size: 9px; color: var(--muted); text-transform: uppercase; }
  .metric-val { font-size: 12px; font-weight: 700; margin-top: 2px; font-family: Consolas, monospace; }
  .row { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .port-input {
    background: #0f172a;
    border: 1px solid #334155;
    color: var(--text);
    padding: 5px 8px;
    border-radius: 6px;
    width: 80px;
    font-family: Consolas, monospace;
    font-size: 12px;
  }
  select {
    background: #0f172a;
    border: 1px solid #334155;
    color: var(--text);
    padding: 6px 10px;
    border-radius: 6px;
    font-size: 13px;
  }
  .logs-box {
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 14px;
    padding: 18px;
  }
  pre {
    background: #070a12;
    border: 1px solid #1e293b;
    border-radius: 10px;
    padding: 14px;
    height: 270px;
    overflow-y: auto;
    font-family: Consolas, 'Courier New', monospace;
    font-size: 12px;
    color: #cbd5e1;
    margin-top: 12px;
    white-space: pre-wrap;
  }
  .vram-pill {
    background: #0f172a;
    border: 1px solid #334155;
    padding: 6px 10px;
    border-radius: 8px;
    font-size: 12px;
    font-family: Consolas, monospace;
    color: #38bdf8;
  }
  .power-pill {
    background: rgba(245, 158, 11, 0.14);
    border: 1px solid rgba(245, 158, 11, 0.45);
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 700;
    font-family: Consolas, monospace;
    color: #fbbf24;
    white-space: nowrap;
  }
  .telemetry-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 14px;
    margin-bottom: 16px;
  }
  .tel-card {
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 14px;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .tel-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }
  .tel-title {
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: var(--muted);
  }
  .tel-hero {
    font-size: 24px;
    font-weight: 800;
    font-family: Consolas, monospace;
    color: var(--text);
  }
  .tel-sub {
    font-size: 12px;
    color: var(--muted);
    line-height: 1.4;
  }
  .tel-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 2px;
  }
  .chip {
    background: #0f172a;
    border: 1px solid #1e293b;
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-family: Consolas, monospace;
    color: #cbd5e1;
  }
  .source-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #38bdf8;
    white-space: nowrap;
  }
  /* Native <progress> styling per modern-web-guidance */
  progress.meter-bar,
  progress.impact-bar {
    appearance: none;
    border: 0 solid;
    overflow: clip;
    width: 100%;
    height: 9px;
    --progress-bar-radius: 999px;
    border-radius: var(--progress-bar-radius);
    background: #0f172a;
    box-shadow: inset 0 1px 2px rgb(0 0 0 / 0.35);
  }
  progress.impact-bar {
    height: 7px;
    min-width: 70px;
  }
  progress::-webkit-progress-bar {
    background: transparent;
  }
  progress::-webkit-progress-value {
    background: var(--progress-bar-fill, #3b82f6);
    border-radius: var(--progress-bar-radius, 999px);
    transition: inline-size 0.3s;
  }
  progress::-moz-progress-bar {
    background: var(--progress-bar-fill, #3b82f6);
    border-radius: var(--progress-bar-radius, 999px);
    transition: inline-size 0.3s;
  }
  .chart-card {
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 14px;
    padding: 14px 16px;
    margin-bottom: 20px;
  }
  .chart-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 8px;
  }
  .legend {
    display: flex;
    gap: 14px;
    font-size: 11px;
    color: var(--muted);
    flex-wrap: wrap;
  }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  details.cal-box {
    margin-top: 6px;
    background: #0f172a;
    border: 1px solid #1e293b;
    border-radius: 10px;
    padding: 8px 10px;
  }
  details.cal-box summary {
    cursor: pointer;
    font-size: 12px;
    font-weight: 600;
    color: #93c5fd;
    user-select: none;
  }
  .cal-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 8px;
    margin-top: 10px;
  }
  .cal-grid label {
    display: block;
    font-size: 10px;
    color: var(--muted);
    margin-bottom: 3px;
  }
  .cal-grid input {
    width: 100%;
    background: var(--card);
    border: 1px solid #334155;
    color: var(--text);
    padding: 5px 8px;
    border-radius: 6px;
    font-size: 12px;
    font-family: Consolas, monospace;
  }
  .consumers-panel {
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 22px;
  }
  .spotlight-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    background: rgba(245, 158, 11, 0.08);
    border: 1px solid rgba(245, 158, 11, 0.3);
    border-radius: 10px;
    padding: 10px 14px;
    margin-bottom: 12px;
  }
  .controls-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 10px;
  }
  .btn-group { display: flex; gap: 6px; flex-wrap: wrap; }
  button.active-tab {
    background: #2563eb;
    border-color: #3b82f6;
    color: #fff;
  }
  /* Responsive Table per modern-web-guidance */
  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
  }
  .table-wrapper {
    overflow: auto;
    max-inline-size: 100%;
    max-block-size: min(420px, 65vh);
    container-type: inline-size;
    border: 1px solid #1e293b;
    border-radius: 10px;
    background: #0f172a;
  }
  .consumers-table {
    width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    font-size: 12px;
    --label-2: "Type";
    --label-3: "CPU %";
    --label-4: "RAM (RSS / Commit)";
    --label-5: "GPU / VRAM";
    --label-6: "Est. W";
    --label-7: "Impact";
  }
  .consumers-table thead {
    position: sticky;
    inset-block-start: 0;
    z-index: 2;
    background: #162036;
  }
  .consumers-table th,
  .consumers-table td {
    padding: 9px 11px;
    text-align: left;
    border-bottom: 1px solid #1e293b;
    white-space: nowrap;
  }
  .consumers-table thead th {
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--muted);
    font-weight: 700;
  }
  .consumers-table tbody th {
    position: sticky;
    inset-inline-start: 0;
    z-index: 1;
    background: #0f172a;
    font-weight: 700;
    color: var(--text);
  }
  .consumers-table tbody tr:hover td,
  .consumers-table tbody tr:hover th {
    background: #152038;
  }
  .cat-pill {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    display: inline-block;
  }
  .cat-model { background: rgba(6, 182, 212, 0.16); color: #22d3ee; border: 1px solid rgba(6, 182, 212, 0.35); }
  .cat-app { background: rgba(139, 92, 246, 0.16); color: #c4b5fd; border: 1px solid rgba(139, 92, 246, 0.35); }
  .cat-hub { background: rgba(59, 130, 246, 0.16); color: #93c5fd; border: 1px solid rgba(59, 130, 246, 0.35); }
  .cat-sys { background: rgba(148, 163, 184, 0.14); color: #cbd5e1; border: 1px solid rgba(148, 163, 184, 0.25); }
  @container (width < 600px) {
    .consumers-table,
    .consumers-table thead,
    .consumers-table tbody,
    .consumers-table tr,
    .consumers-table th,
    .consumers-table td {
      display: block;
    }
    .consumers-table thead {
      display: none;
    }
    .consumers-table tr {
      margin-block-end: 10px;
      border: 1px solid #1e293b;
      border-radius: 8px;
      overflow: hidden;
    }
    .consumers-table tbody th {
      position: sticky;
      inset-block-start: 0;
      z-index: 2;
      background: #162036;
    }
    .consumers-table td {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }
    .consumers-table td:nth-child(2)::before { content: var(--label-2) ": "; color: var(--muted); font-weight: 600; }
    .consumers-table td:nth-child(3)::before { content: var(--label-3) ": "; color: var(--muted); font-weight: 600; }
    .consumers-table td:nth-child(4)::before { content: var(--label-4) ": "; color: var(--muted); font-weight: 600; }
    .consumers-table td:nth-child(5)::before { content: var(--label-5) ": "; color: var(--muted); font-weight: 600; }
    .consumers-table td:nth-child(6)::before { content: var(--label-6) ": "; color: var(--muted); font-weight: 600; }
    .consumers-table td:nth-child(7)::before { content: var(--label-7) ": "; color: var(--muted); font-weight: 600; }
  }
  .metrics-6 {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px 8px;
    background: #0f172a;
    padding: 9px 10px;
    border-radius: 10px;
    border: 1px solid #1e293b;
  }
  .daily-list {
    margin-top: 8px;
    display: flex;
    flex-direction: column;
    gap: 4px;
    max-height: 120px;
    overflow-y: auto;
    font-size: 11px;
    font-family: Consolas, monospace;
  }
  .daily-row {
    display: flex;
    justify-content: space-between;
    padding: 3px 6px;
    background: var(--card);
    border-radius: 5px;
    color: #cbd5e1;
  }
</style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>⚡ Antigravity ServiceHub</h1>
      <p id="summaryText">Zero-CMD Background Process & AI Model Orchestrator</p>
    </div>
    <div class="top-actions">
      <span id="hdrPowerPill" class="power-pill" title="Estimated total PC wall power draw">⚡ -- W</span>
      <button onclick="toggleFloatingMeter()" id="btnFloatMeter" title="Toggle Always-On Desktop Power Widget">📌 Floating Meter</button>
      <label style="font-size:13px;display:flex;align-items:center;gap:6px;cursor:pointer;">
        <input type="checkbox" id="chkStartup" onchange="toggleHubStartup(this.checked)" />
        Run on Windows Startup
      </label>
      <button class="success" onclick="apiCall('/api/start-all')">▶ Start All Apps</button>
      <button class="danger" onclick="apiCall('/api/stop-all')">■ Stop All Apps</button>
      <a href="/llamacpp" style="text-decoration:none;"><button style="background:#0891b2;color:#fff;border-color:#0891b2;">🦙 llama.cpp Studio</button></a>
      <button onclick="apiCall('/api/show-window')">🖥 Show Desktop UI</button>
    </div>
  </header>

  <!-- Section 0: System Hardware Telemetry & Always-On PC Power Meter -->
  <div class="section-title">⚡ System Telemetry & Always-On PC Power Meter</div>
  <div class="telemetry-grid">
    <!-- CPU Card -->
    <div class="tel-card">
      <div class="tel-head">
        <span class="tel-title">🖥 Processor (CPU)</span>
        <span class="source-badge" id="cpuPowerBadge">RAPL -- W</span>
      </div>
      <div class="tel-hero" id="cpuPctHero">--%</div>
      <progress id="progCpu" class="meter-bar" max="100" value="0" aria-label="CPU usage" style="--progress-bar-fill:#3b82f6;"></progress>
      <div class="tel-sub" id="cpuInfoSub">Detecting CPU...</div>
      <div class="tel-chips">
        <span class="chip" id="cpuCoresChip">Cores: --</span>
        <span class="chip" id="cpuPkgChip">Pkg: -- W</span>
      </div>
    </div>

    <!-- RAM Card -->
    <div class="tel-card">
      <div class="tel-head">
        <span class="tel-title">🧠 System Memory (RAM)</span>
        <span class="source-badge" id="ramPctBadge" style="color:#c4b5fd;border-color:rgba(139,92,246,0.4);background:rgba(139,92,246,0.14);">--%</span>
      </div>
      <div class="tel-hero" id="ramHero">-- / -- GB</div>
      <progress id="progRam" class="meter-bar" max="100" value="0" aria-label="RAM usage" style="--progress-bar-fill:#8b5cf6;"></progress>
      <div class="tel-sub" id="ramSub">AI Stack RAM & Commit footprint</div>
      <div class="tel-chips">
        <span class="chip" id="ramAiChip">AI Stack: -- GB</span>
        <span class="chip" id="ramSwapChip">Swap: -- GB</span>
      </div>
    </div>

    <!-- GPU Card -->
    <div class="tel-card">
      <div class="tel-head">
        <span class="tel-title">🎮 Graphics (GPU)</span>
        <span class="source-badge" id="gpuPowerBadge" style="color:#34d399;border-color:rgba(16,185,129,0.4);background:rgba(16,185,129,0.14);">NVML -- W</span>
      </div>
      <div class="tel-hero" id="gpuHero">--% • --°C</div>
      <progress id="progGpu" class="meter-bar" max="100" value="0" aria-label="GPU VRAM usage" style="--progress-bar-fill:#10b981;"></progress>
      <div class="tel-sub" id="gpuSub">NVIDIA GPU • VRAM</div>
      <div class="tel-chips">
        <span class="chip" id="gpuVramChip">VRAM: -- / -- MB</span>
        <span class="chip" id="gpuAiVramChip">AI VRAM: -- MB</span>
      </div>
    </div>

    <!-- Always-On Power Meter Card -->
    <div class="tel-card" style="border-color:rgba(245,158,11,0.4);">
      <div class="tel-head">
        <span class="tel-title" style="color:#fbbf24;">⚡ Always-On PC Power Meter</span>
        <span class="source-badge" id="pwrSourceBadge" style="color:#fbbf24;border-color:rgba(245,158,11,0.4);background:rgba(245,158,11,0.14);">Wall Est.</span>
      </div>
      <div class="tel-hero" id="pwrWallHero" style="color:#fbbf24;">~-- W</div>
      <div class="tel-chips" id="pwrBreakdownChips">
        <span class="chip" id="pwrCpuChip">CPU --W</span>
        <span class="chip" id="pwrGpuChip">GPU --W</span>
        <span class="chip" id="pwrRestChip">Sys ~--W</span>
        <span class="chip" id="pwrPsuChip">PSU ~--W</span>
      </div>
      <div class="tel-sub" id="pwrSummaryTxt">Today: -- kWh • Session Avg/Peak: --</div>
      <details class="cal-box" id="pwrCalDetails">
        <summary>⚙ Power Calibration &amp; Daily Log</summary>
        <div class="cal-grid">
          <div>
            <label for="inpKwhCost">kWh Price</label>
            <input id="inpKwhCost" type="number" step="0.01" min="0" onfocus="powerEditing=true" onblur="powerEditing=false" />
          </div>
          <div>
            <label for="inpCurrency">Currency</label>
            <input id="inpCurrency" type="text" maxlength="4" onfocus="powerEditing=true" onblur="powerEditing=false" />
          </div>
          <div>
            <label for="inpBaseWatts">Base Platform W</label>
            <input id="inpBaseWatts" type="number" step="1" min="5" max="200" onfocus="powerEditing=true" onblur="powerEditing=false" />
          </div>
          <div>
            <label for="inpPsuEff">PSU Efficiency %</label>
            <input id="inpPsuEff" type="number" step="1" min="60" max="98" onfocus="powerEditing=true" onblur="powerEditing=false" />
          </div>
        </div>
        <div style="display:flex;gap:6px;margin-top:8px;flex-wrap:wrap;">
          <button class="amber" onclick="savePowerConfig()">💾 Save</button>
          <button onclick="resetPowerSession()">↺ Reset Session</button>
          <span id="pwrCalMsg" style="font-size:11px;color:#34d399;align-self:center;"></span>
        </div>
        <div class="daily-list" id="dailyPowerList"></div>
      </details>
    </div>
  </div>

  <!-- Live Power & Load Sparkline Strip -->
  <div class="chart-card">
    <div class="chart-head">
      <strong style="font-size:13px;">📈 Live Power &amp; Resource History (Last 3 Minutes)</strong>
      <div class="legend">
        <span><i class="dot" style="background:#fbbf24;"></i> Total Wall W</span>
        <span><i class="dot" style="background:#3b82f6;"></i> CPU (RAPL W)</span>
        <span><i class="dot" style="background:#10b981;"></i> GPU (NVML W)</span>
        <span id="chartRangeInfo" style="color:var(--muted);font-family:Consolas,monospace;">Min/Avg/Peak: --</span>
      </div>
    </div>
    <svg id="powerChartSvg" viewBox="0 0 800 115" preserveAspectRatio="none" style="width:100%;height:110px;display:block;background:#070a12;border:1px solid #1e293b;border-radius:10px;"></svg>
  </div>

  <!-- Section 0B: Top Resource Consumers (AI Apps & Models vs All PC Processes) -->
  <div class="section-title">🔥 Top Resource Consumers (AI-Made Apps, Local Models &amp; PC Processes)</div>
  <div class="consumers-panel">
    <div class="spotlight-bar">
      <div id="topAiSpotlight" style="font-size:13px;font-weight:700;color:#fbbf24;">Scanning top AI consumers...</div>
      <div id="aiTotalsPill" style="font-size:12px;font-family:Consolas,monospace;color:#cbd5e1;">AI Totals: --</div>
    </div>
    <div class="controls-bar">
      <div class="btn-group">
        <button id="scope_ai" class="active-tab" onclick="setConsumerScope('ai')">🤖 AI Apps &amp; Models</button>
        <button id="scope_all" onclick="setConsumerScope('all')">💻 All PC Processes</button>
      </div>
      <div class="btn-group">
        <span style="font-size:11px;color:var(--muted);align-self:center;">Sort by:</span>
        <button id="sort_impact" class="active-tab" onclick="setConsumerSort('impact')">Impact</button>
        <button id="sort_ram" onclick="setConsumerSort('ram')">RAM / Commit</button>
        <button id="sort_cpu" onclick="setConsumerSort('cpu')">CPU</button>
        <button id="sort_gpu" onclick="setConsumerSort('gpu')">GPU / VRAM</button>
        <button id="sort_power" onclick="setConsumerSort('power')">Est. Power</button>
      </div>
    </div>
    <div tabindex="0" role="region" aria-labelledby="consumersCaption" class="table-wrapper">
      <table class="consumers-table">
        <caption id="consumersCaption" class="sr-only">Top resource consumers across AI apps, local AI models, and system processes</caption>
        <thead>
          <tr>
            <th>App / AI Model</th>
            <th>Type</th>
            <th>CPU %</th>
            <th>RAM (RSS / Commit)</th>
            <th>GPU / VRAM</th>
            <th>Est. W</th>
            <th>Impact</th>
          </tr>
        </thead>
        <tbody id="consumersTbody"></tbody>
      </table>
    </div>
  </div>

  <!-- Section 1: Autonomous Agents & Applications -->
  <div class="section-title">⚡ Autonomous Agents & Production Applications</div>
  <div class="grid" id="servicesGrid"></div>

  <!-- Section 2: AI Models & Inference Engines -->
  <div class="section-title">🧠 AI Models & Local Inference Engines</div>
  <div class="grid" id="modelsGrid"></div>

  <!-- Section 3: Live Output Logs -->
  <div class="logs-box">
    <div class="row">
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
        <strong style="font-size:13px;">Live Background Logs:</strong>
        <button onclick="selectLog('hermes')" id="tab_hermes">Hermes Agent</button>
        <button onclick="selectLog('llamacpp')" id="tab_llamacpp">llama.cpp</button>
        <button onclick="selectLog('autoposter')" id="tab_autoposter">AutoPoster</button>
        <button onclick="selectLog('autoclipper')" id="tab_autoclipper">AutoClipper</button>
        <button onclick="selectLog('trading_bot')" id="tab_trading_bot">Trading Bot</button>
        <button onclick="selectLog('openclaw')" id="tab_openclaw">OpenClaw</button>
        <button onclick="selectLog('orchestrator')" id="tab_orchestrator">Orchestrator</button>
        <button onclick="selectLog('qwen3_tts')" id="tab_qwen3_tts">Qwen3-TTS GPU</button>
        <button onclick="selectLog('hub')" id="tab_hub">ServiceHub</button>
      </div>
      <div style="display:flex;gap:8px;">
        <span id="testFeedback" style="font-size:12px;color:#10b981;font-weight:600;align-self:center;"></span>
        <button onclick="clearCurrentLog()">🗑 Clear Log</button>
      </div>
    </div>
    <pre id="logPre">Loading logs...</pre>
  </div>

<script>
let currentLogTarget = 'hermes';
let editingPort = {};
let powerEditing = false;
let consumerScope = 'ai';
let consumerSort = 'impact';
let lastSnapshot = null;

function escHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function fmtMem(mb) {
  if (!mb || mb <= 0) return '—';
  if (mb >= 1024) return (mb / 1024).toFixed(2) + ' GB';
  return mb.toFixed(0) + ' MB';
}

function fmtTimeSec(s) {
  if (!s || s <= 0) return '0m';
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

function fmtUptime(s) {
  if (!s || s <= 0) return '—';
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${sec}s`;
  return `${sec}s`;
}

function setConsumerScope(scope) {
  consumerScope = scope;
  document.getElementById('scope_ai')?.classList.toggle('active-tab', scope === 'ai');
  document.getElementById('scope_all')?.classList.toggle('active-tab', scope === 'all');
  if (lastSnapshot) renderConsumers(lastSnapshot.system || {});
}

function setConsumerSort(sortKey) {
  consumerSort = sortKey;
  ['impact', 'ram', 'cpu', 'gpu', 'power'].forEach(k => {
    document.getElementById('sort_' + k)?.classList.toggle('active-tab', k === sortKey);
  });
  if (lastSnapshot) renderConsumers(lastSnapshot.system || {});
}

async function savePowerConfig() {
  const msgEl = document.getElementById('pwrCalMsg');
  const payload = {
    kwh_cost: parseFloat(document.getElementById('inpKwhCost').value || '0.18'),
    currency: (document.getElementById('inpCurrency').value || '€').trim(),
    base_system_watts: parseFloat(document.getElementById('inpBaseWatts').value || '30'),
    psu_efficiency: Math.max(60, Math.min(98, parseFloat(document.getElementById('inpPsuEff').value || '86'))) / 100.0
  };
  powerEditing = false;
  const res = await apiCall('/api/power/config', payload);
  if (msgEl) {
    msgEl.textContent = res && res.ok ? '✓ Saved!' : '✖ Error';
    setTimeout(() => { msgEl.textContent = ''; }, 3000);
  }
}

async function resetPowerSession() {
  await apiCall('/api/power/reset-session', {});
  const msgEl = document.getElementById('pwrCalMsg');
  if (msgEl) {
    msgEl.textContent = '✓ Session reset';
    setTimeout(() => { msgEl.textContent = ''; }, 3000);
  }
}

async function toggleFloatingMeter() {
  await apiCall('/api/toggle-power-widget', {});
}

function renderPowerChart(history) {
  const svg = document.getElementById('powerChartSvg');
  if (!svg) return;
  const pts = history || [];
  if (pts.length < 2) {
    svg.innerHTML = '<text x="400" y="62" text-anchor="middle" fill="#64748b" font-size="12" font-family="Consolas,monospace">Collecting power &amp; telemetry samples...</text>';
    return;
  }
  const w = 800, h = 115, pad = 8;
  const maxW = Math.max(100, ...pts.map(p => p.wall_w || 0)) * 1.12;
  const minW = Math.min(...pts.map(p => p.wall_w || 0));
  const avgW = pts.reduce((a, b) => a + (b.wall_w || 0), 0) / pts.length;
  const peakW = Math.max(...pts.map(p => p.wall_w || 0));
  document.getElementById('chartRangeInfo').textContent =
    `Min ${minW.toFixed(0)}W • Avg ${avgW.toFixed(0)}W • Peak ${peakW.toFixed(0)}W`;

  const makePath = (key) => pts.map((p, i) => {
    const x = pad + (i / (pts.length - 1)) * (w - 2 * pad);
    const y = h - pad - ((Math.max(0, p[key] || 0) / maxW) * (h - 2 * pad));
    return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');

  const wallPath = makePath('wall_w');
  const cpuPath = makePath('cpu_w');
  const gpuPath = makePath('gpu_w');
  const areaPath = wallPath + ` L${(w - pad).toFixed(1)},${h - pad} L${pad},${h - pad} Z`;

  svg.innerHTML = `
    <line x1="${pad}" y1="${(h/2).toFixed(1)}" x2="${w-pad}" y2="${(h/2).toFixed(1)}" stroke="#1e293b" stroke-dasharray="4 4" />
    <text x="12" y="16" fill="#64748b" font-size="10" font-family="Consolas,monospace">${Math.round(maxW)}W</text>
    <text x="12" y="${h-10}" fill="#64748b" font-size="10" font-family="Consolas,monospace">0W</text>
    <path d="${areaPath}" fill="rgba(251, 191, 36, 0.12)" />
    <path d="${wallPath}" fill="none" stroke="#fbbf24" stroke-width="2.2" />
    <path d="${cpuPath}" fill="none" stroke="#3b82f6" stroke-width="1.6" />
    <path d="${gpuPath}" fill="none" stroke="#10b981" stroke-width="1.6" />
  `;
}

function renderConsumers(sys) {
  const aiList = sys.top_ai_consumers || [];
  const allList = sys.top_system_processes || [];
  const topAi = sys.top_ai_consumer;
  const aiTot = sys.ai_totals || {};

  const spot = document.getElementById('topAiSpotlight');
  if (topAi) {
    const ramStr = topAi.commit_mb > topAi.memory_mb * 1.4
      ? `${fmtMem(topAi.memory_mb)} RSS (${fmtMem(topAi.commit_mb)} Commit)`
      : fmtMem(topAi.memory_mb);
    spot.textContent = `🔥 #1 Top AI Consumer: ${topAi.name} [${topAi.category}] — CPU ${topAi.cpu_percent}% • RAM ${ramStr} • VRAM ${topAi.vram_mb} MB • ~${topAi.est_watts}W`;
  } else {
    spot.textContent = 'No active AI apps or local models detected right now.';
  }
  document.getElementById('aiTotalsPill').textContent =
    `AI Stack Total (${aiTot.count || 0}): CPU ${aiTot.cpu_percent || 0}% • RAM ${fmtMem(aiTot.memory_mb)} (Commit ${fmtMem(aiTot.commit_mb)}) • VRAM ${Math.round(aiTot.vram_mb || 0)} MB • ~${aiTot.est_watts || 0}W`;

  const list = [...(consumerScope === 'ai' ? aiList : allList)];
  const sorters = {
    impact: (a, b) => (b.impact_score - a.impact_score) || ((b.effective_ram_mb || 0) - (a.effective_ram_mb || 0)),
    ram: (a, b) => ((b.effective_ram_mb || 0) - (a.effective_ram_mb || 0)) || (b.cpu_percent - a.cpu_percent),
    cpu: (a, b) => (b.cpu_percent - a.cpu_percent) || ((b.effective_ram_mb || 0) - (a.effective_ram_mb || 0)),
    gpu: (a, b) => ((b.vram_mb - a.vram_mb) || (b.gpu_percent - a.gpu_percent)),
    power: (a, b) => (b.est_watts - a.est_watts) || (b.impact_score - a.impact_score),
  };
  list.sort(sorters[consumerSort] || sorters.impact);

  const tbody = document.getElementById('consumersTbody');
  if (!list.length) {
    tbody.innerHTML = '<tr><th scope="row">No matching processes</th><td colspan="6" style="color:var(--muted);">Waiting for process telemetry...</td></tr>';
    return;
  }

  tbody.innerHTML = list.map((item, idx) => {
    const catCls = item.category === 'AI Model' ? 'cat-model'
      : item.category === 'AI App' ? 'cat-app'
      : item.category === 'Hub' ? 'cat-hub' : 'cat-sys';
    const commitNote = item.commit_mb > item.memory_mb * 1.4 && item.commit_mb > 150
      ? `<span style="color:#fbbf24;" title="Private committed virtual memory (${fmtMem(item.commit_mb)})">/ ${fmtMem(item.commit_mb)} cmt</span>`
      : `<span style="color:var(--muted);">/ ${fmtMem(item.commit_mb)}</span>`;
    const gpuStr = (item.vram_mb > 0 || item.gpu_percent > 0)
      ? `${item.gpu_percent}% • ${Math.round(item.vram_mb)} MB`
      : (item.gpu_shared_mb > 5 ? `0% • ${Math.round(item.gpu_shared_mb)}M shr` : '—');
    const fillCol = item.impact_score >= 30 ? '#ef4444' : item.impact_score >= 12 ? '#f59e0b' : '#3b82f6';
    const rankPrefix = idx === 0 && consumerScope === 'ai' ? '🏆 ' : '';
    return `<tr>
      <th scope="row">${rankPrefix}${escHtml(item.name)} <span style="font-size:10px;color:var(--muted);font-weight:400;">(${item.pid_count || 1}p)</span></th>
      <td><span class="cat-pill ${catCls}">${escHtml(item.category)}</span></td>
      <td style="font-family:Consolas,monospace;">${item.cpu_percent}%</td>
      <td style="font-family:Consolas,monospace;">${fmtMem(item.memory_mb)} ${commitNote}</td>
      <td style="font-family:Consolas,monospace;">${gpuStr}</td>
      <td style="font-family:Consolas,monospace;color:#fbbf24;">~${item.est_watts} W</td>
      <td>
        <div style="display:flex;align-items:center;gap:8px;">
          <progress class="impact-bar" max="100" value="${Math.min(100, item.impact_score)}" aria-label="Resource impact ${item.impact_score}%" style="--progress-bar-fill:${fillCol};"></progress>
          <span style="font-family:Consolas,monospace;font-size:11px;min-width:34px;">${item.impact_score}%</span>
        </div>
      </td>
    </tr>`;
  }).join('');
}

function renderSystemAndPower(data) {
  const sys = data.system || {};
  const pwr = data.power || {};
  const gpu = sys.gpu || {};
  const aiTot = sys.ai_totals || {};
  const pcfg = pwr.config || {};
  const cur = pcfg.currency || '€';

  // Header Power Pill & Floating Button State
  document.getElementById('hdrPowerPill').textContent = `⚡ ~${pwr.wall_watts ?? '--'} W`;
  const btnFloat = document.getElementById('btnFloatMeter');
  if (btnFloat) {
    btnFloat.textContent = pcfg.show_floating_meter ? '📌 Floating Meter (ON)' : '📌 Floating Meter';
    btnFloat.classList.toggle('active-tab', !!pcfg.show_floating_meter);
  }

  // CPU Card
  document.getElementById('cpuPctHero').textContent = `${sys.cpu_percent ?? 0}%`;
  document.getElementById('progCpu').value = Math.min(100, sys.cpu_percent || 0);
  document.getElementById('cpuPowerBadge').textContent = `${pwr.cpu_power_source || 'CPU'}: ${pwr.cpu_watts ?? 0} W`;
  document.getElementById('cpuInfoSub').textContent = `${sys.cpu_name || 'CPU'}${sys.cpu_freq_mhz ? ' • ' + sys.cpu_freq_mhz + ' MHz' : ''}`;
  document.getElementById('cpuCoresChip').textContent = `${sys.cpu_cores_physical || '--'}C / ${sys.cpu_cores_logical || '--'}T`;
  document.getElementById('cpuPkgChip').textContent = `Cores ${pwr.cpu_cores_watts ?? 0}W / Pkg ${pwr.cpu_watts ?? 0}W`;

  // RAM Card
  const ramPct = sys.ram_percent || 0;
  document.getElementById('ramHero').textContent = `${sys.ram_used_gb ?? '--'} / ${sys.ram_total_gb ?? '--'} GB`;
  document.getElementById('ramPctBadge').textContent = `${ramPct}%`;
  document.getElementById('progRam').value = Math.min(100, ramPct);
  document.getElementById('ramAiChip').textContent = `AI RSS ${fmtMem(aiTot.memory_mb)} • Cmt ${fmtMem(aiTot.commit_mb)}`;
  document.getElementById('ramSwapChip').textContent = `Swap ${sys.swap_used_gb || 0}/${sys.swap_total_gb || 0} GB`;

  // GPU Card
  const vUsed = gpu.vram_used_mb || 0;
  const vTot = gpu.vram_total_mb || 4096;
  const vPct = Math.min(100, Math.round((vUsed * 100) / Math.max(1, vTot)));
  document.getElementById('gpuHero').textContent = `${gpu.gpu_util ?? 0}% • ${gpu.temp_c ?? 0}°C`;
  document.getElementById('gpuPowerBadge').textContent = `${pwr.gpu_power_source || 'GPU'}: ${pwr.gpu_watts ?? 0}/${gpu.power_limit_w || 75}W`;
  document.getElementById('progGpu').value = vPct;
  document.getElementById('gpuSub').textContent = `${gpu.name || 'GPU'} • VRAM ${vPct}%`;
  document.getElementById('gpuVramChip').textContent = `VRAM ${vUsed}/${vTot} MB`;
  document.getElementById('gpuAiVramChip').textContent = `AI VRAM ${Math.round(aiTot.vram_mb || 0)} MB`;

  // Power Meter Card
  document.getElementById('pwrWallHero').textContent = `~${pwr.wall_watts ?? '--'} W`;
  document.getElementById('pwrSourceBadge').textContent = `${pwr.cpu_power_source || 'CPU'} + ${pwr.gpu_power_source || 'GPU'}`;
  document.getElementById('pwrCpuChip').textContent = `CPU ${pwr.cpu_watts ?? 0}W`;
  document.getElementById('pwrGpuChip').textContent = `GPU ${pwr.gpu_watts ?? 0}W`;
  document.getElementById('pwrRestChip').textContent = `Sys ~${pwr.rest_watts ?? 30}W`;
  document.getElementById('pwrPsuChip').textContent = `PSU ~${pwr.psu_loss_watts ?? 0}W`;

  const today = pwr.today || {};
  const sess = pwr.session || {};
  const tot = pwr.totals || {};
  document.getElementById('pwrSummaryTxt').textContent =
    `Today: ${(today.kwh || 0).toFixed(3)} kWh (${cur}${(today.cost || 0).toFixed(2)}) • Avg ${sess.avg_watts || 0}W / Peak ${sess.peak_watts || 0}W • Est. Mo: ${tot.est_monthly_kwh_24_7 || 0} kWh (${cur}${tot.est_monthly_cost_24_7 || 0})`;

  if (!powerEditing) {
    const elCost = document.getElementById('inpKwhCost');
    const elCur = document.getElementById('inpCurrency');
    const elBase = document.getElementById('inpBaseWatts');
    const elEff = document.getElementById('inpPsuEff');
    if (elCost && document.activeElement !== elCost) elCost.value = pcfg.kwh_cost ?? 0.18;
    if (elCur && document.activeElement !== elCur) elCur.value = cur;
    if (elBase && document.activeElement !== elBase) elBase.value = pcfg.base_system_watts ?? 30;
    if (elEff && document.activeElement !== elEff) elEff.value = Math.round((pcfg.psu_efficiency ?? 0.86) * 100);
  }

  const dailyList = document.getElementById('dailyPowerList');
  if (dailyList) {
    const days = (pwr.daily_history || []).slice(0, 7);
    dailyList.innerHTML = days.map(d =>
      `<div class="daily-row"><span>${d.date} (${fmtTimeSec(d.tracked_seconds)})</span><span>${d.kwh.toFixed(3)} kWh • ${cur}${d.cost.toFixed(2)} • Peak ${d.peak_watts}W</span></div>`
    ).join('') || '<div style="color:var(--muted);">No daily history yet.</div>';
  }

  renderPowerChart(pwr.history || []);
  renderConsumers(sys);
}

async function apiCall(path, body = {}) {
  try {
    const res = await fetch(path, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });
    const data = await res.json();
    await refreshState();
    return data;
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}

async function toggleHubStartup(enabled) {
  await apiCall('/api/hub-startup', {enabled});
}

async function applyPort(sid) {
  const el = document.getElementById('port_' + sid);
  if (!el) return;
  const port = parseInt(el.value, 10);
  editingPort[sid] = false;
  await apiCall('/api/change-port', {service_id: sid, port});
}

async function randomizePort(sid) {
  editingPort[sid] = false;
  await apiCall('/api/randomize-port', {service_id: sid});
}

async function testQwenTtsVoice() {
  const fb = document.getElementById('testFeedback');
  fb.textContent = '🔊 Synthesizing speech test (Qwen3-TTS GPU)...';
  const res = await apiCall('/api/model/test-qwen-tts', {voice: 'ryan_documentary', text: 'Qwen3-TTS GPU neural voice synthesized successfully.'});
  if (res && res.ok) {
    fb.textContent = '✓ ' + (res.message || 'Speech OK');
  } else {
    fb.textContent = '✖ ' + (res?.message || 'Error');
  }
  setTimeout(() => { fb.textContent = ''; }, 6000);
}

async function openServiceDashboard(sid, targetUrl, curStatus) {
  if (curStatus === 'ONLINE') {
    window.open(targetUrl, '_blank');
    return;
  }
  const win = window.open('about:blank', '_blank');
  const fb = document.getElementById('testFeedback');
  if (fb) fb.textContent = '⚡ Starting ' + sid + ' via ServiceHub before opening...';
  const res = await apiCall('/api/ensure', {service_id: sid, wait: 20});
  const host = window.location.hostname || '127.0.0.1';
  const dest = (res && res.dashboard_url)
    ? res.dashboard_url.replace('127.0.0.1', host).replace('localhost', host)
    : targetUrl;
  if (win) {
    win.location.href = dest;
  } else {
    window.open(dest, '_blank');
  }
  if (fb) setTimeout(() => { fb.textContent = ''; }, 3000);
}

async function applyLlamacppQuick() {
  const selM = document.getElementById('selLlamaModel');
  const selC = document.getElementById('selLlamaCtx');
  const fb = document.getElementById('testFeedback');
  fb.textContent = '⚡ Starting / Applying llama.cpp configuration...';
  const body = {};
  if (selM && selM.value) body.model_path = selM.value;
  if (selC && selC.value) body.ctx_size = parseInt(selC.value, 10);
  await apiCall('/api/llamacpp/config', {...body, restart: true});
  setTimeout(() => { fb.textContent = ''; }, 5000);
}

async function stopLlamacpp() {
  const fb = document.getElementById('testFeedback');
  fb.textContent = '■ Stopping llama-server & freeing memory...';
  await apiCall('/api/stop', {service_id: 'llamacpp'});
  setTimeout(() => { fb.textContent = ''; }, 5000);
}

function selectLog(target) {
  currentLogTarget = target;
  document.querySelectorAll('[id^="tab_"]').forEach(el => el.style.background = '#1e293b');
  const activeTab = document.getElementById('tab_' + target);
  if (activeTab) activeTab.style.background = '#2563eb';
  refreshLogs();
}

async function clearCurrentLog() {
  await apiCall('/api/clear-log', {target: currentLogTarget});
  await refreshLogs();
}

async function refreshState() {
  try {
    const res = await fetch('/api/state');
    const data = await res.json();
    lastSnapshot = data;
    const host = window.location.hostname || '127.0.0.1';

    document.getElementById('chkStartup').checked = data.run_hub_on_startup;
    const tsInfo = data.tailscale_ip && data.tailscale_ip !== 'Not detected' ? `  •  Tailscale: ${data.tailscale_ip}` : '';
    document.getElementById('summaryText').textContent =
      `${data.online_count} / ${data.total_count} Apps Online${tsInfo}`;

    renderSystemAndPower(data);

    // Render Services Grid
    const sGrid = document.getElementById('servicesGrid');
    sGrid.innerHTML = data.services.map(s => {
      const pVal = editingPort[s.id] ? (document.getElementById('port_' + s.id)?.value || s.port) : s.port;
      const remoteDashUrl = (s.dashboard_url || '').replace('127.0.0.1', host).replace('localhost', host);
      const ramTxt = s.memory_mb
        ? (s.commit_mb > s.memory_mb * 1.5 && s.commit_mb > 200
          ? `${fmtMem(s.memory_mb)} (${fmtMem(s.commit_mb)})`
          : fmtMem(s.memory_mb))
        : '—';
      const gpuTxt = s.vram_mb > 0
        ? `${Math.round(s.vram_mb)}M`
        : (s.gpu_percent > 0 ? `${s.gpu_percent}%` : '—');
      return `
      <div class="card-item">
        <div class="card-head">
          <div>
            <div class="card-title">${escHtml(s.name)}</div>
            <div class="card-sub">${escHtml(s.subtitle)}</div>
          </div>
          <span class="badge ${s.status}">${s.status}</span>
        </div>
        <div class="metrics-6">
          <div><div class="metric-label">CPU</div><div class="metric-val">${s.status === 'ONLINE' ? (s.cpu_percent ?? 0) + '%' : '—'}</div></div>
          <div><div class="metric-label">RAM / Cmt</div><div class="metric-val">${ramTxt}</div></div>
          <div><div class="metric-label">VRAM</div><div class="metric-val">${gpuTxt}</div></div>
          <div><div class="metric-label">Port</div><div class="metric-val">:${s.port}</div></div>
          <div><div class="metric-label">PID</div><div class="metric-val">${s.pid || '—'}</div></div>
          <div><div class="metric-label">Uptime</div><div class="metric-val">${fmtUptime(s.uptime_sec)}</div></div>
        </div>
        <div class="row">
          <div style="display:flex;align-items:center;gap:4px;">
            <span style="font-size:11px;color:var(--muted);">Port:</span>
            <input class="port-input" id="port_${s.id}" type="number" value="${pVal}"
              onfocus="editingPort['${s.id}']=true" onblur="editingPort['${s.id}']=false" />
            <button onclick="applyPort('${s.id}')">Set</button>
            <button onclick="randomizePort('${s.id}')" title="Pick random unused port">🎲</button>
          </div>
          <label style="font-size:11px;display:flex;align-items:center;gap:4px;cursor:pointer;">
            <input type="checkbox" ${s.auto_start ? 'checked' : ''}
              onchange="apiCall('/api/service-autostart', {service_id:'${s.id}', enabled:this.checked})" />
            Boot Start
          </label>
        </div>
        <div class="row" style="margin-top:2px;">
          <div style="display:flex;gap:6px;">
            <button class="success" onclick="apiCall('/api/start', {service_id:'${s.id}'})">▶ Start</button>
            <button class="danger" onclick="apiCall('/api/stop', {service_id:'${s.id}'})">■ Stop</button>
            <button onclick="apiCall('/api/restart', {service_id:'${s.id}'})">↻</button>
          </div>
          <button class="primary" onclick="openServiceDashboard('${s.id}', '${escHtml(remoteDashUrl)}', '${s.status}')">🌐 Open Dashboard</button>
        </div>
      </div>`;
    }).join('');

    // Render AI Models Grid (Qwen3-TTS + llama.cpp MoE Engine)
    const mGrid = document.getElementById('modelsGrid');
    const qwenTts = (data.ai_models || []).find(m => m.id === 'qwen3_tts') || {
      name: 'Qwen3-TTS 0.6B GPU Server',
      subtitle: 'Local CUDA Neural Voice Server',
      status: 'STOPPED',
      port: 8880,
      pid: null,
      memory_mb: 0,
      uptime_sec: 0
    };
    const lc = data.llamacpp || { status: 'STOPPED', gpu: {}, metrics: {}, available_models: [], config: {} };
    const prevSelModel = document.getElementById('selLlamaModel')?.value;
    const prevSelCtx = document.getElementById('selLlamaCtx')?.value;
    const curCfg = lc.config || {};
    const targetModel = prevSelModel || curCfg.model_path || '';
    const targetCtx = prevSelCtx || String(curCfg.ctx_size || 65536);

    const ggufOpts = (lc.available_models || []).map(m =>
      `<option value="${m.path.replace(/"/g, '&quot;')}" ${m.path === targetModel ? 'selected' : ''}>${m.name} (${m.size_gb} GB)</option>`
    ).join('');
    const ctxOpts = [65536, 32768, 16384, 8192].map(c =>
      `<option value="${c}" ${String(c) === String(targetCtx) ? 'selected' : ''}>${c/1024}K</option>`
    ).join('');

    const gpu = lc.gpu || {};
    const met = lc.metrics || {};
    const speedTxt = `${met.prompt_tps || '--'} / ${met.eval_tps || '--'} t/s`;
    const qwenDashUrl = `http://${host}:${qwenTts.port}/v1/audio/voices`;
    const llamaChatUrl = `http://${host}:${lc.port || 8080}`;

    const qwenPortVal = editingPort['qwen3_tts'] ? (document.getElementById('port_qwen3_tts')?.value || qwenTts.port) : qwenTts.port;
    const activeInsideModels = mGrid.contains(document.activeElement);
    if (!activeInsideModels) {
      mGrid.innerHTML = `
      <!-- Qwen3-TTS GPU Card -->
      <div class="card-item">
        <div class="card-head">
          <div>
            <div class="card-title">🔊 ${escHtml(qwenTts.name)}</div>
            <div class="card-sub">${escHtml(qwenTts.subtitle)}</div>
          </div>
          <span class="badge ${qwenTts.status}">${qwenTts.status}</span>
        </div>
        <div class="metrics">
          <div><div class="metric-label">Port</div><div class="metric-val">:${qwenTts.port}</div></div>
          <div><div class="metric-label">PID</div><div class="metric-val">${qwenTts.pid || '—'}</div></div>
          <div><div class="metric-label">RAM</div><div class="metric-val">${qwenTts.memory_mb ? fmtMem(qwenTts.memory_mb) : '—'}</div></div>
          <div><div class="metric-label">Uptime</div><div class="metric-val">${fmtUptime(qwenTts.uptime_sec)}</div></div>
        </div>
        <div class="row">
          <div style="display:flex;align-items:center;gap:4px;">
            <span style="font-size:11px;color:var(--muted);">Port:</span>
            <input class="port-input" id="port_qwen3_tts" type="number" value="${qwenPortVal}"
              onfocus="editingPort['qwen3_tts']=true" onblur="editingPort['qwen3_tts']=false" />
            <button onclick="applyPort('qwen3_tts')">Set</button>
          </div>
          <label style="font-size:11px;display:flex;align-items:center;gap:4px;cursor:pointer;">
            <input type="checkbox" ${qwenTts.auto_start ? 'checked' : ''}
              onchange="apiCall('/api/service-autostart', {service_id:'qwen3_tts', enabled:this.checked})" />
            Boot Start
          </label>
          <button class="pink" onclick="testQwenTtsVoice()">🔊 Test Voice API</button>
        </div>
        <div class="row" style="margin-top:2px;">
          <div style="display:flex;gap:6px;">
            <button class="success" onclick="apiCall('/api/start', {service_id:'qwen3_tts'})">▶ Start</button>
            <button class="danger" onclick="apiCall('/api/stop', {service_id:'qwen3_tts'})">■ Stop</button>
            <button onclick="apiCall('/api/restart', {service_id:'qwen3_tts'})">↻</button>
          </div>
          <button onclick="openServiceDashboard('qwen3_tts', '${escHtml(qwenDashUrl)}', '${qwenTts.status}')">Endpoint Info</button>
        </div>
      </div>

      <!-- llama.cpp Local MoE Server Card -->
      <div class="card-item">
        <div class="card-head">
          <div>
            <div class="card-title">🦙 llama.cpp Local MoE Server</div>
            <div class="card-sub">${escHtml(lc.active_model || 'Qwen3.6-35B-A3B')} • Port :${lc.port || 8080} • KV ${escHtml(curCfg.kv_type || 'q8_0')}</div>
          </div>
          <span class="badge ${lc.status}">${lc.status === 'STARTING' ? 'LOADING' : lc.status}</span>
        </div>
        <div class="metrics">
          <div><div class="metric-label">VRAM</div><div class="metric-val">${gpu.vram_used_mb || 0}/${gpu.vram_total_mb || 4096}M</div></div>
          <div><div class="metric-label">Proc RAM</div><div class="metric-val">${lc.memory_gb ? lc.memory_gb + ' GB' : '—'}</div></div>
          <div><div class="metric-label">In/Out t/s</div><div class="metric-val">${speedTxt}</div></div>
          <div><div class="metric-label">Ctx / PID</div><div class="metric-val">${Math.round((lc.loaded_ctx||65536)/1024)}K / ${lc.pid || '—'}</div></div>
        </div>
        <div class="row">
          <div style="display:flex;align-items:center;gap:6px;width:100%;">
            <select id="selLlamaModel" style="flex:1;">
              ${ggufOpts || '<option value="">No GGUFs found</option>'}
            </select>
            <select id="selLlamaCtx" style="width:72px;">${ctxOpts}</select>
            <label style="font-size:11px;display:flex;align-items:center;gap:4px;cursor:pointer;">
              <input type="checkbox" ${curCfg.auto_start ? 'checked' : ''}
                onchange="apiCall('/api/service-autostart', {service_id:'llamacpp', enabled:this.checked})" />
              Boot
            </label>
          </div>
        </div>
        <div class="row" style="margin-top:2px;">
          <div style="display:flex;gap:6px;">
            <button class="success" onclick="applyLlamacppQuick()">▶ Start / Apply</button>
            <button class="danger" onclick="stopLlamacpp()">■ Stop / Free</button>
            <button onclick="apiCall('/api/restart', {service_id:'llamacpp'})">↻</button>
          </div>
          <div style="display:flex;gap:6px;">
            <a href="${llamaChatUrl}" target="_blank" style="text-decoration:none;">
              <button style="background:#0891b2;color:#fff;border-color:#0891b2;">🌐 Web Chat</button>
            </a>
            <a href="/llamacpp" style="text-decoration:none;">
              <button class="primary">🎛 Studio UI</button>
            </a>
          </div>
        </div>
      </div>
    `;
    }

  } catch (e) {}
}

async function refreshLogs() {
  try {
    const res = await fetch('/api/logs?target=' + encodeURIComponent(currentLogTarget));
    const data = await res.json();
    const pre = document.getElementById('logPre');
    const atBottom = (pre.scrollHeight - pre.scrollTop - pre.clientHeight) < 40;
    pre.textContent = data.logs || '';
    if (atBottom) pre.scrollTop = pre.scrollHeight;
  } catch (e) {}
}

selectLog('hermes');
refreshState();
refreshLogs();
setInterval(refreshState, 1500);
setInterval(refreshLogs, 2000);
</script>
</body>
</html>
"""


LLAMACPP_STUDIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>llama.cpp MoE Studio — Antigravity ServiceHub</title>
<style>
  :root { --bg:#0b0f19; --card:#131b2e; --border:#1e293b; --text:#f8fafc; --muted:#94a3b8; --cyan:#06b6d4; --green:#10b981; --red:#ef4444; --amber:#f59e0b; }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { font-family:'Segoe UI',system-ui,sans-serif; background:var(--bg); color:var(--text); padding:24px; max-width:1240px; margin:0 auto; }
  header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; background:var(--card); border:1px solid var(--border); padding:16px 22px; border-radius:14px; margin-bottom:20px; }
  h1 { font-size:20px; } .sub { font-size:12px; color:var(--muted); margin-top:3px; }
  button { cursor:pointer; border:1px solid #334155; background:#1e293b; color:var(--text); font-weight:600; font-size:12px; padding:8px 13px; border-radius:8px; }
  button:hover { opacity:.9; }
  .btn-start { background:#059669; border-color:#059669; }
  .btn-stop { background:#991b1b; border-color:#991b1b; }
  .btn-cyan { background:#0891b2; border-color:#0891b2; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:16px; margin-bottom:18px; }
  .card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:18px; display:flex; flex-direction:column; gap:12px; }
  .card h2 { font-size:14px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); }
  .stat-grid { display:grid; grid-template-columns:repeat(2,1fr); gap:10px; }
  .stat { background:#0f172a; border:1px solid var(--border); border-radius:10px; padding:10px; }
  .stat-k { font-size:10px; color:var(--muted); text-transform:uppercase; }
  .stat-v { font-size:15px; font-weight:700; font-family:Consolas,monospace; margin-top:3px; }
  .bar-bg { background:#0f172a; border:1px solid var(--border); border-radius:8px; height:10px; overflow:hidden; margin-top:6px; }
  .bar-fill { height:100%; background:var(--cyan); transition:width .3s; }
  label { font-size:12px; color:var(--muted); display:block; margin-bottom:4px; }
  input, select, textarea { width:100%; background:#0f172a; border:1px solid #334155; color:var(--text); padding:8px 10px; border-radius:8px; font-size:13px; font-family:inherit; }
  .form-row { display:grid; grid-template-columns:repeat(2,1fr); gap:10px; }
  pre { background:#070a12; border:1px solid var(--border); border-radius:10px; padding:12px; height:240px; overflow:auto; font-family:Consolas,monospace; font-size:12px; color:#cbd5e1; white-space:pre-wrap; }
  .badge { font-size:11px; font-weight:700; padding:4px 10px; border-radius:999px; }
  .ONLINE { background:#064e3b; color:#34d399; } .STARTING { background:#78350f; color:#fbbf24; } .STOPPED,.ERROR { background:#1e293b; color:#94a3b8; }
</style>
</head>
<body>
<header>
  <div>
    <h1>🦙 llama.cpp Local MoE Studio</h1>
    <div class="sub">Direct CUDA + System RAM Hybrid Control Panel for Qwen3.6-35B-A3B & E:\\models</div>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
    <span id="statusBadge" class="badge STOPPED">STOPPED</span>
    <button class="btn-start" onclick="postApi('/api/start',{service_id:'llamacpp'})">▶ Start</button>
    <button class="btn-stop" onclick="postApi('/api/stop',{service_id:'llamacpp'})">■ Stop & Free RAM</button>
    <button onclick="postApi('/api/restart',{service_id:'llamacpp'})">↻ Restart</button>
    <a id="nativeChatLink" href="http://127.0.0.1:8080" target="_blank" style="text-decoration:none;"><button class="btn-cyan">🌐 Open llama.cpp Web Chat</button></a>
    <a href="/" style="text-decoration:none;"><button>← ServiceHub</button></a>
  </div>
</header>

<div class="grid">
  <div class="card">
    <h2>Live Hardware & Speed Telemetry</h2>
    <div class="stat-grid">
      <div class="stat"><div class="stat-k">GPU VRAM (GTX 1650)</div><div class="stat-v" id="vramTxt">—</div><div class="bar-bg"><div class="bar-fill" id="vramBar" style="width:0%;background:#f59e0b;"></div></div></div>
      <div class="stat"><div class="stat-k">System RAM Used</div><div class="stat-v" id="sysRamTxt">—</div><div class="bar-bg"><div class="bar-fill" id="ramBar" style="width:0%;"></div></div></div>
      <div class="stat"><div class="stat-k">llama-server Process RSS</div><div class="stat-v" id="procRamTxt">—</div></div>
      <div class="stat"><div class="stat-k">Prefill / Decode Speed</div><div class="stat-v" id="speedTxt">—</div></div>
      <div class="stat"><div class="stat-k">Active Model</div><div class="stat-v" id="activeModelTxt" style="font-size:12px;">—</div></div>
      <div class="stat"><div class="stat-k">PID / Context / Slots</div><div class="stat-v" id="slotTxt">—</div></div>
    </div>
  </div>

  <div class="card">
    <h2>Engine Launch & Memory Configuration</h2>
    <div>
      <label>GGUF Model (E:\\models)</label>
      <select id="cfgModel"></select>
    </div>
    <div class="form-row">
      <div><label>Model Alias (--alias)</label><input id="cfgAlias" type="text" /></div>
      <div><label>Context Window (-c)</label><select id="cfgCtx"><option value="65536">65536 (64K)</option><option value="32768">32768 (32K)</option><option value="16384">16384 (16K)</option><option value="8192">8192 (8K)</option></select></div>
    </div>
    <div class="form-row">
      <div><label>KV Cache Quant (-ctk / -ctv)</label><select id="cfgKv"><option value="q8_0">q8_0 (Recommended)</option><option value="q4_0">q4_0 (Ultra-Lean VRAM)</option><option value="f16">f16 (Unquantized)</option></select></div>
      <div><label>VRAM Reserve Target (--fit-target MiB)</label><input id="cfgFit" type="number" value="512" /></div>
    </div>
    <div class="form-row">
      <div><label>Thinking (--reasoning)</label><select id="cfgReasoning"><option value="off">off (Fast Direct Tool Calls)</option><option value="auto">auto (Think + DeepSeek Split)</option><option value="on">on (Always Think)</option></select></div>
      <div style="display:flex;align-items:flex-end;gap:12px;padding-bottom:6px;">
        <label style="display:flex;align-items:center;gap:6px;margin:0;cursor:pointer;"><input type="checkbox" id="cfgNoMmproj" style="width:auto;" checked /> --no-mmproj</label>
        <label style="display:flex;align-items:center;gap:6px;margin:0;cursor:pointer;"><input type="checkbox" id="cfgBoot" style="width:auto;" checked /> Boot Start</label>
      </div>
    </div>
    <div style="display:flex;justify-content:flex-end;">
      <button class="btn-start" onclick="saveAndApply()">💾 Save & Restart Engine</button>
    </div>
    <div id="cfgMsg" style="font-size:12px;color:#34d399;"></div>
  </div>
</div>

<div class="grid">
  <div class="card">
    <h2>Quick Speed Benchmark & Inference Check</h2>
    <textarea id="testPrompt" rows="3">Reply with ONLY: MOETEST_OK and 1 sentence explaining why MoE models run fast with 4GB VRAM + 32GB RAM.</textarea>
    <div style="display:flex;gap:10px;align-items:center;">
      <button class="btn-cyan" onclick="runBench()">⚡ Run Prompt Benchmark</button>
      <span id="benchStats" style="font-size:12px;color:var(--muted);font-family:Consolas,monospace;"></span>
    </div>
    <pre id="benchOut" style="height:150px;">Click Run Prompt Benchmark to test latency and tokens/sec...</pre>
  </div>

  <div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <h2>Live llama-server Output</h2>
      <button onclick="postApi('/api/clear-log',{target:'llamacpp'})">🗑 Clear</button>
    </div>
    <pre id="llamaLog">Loading logs...</pre>
  </div>
</div>

<script>
let cfgLoaded = false;
async function postApi(path, body={}) {
  const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  const d = await r.json();
  await refresh();
  return d;
}
async function refresh() {
  try {
    const r = await fetch('/api/state');
    const s = await r.json();
    const lc = s.llamacpp || {};
    const gpu = lc.gpu || {};
    const met = lc.metrics || {};
    const host = window.location.hostname || '127.0.0.1';
    document.getElementById('nativeChatLink').href = `http://${host}:${lc.port || 8080}`;

    const badge = document.getElementById('statusBadge');
    badge.textContent = lc.status === 'STARTING' ? 'LOADING' : (lc.status || 'STOPPED');
    badge.className = 'badge ' + (lc.status || 'STOPPED');

    const vu = gpu.vram_used_mb || 0, vt = gpu.vram_total_mb || 4096;
    document.getElementById('vramTxt').textContent = `${vu} / ${vt} MB (${gpu.gpu_util||0}% • ${gpu.temp_c||0}°C)`;
    document.getElementById('vramBar').style.width = Math.min(100, Math.round(vu*100/Math.max(1,vt))) + '%';

    const ru = lc.sys_ram_used_gb || 0, rt = lc.sys_ram_total_gb || 32;
    document.getElementById('sysRamTxt').textContent = `${ru} / ${rt} GB`;
    document.getElementById('ramBar').style.width = Math.min(100, Math.round(ru*100/Math.max(1,rt))) + '%';

    document.getElementById('procRamTxt').textContent = lc.memory_gb ? `${lc.memory_gb} GB` : 'Not loaded';
    document.getElementById('speedTxt').textContent = `${met.prompt_tps || '--'} / ${met.eval_tps || '--'} t/s`;
    document.getElementById('activeModelTxt').textContent = lc.active_model || '—';
    const busy = (lc.slots||[]).filter(x => x.is_processing).length;
    document.getElementById('slotTxt').textContent = `${lc.pid || '—'} / ${Math.round((lc.loaded_ctx||65536)/1024)}K / ${busy} busy`;

    const sel = document.getElementById('cfgModel');
    const c = lc.config || {};
    if (!cfgLoaded && (lc.available_models || []).length) {
      sel.innerHTML = lc.available_models.map(m => `<option value="${m.path}" ${m.path===c.model_path?'selected':''}>${m.name} (${m.size_gb} GB)</option>`).join('');
      document.getElementById('cfgAlias').value = c.alias || 'Qwen3.6-35B-A3B';
      document.getElementById('cfgCtx').value = String(c.ctx_size || 65536);
      document.getElementById('cfgKv').value = c.kv_type || 'q8_0';
      document.getElementById('cfgFit').value = String(c.fit_target || 512);
      document.getElementById('cfgReasoning').value = c.reasoning || 'off';
      document.getElementById('cfgNoMmproj').checked = c.no_mmproj !== false;
      document.getElementById('cfgBoot').checked = !!c.auto_start;
      cfgLoaded = true;
    }
  } catch (e) {}
}
async function saveAndApply() {
  const msg = document.getElementById('cfgMsg');
  msg.textContent = 'Saving configuration & restarting llama-server...';
  const res = await postApi('/api/llamacpp/config', {
    model_path: document.getElementById('cfgModel').value,
    alias: document.getElementById('cfgAlias').value.trim(),
    ctx_size: parseInt(document.getElementById('cfgCtx').value, 10),
    kv_type: document.getElementById('cfgKv').value,
    fit_target: parseInt(document.getElementById('cfgFit').value, 10),
    reasoning: document.getElementById('cfgReasoning').value,
    no_mmproj: document.getElementById('cfgNoMmproj').checked,
    auto_start: document.getElementById('cfgBoot').checked,
    restart: true
  });
  msg.textContent = res.message || 'Done.';
}
async function runBench() {
  const st = document.getElementById('benchStats');
  const out = document.getElementById('benchOut');
  st.textContent = 'Running inference...';
  const r = await fetch('/api/llamacpp/test', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({prompt:document.getElementById('testPrompt').value, max_tokens:160})});
  const d = await r.json();
  if (d.ok) {
    st.textContent = `Prefill: ${d.prompt_tps ?? '--'} t/s | Gen: ${d.eval_tps ?? '--'} t/s | ${d.elapsed_ms} ms`;
    out.textContent = d.content || '(empty)';
  } else {
    st.textContent = `Error (${d.elapsed_ms} ms)`;
    out.textContent = d.error || 'Failed';
  }
}
async function refreshLog() {
  try {
    const r = await fetch('/api/logs?target=llamacpp');
    const d = await r.json();
    const pre = document.getElementById('llamaLog');
    const atBot = (pre.scrollHeight - pre.scrollTop - pre.clientHeight) < 40;
    pre.textContent = d.logs || '';
    if (atBot) pre.scrollTop = pre.scrollHeight;
  } catch (e) {}
}
refresh(); refreshLog();
setInterval(refresh, 1500);
setInterval(refreshLog, 2000);
</script>
</body>
</html>
"""


def start_hub_http_server(
    manager: ServiceHubManager,
    on_show_window: Optional[Callable[[], None]] = None,
    on_toggle_power_widget: Optional[Callable[[], bool]] = None,
) -> Optional[ThreadingHTTPServer]:
    class HubRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            pass

        def _send_json(self, payload: dict, status: int = 200) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                raw = WEB_HUB_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if parsed.path == "/llamacpp":
                raw = LLAMACPP_STUDIO_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if parsed.path == "/api/state":
                self._send_json(manager.get_snapshot())
                return

            if parsed.path == "/api/telemetry":
                self._send_json({
                    "system": manager.telemetry.get_system_snapshot(),
                    "power": manager.telemetry.get_power_snapshot(),
                })
                return

            if parsed.path == "/api/logs":
                qs = parse_qs(parsed.query)
                target = qs.get("target", ["hermes"])[0]
                self._send_json({"target": target, "logs": manager.read_tail_logs(target)})
                return

            if parsed.path == "/api/ensure":
                qs = parse_qs(parsed.query)
                sid = qs.get("service_id", [""])[0]
                try:
                    wait_s = float(qs.get("wait", ["25"])[0])
                except Exception:
                    wait_s = 25.0
                self._send_json(manager.ensure_service_running(sid, wait_ready_s=wait_s))
                return

            self._send_json({"error": "Not found"}, status=404)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = {}
            if length > 0:
                try:
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                except Exception:
                    body = {}

            path = urlparse(self.path).path
            if path == "/api/show-window":
                if on_show_window:
                    on_show_window()
                self._send_json({"ok": True})
                return

            if path == "/api/toggle-power-widget":
                if on_toggle_power_widget:
                    visible = bool(on_toggle_power_widget())
                else:
                    cur = bool(manager.config.get("power_meter", {}).get("show_floating_meter", False))
                    cfg = manager.update_power_config({"show_floating_meter": not cur})
                    visible = bool(cfg.get("show_floating_meter", False))
                self._send_json({"ok": True, "visible": visible})
                return

            if path == "/api/power/config":
                cfg = manager.update_power_config(body if isinstance(body, dict) else {})
                self._send_json({"ok": True, "config": cfg})
                return

            if path == "/api/power/reset-session":
                manager.reset_power_session()
                self._send_json({"ok": True})
                return

            if path == "/api/ensure":
                sid = str(body.get("service_id", "")).strip()
                try:
                    wait_s = float(body.get("wait", 25.0))
                except Exception:
                    wait_s = 25.0
                self._send_json(manager.ensure_service_running(sid, wait_ready_s=wait_s))
                return

            if path == "/api/start":
                sid = body.get("service_id", "")
                manager.start_service(sid)
                self._send_json({"ok": True})
                return

            if path == "/api/stop":
                sid = body.get("service_id", "")
                threading.Thread(target=manager.stop_service, args=(sid,), daemon=True).start()
                self._send_json({"ok": True})
                return

            if path == "/api/restart":
                sid = body.get("service_id", "")
                manager.restart_service(sid)
                self._send_json({"ok": True})
                return

            if path == "/api/start-all":
                manager.start_all()
                self._send_json({"ok": True})
                return

            if path == "/api/stop-all":
                threading.Thread(target=manager.stop_all, daemon=True).start()
                self._send_json({"ok": True})
                return

            if path == "/api/hub-startup":
                manager.set_run_on_windows_startup(bool(body.get("enabled", True)))
                self._send_json({"ok": True})
                return

            if path == "/api/service-autostart":
                sid = body.get("service_id", "")
                manager.set_service_auto_start(sid, bool(body.get("enabled", False)))
                self._send_json({"ok": True})
                return

            if path == "/api/change-port":
                sid = body.get("service_id", "")
                port = int(body.get("port", 0))
                ok, msg = manager.change_service_port(sid, port)
                self._send_json({"ok": ok, "message": msg})
                return

            if path == "/api/randomize-port":
                sid = body.get("service_id", "")
                ok, port, msg = manager.randomize_service_port(sid)
                self._send_json({"ok": ok, "port": port, "message": msg})
                return

            if path == "/api/clear-log":
                target = body.get("target", "hermes")
                manager.clear_logs(target)
                self._send_json({"ok": True})
                return

            # AI Models & llama.cpp actions
            if path == "/api/model/test-qwen-tts":
                text = body.get("text", "Qwen3-TTS GPU is fully operational.")
                voice = body.get("voice", "ryan_documentary")
                ok, msg = manager.test_qwen_tts_voice(text, voice)
                self._send_json({"ok": ok, "message": msg})
                return

            if path == "/api/llamacpp/config":
                restart = bool(body.pop("restart", True))
                ok, msg = manager.update_llamacpp_config(body, restart=restart)
                self._send_json({"ok": ok, "message": msg})
                return

            if path == "/api/llamacpp/test":
                prompt = str(body.get("prompt", "Hello")).strip()
                max_tok = int(body.get("max_tokens", 128))
                res = manager.run_llamacpp_test(prompt, max_tok)
                self._send_json(res)
                return

            self._send_json({"error": "Unknown endpoint"}, status=404)

    class ReusableThreadingHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True

    try:
        server = ReusableThreadingHTTPServer(("0.0.0.0", HUB_CONTROL_PORT), HubRequestHandler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        manager.log_hub(f"ServiceHub Web Control Server active on http://0.0.0.0:{HUB_CONTROL_PORT} (Local & Tailscale)")
        return server
    except Exception as exc:
        manager.log_hub(f"Hub HTTP server bind note: {exc}")
        return None
