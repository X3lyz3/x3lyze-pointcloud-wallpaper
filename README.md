# X3LYZE — 4K Point-Cloud & Live Telemetry Console

![Preview](wallpaper/preview.jpg)

> **Interactive 4K HiDPI @ 60 FPS Wallpaper Engine Web Wallpaper** with high-contrast micro-dot / stipple / ASCII visuals, reactive 3D eye tracking, **Overdrive / Visual Rage mode** (pupil shatter cracks, eyelid spasms & screen tremor under high CPU/GPU load), 36-band FFT audio visualizer, and **universal real-time hardware telemetry for Windows & Linux** (zero pip dependencies!).

**[Русская версия](#-русская-инструкция) · [English Guide](#-english-guide) · [Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3851158880)**

---

## ✨ Key Features / Главные фичи

- **4K Native HiDPI @ 60 FPS Engine** — 3 switchable visual modes: `Fine Micro-Dots (Point-Cloud)`, `Dense Stipple Grain`, and `Classic ASCII`.
- **Universal Hardware & OS Auto-Detection (Any PC!)** — automatically detects **your** CPU, GPU (`NVIDIA`, `AMD`, `Intel`), RAM, Network I/O, Drives/Mounts, Hostname, OS & Architecture. Works out-of-the-box with zero hardcoded specs:
  - **Without bridge (Standby mode):** instantly detects your GPU model (via WebGL), CPU threads, OS & Arch right inside Wallpaper Engine.
  - **With 1-click Live Bridge (Windows & Linux):** live 1 Hz sensors (CPU load/peak/avg/cores/threads, GPU load/temp/fan/power/clock/VRAM, RAM, live network upload/download, disk usage). **Zero `pip` dependencies** — pure Python 3 standard library.
- **Overdrive / Visual Rage Mode** — when your PC hits heavy CPU/GPU load (or when you drag the built-in **`OVERDRIVE // VISUAL RAGE`** slider directly on your desktop!):
  - Jagged glowing **shatter cracks** erupt inside the black pupil and spiderweb across the iris
  - Involuntary asymmetric **eyelid spasms & nervous twitches**
  - Accelerating **churning vortex background** & micro **screen tremor**
- **Interactive 3D Eye & 4-Plane Depth Parallax** — smooth cursor gaze tracking, dynamic cast-shadow shift, compact constellation web around cursor, and pinpoint cursor trail.
- **1-Click Color Theme Presets** — `Noir Monochrome`, `Crimson Noir`, `Ghost Ice`, `Void Violet`, or full `Custom` RGB.
- **Media & 36-Band FFT Audio Engine** — dot-matrix album cover morph on track change, side EQ, and 36-band AGC frequency spectrum with mirror reflection.
- **Zen / Focus Mode** — double-click anywhere on the wallpaper to smoothly hide/restore the side panels.

---


### 🪟 Windows Setup (Wallpaper Engine)

#### Option 1: Steam Workshop (Recommended)
1. Subscribe on [Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3851158880) and apply the wallpaper in **Wallpaper Engine**.
   - Even without the telemetry bridge, the wallpaper automatically probes your GPU (WebGL), CPU thread count, OS, and architecture.
2. To enable **full live 1 Hz hardware telemetry** (CPU/GPU utilization, temps, fans, power, clocks, VRAM, RAM, network, drives):
   - Right-click the wallpaper in Wallpaper Engine → **Open in Explorer**.
   - Ensure [Python 3](https://www.python.org/downloads/) is installed (*"Add Python to PATH"* checked).
   - Double-click **`install_windows.bat`** — it verifies your hardware, starts the silent zero-window background bridge, and optionally adds it to Windows Startup.

#### Option 2: GitHub Clone
1. Clone or download this repository.
2. In **Wallpaper Engine**, click **Open Wallpaper** → **Open Offline Wallpaper** → select `wallpaper/index.html` (or copy `wallpaper/` into `.../wallpaper_engine/projects/myprojects/x3lyze_crimson_ascii/`).
3. Run **`bridge/install_windows.bat`** to activate live hardware telemetry.

---

### 🐧 Linux Setup (KDE Plasma / `linux-wallpaperengine` / WebView)

Native Linux support with **zero `pip` dependencies** (pure Python 3 stdlib reading `/proc`, `/sys/class/drm`, `hwmon`, and `libnvidia-ml.so.1`).

```bash
git clone https://github.com/X3lyz3/x3lyze-pointcloud-wallpaper.git
cd x3lyze-pointcloud-wallpaper
chmod +x bridge/install_linux.sh
./bridge/install_linux.sh
```

You can also pass a custom wallpaper folder path if needed:
```bash
./bridge/install_linux.sh /path/to/your/wallpaper/folder
```

- **KDE Plasma:** use [`wallpaper-engine-kde-plugin`](https://github.com/catsout/wallpaper-engine-kde-plugin) with Steam Workshop ID `3851158880` or `~/.local/share/wallpapers/x3lyze_crimson_ascii`.
- **`linux-wallpaperengine`:** `linux-wallpaperengine --screen-root DP-1 ~/.local/share/wallpapers/x3lyze_crimson_ascii`
- **GNOME / Hyprland / Sway:** load `file://$HOME/.local/share/wallpapers/x3lyze_crimson_ascii/index.html` via Hidamari or any WebView wallpaper daemon.

---

## 🖥️ Hardware Telemetry Support Matrix

| Metric | Windows (NVIDIA) | Windows (AMD / Intel) | Linux (NVIDIA) | Linux (AMD `amdgpu`) | Linux (Intel `i915`/`xe`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **OS / Hostname / Arch** | ✅ Registry + Socket | ✅ Registry + Socket | ✅ `/etc/os-release` | ✅ `/etc/os-release` | ✅ `/etc/os-release` |
| **CPU Name, Cores, Threads, Load, Peak/Avg** | ✅ Win32 API | ✅ Win32 API | ✅ `/proc/cpuinfo` & `stat` | ✅ `/proc/cpuinfo` & `stat` | ✅ `/proc/cpuinfo` & `stat` |
| **GPU Name & Core Load %** | ✅ `nvml.dll` | ✅ Registry + `pdh.dll` | ✅ `libnvidia-ml.so.1` | ✅ `drm/gpu_busy_percent` | ✅ `drm/gt_act_freq_mhz` |
| **GPU Temp / Fan / Power / Clock** | ✅ `nvml.dll` | ➖ `--` (clean fallback) | ✅ `libnvidia-ml.so.1` | ✅ `hwmon` + `pp_dpm_sclk` | ✅ `hwmon` + `gt_act_freq` |
| **VRAM Used / Total** | ✅ `nvml.dll` | ✅ Registry + `pdh.dll` | ✅ `libnvidia-ml.so.1` | ✅ `mem_info_vram_*` | ➖ Shared RAM |
| **RAM Used / Total** | ✅ `GlobalMemoryStatusEx` | ✅ `GlobalMemoryStatusEx` | ✅ `/proc/meminfo` | ✅ `/proc/meminfo` | ✅ `/proc/meminfo` |
| **Network Down / Up** | ✅ `iphlpapi.dll` | ✅ `iphlpapi.dll` | ✅ `/proc/net/dev` | ✅ `/proc/net/dev` | ✅ `/proc/net/dev` |
| **Storage Drives / Mounts** | ✅ `GetDiskFreeSpaceExW` | ✅ `GetDiskFreeSpaceExW` | ✅ `/proc/mounts` + `statvfs` | ✅ `/proc/mounts` + `statvfs` | ✅ `/proc/mounts` + `statvfs` |

---

## 🎮 Controls & Customization

- **Interactive Desktop Controls:**
  - **Drag `OVERDRIVE // VISUAL RAGE` slider** (bottom of `SYS.TELEMETRY` panel) — visually ramps telemetry load, shatters the eye's pupil with glowing cracks, triggers nervous eyelid spasms, churns the background vortex, and shakes the viewport.
  - **Double-Click anywhere** — toggles **Zen / Focus Mode** (smoothly hides/restores side panels).
  - **Move cursor** — 3D spherical eye gaze tracking, 4-plane depth parallax, dynamic cast-shadow shift, and micro-constellation web.
- **Identity Overrides (`project.json` / Wallpaper Engine UI):**
  - `Host`, `OS`, and `Arch` default to **`AUTO`** (filled automatically from your system). Type any custom text if you want a custom nickname!
  - `Point-Cloud Title` & `Contact` are also fully customizable right inside Wallpaper Engine settings.

### Bridge CLI Options (Advanced)
```bash
python3 bridge/telemetry_bridge.py --once                         # Single sample + print detected hardware JSON
python3 bridge/telemetry_bridge.py --interval 1.0                 # Custom poll interval (0.4s - 5.0s)
python3 bridge/telemetry_bridge.py --out /custom/wallpaper/dir    # Target a custom wallpaper folder
```

---

## 🔒 Privacy & Security

- **100% open-source, pure local Python 3 stdlib** — inspect every line in [`bridge/telemetry_bridge.py`](bridge/telemetry_bridge.py).
- **Zero network requests**, zero telemetry uploads, zero admin/root privileges required.
- Only reads local OS performance counters and atomically updates `telemetry_live.js` inside your local wallpaper directory.

---

## 📁 Repository Structure

```text
x3lyze-pointcloud-wallpaper/
├── wallpaper/                    # Ready-to-use Wallpaper Engine web wallpaper
│   ├── index.html                # 4K Point-Cloud / Stipple / ASCII engine
│   ├── project.json              # Wallpaper Engine properties & presets
│   └── preview.jpg               # Workshop thumbnail
├── bridge/                       # Universal Windows & Linux telemetry bridge
│   ├── telemetry_bridge.py       # Zero-dependency Python 3 telemetry daemon
│   ├── install_windows.bat       # 1-click Windows installer (+ Startup option)
│   ├── Start_Live_Telemetry.vbs  # Silent zero-window Windows launcher
│   └── install_linux.sh          # 1-click Linux installer (+ systemd user service)
├── LICENSE                       # MIT License
└── README.md                     # Documentation (RU + EN)
```

---
