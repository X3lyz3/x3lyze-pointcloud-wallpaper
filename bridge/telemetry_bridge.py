#!/usr/bin/env python3
"""
X3LYZE Point-Cloud Console — Universal Cross-Platform Hardware Telemetry Bridge
Supports Windows 10/11 & Linux (Arch, Ubuntu, Debian, Fedora, SteamOS, etc.)
Zero external pip dependencies! Uses native OS APIs:
  - Windows: Win32 ctypes (CPU/RAM/Net/Drives/OS) + NVML (NVIDIA) + PDH/Registry (AMD/Intel/Any GPU)
  - Linux:   /proc & /sysfs (CPU/RAM/Net/Drives/OS) + libnvidia-ml (NVIDIA) + DRM/hwmon (AMD/Intel)

Writes telemetry_live.js atomically once per second for Wallpaper Engine.
"""

import argparse
import ctypes
import glob
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
WORKSHOP_ID = "3851158880"
PROJECT_FOLDER_NAME = "x3lyze_crimson_ascii"


# =============================================================================
# 1. OUTPUT PATH DISCOVERY (Works in myprojects, Steam Workshop, or custom path)
# =============================================================================
def _steam_vdf_libraries(steam_root):
    """Parse Steam's libraryfolders.vdf to discover custom Steam library folders on any drive/mount."""
    libs = [steam_root]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        if vdf.is_file():
            txt = vdf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                raw = m.group(1).replace("\\\\", "\\")
                p = Path(raw)
                try:
                    if p.is_dir():
                        libs.append(p)
                except OSError:
                    continue
    except OSError:
        pass
    return libs


def find_wallpaper_dirs(explicit_out=None):
    """Return list of target directories where telemetry_live.js should be written."""
    if explicit_out:
        p = Path(explicit_out).expanduser().resolve()
        return [p.parent if p.suffix == ".js" else p]

    here = Path(__file__).resolve().parent
    # If placed directly inside the wallpaper folder (next to index.html)
    if (here / "index.html").is_file():
        return [here]
    candidates = []

    if IS_WINDOWS:
        # Scan all drive letters + Steam's libraryfolders.vdf for Wallpaper Engine folders
        drives = []
        try:
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            for i in range(26):
                if bitmask & (1 << i):
                    root = f"{chr(65 + i)}:\\"
                    if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:
                        drives.append(Path(root))
        except Exception:
            drives = [Path("C:\\"), Path("D:\\")]

        steam_roots = []
        for d in drives:
            for rel in (
                "Program Files (x86)\\Steam",
                "Program Files\\Steam",
                "Steam",
                "SteamLibrary",
                "Games\\SteamLibrary",
            ):
                sp = d / rel
                try:
                    if sp.is_dir():
                        steam_roots.extend(_steam_vdf_libraries(sp))
                except OSError:
                    continue

        for sr in steam_roots:
            for sub in (
                sr / "steamapps" / "common" / "wallpaper_engine" / "projects" / "myprojects" / PROJECT_FOLDER_NAME,
                sr / "steamapps" / "workshop" / "content" / "431960" / WORKSHOP_ID,
            ):
                try:
                    if (sub / "index.html").is_file():
                        candidates.append(sub)
                except OSError:
                    continue
    elif IS_LINUX:
        home = Path.home()
        steam_roots = []
        for sr in (
            home / ".local/share/Steam",
            home / ".steam/steam",
            home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        ):
            try:
                if sr.is_dir():
                    steam_roots.extend(_steam_vdf_libraries(sr))
            except OSError:
                continue

        search_dirs = [home / ".local/share/wallpapers" / PROJECT_FOLDER_NAME]
        for sr in steam_roots:
            search_dirs.append(sr / "steamapps/workshop/content/431960" / WORKSHOP_ID)
            search_dirs.append(sr / "steamapps/common/wallpaper_engine/projects/myprojects" / PROJECT_FOLDER_NAME)

        for sub in search_dirs:
            try:
                if (sub / "index.html").is_file():
                    candidates.append(sub)
            except OSError:
                continue

    # Deduplicate while preserving order
    unique = []
    seen = set()
    for c in candidates:
        rc = str(c.resolve())
        if rc not in seen:
            seen.add(rc)
            unique.append(c)

    if unique:
        return unique
    if (here.parent / "wallpaper" / "index.html").is_file():
        return [here.parent / "wallpaper"]
    return [here]


# =============================================================================
# 2. SINGLE-INSTANCE LOCK
# =============================================================================
_lock_handle = None


def acquire_single_instance_lock():
    global _lock_handle
    if IS_WINDOWS:
        _lock_handle = ctypes.windll.kernel32.CreateMutexW(
            None, False, "Global\\X3LYZE_PointCloud_Telemetry_Mutex_v2"
        )
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        return True
    elif IS_LINUX:
        import fcntl
        lock_path = Path("/tmp/x3lyze_pointcloud_telemetry.lock")
        try:
            f = open(lock_path, "w")
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            f.write(str(os.getpid()))
            f.flush()
            _lock_handle = f
            return True
        except OSError:
            return False
    return True


# =============================================================================
# 3. SHARED NVML WRAPPER (Works on BOTH Windows nvml.dll & Linux libnvidia-ml.so.1)
# =============================================================================
class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvmlMemory(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class NvmlBackend:
    def __init__(self):
        self.lib = None
        self.dev = ctypes.c_void_p()
        self.name = None
        self.active = False

        lib_paths = []
        if IS_WINDOWS:
            pf = os.environ.get("ProgramFiles", r"C:\Program Files")
            sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
            lib_paths = [
                "nvml.dll",
                os.path.join(sys32, "nvml.dll"),
                os.path.join(pf, "NVIDIA Corporation", "NVSMI", "nvml.dll"),
            ]
        elif IS_LINUX:
            lib_paths = [
                "libnvidia-ml.so.1",
                "libnvidia-ml.so",
                "/usr/lib/libnvidia-ml.so.1",
                "/usr/lib/x86_64-linux-gnu/libnvidia-ml.so.1",
                "/usr/lib64/libnvidia-ml.so.1",
            ]

        for p in lib_paths:
            try:
                lib = ctypes.WinDLL(p) if IS_WINDOWS else ctypes.CDLL(p)
                if lib.nvmlInit_v2() == 0:
                    if lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.dev)) == 0:
                        nbuf = ctypes.create_string_buffer(96)
                        if lib.nvmlDeviceGetName(self.dev, nbuf, 96) == 0:
                            self.name = nbuf.value.decode("utf-8", errors="replace").strip()
                        self.lib = lib
                        self.active = True
                        break
            except Exception:
                continue

    def read(self):
        if not self.active:
            return None
        core, temp, fan, pwr, clk, v_used, v_tot = 0.0, -1, -1, -1.0, -1, 0.0, 0.0
        u = _NvmlUtilization()
        if self.lib.nvmlDeviceGetUtilizationRates(self.dev, ctypes.byref(u)) == 0:
            core = float(u.gpu)
        tp = ctypes.c_uint()
        if self.lib.nvmlDeviceGetTemperature(self.dev, 0, ctypes.byref(tp)) == 0:
            temp = int(tp.value)
        fn = ctypes.c_uint()
        if self.lib.nvmlDeviceGetFanSpeed(self.dev, ctypes.byref(fn)) == 0:
            fan = int(fn.value)
        pw = ctypes.c_uint()
        if self.lib.nvmlDeviceGetPowerUsage(self.dev, ctypes.byref(pw)) == 0:
            pwr = round(pw.value / 1000.0, 1)
        ck = ctypes.c_uint()
        if self.lib.nvmlDeviceGetClockInfo(self.dev, 0, ctypes.byref(ck)) == 0:
            clk = int(ck.value)
        mm = _NvmlMemory()
        if self.lib.nvmlDeviceGetMemoryInfo(self.dev, ctypes.byref(mm)) == 0 and mm.total > 0:
            v_used = round(mm.used / 1073741824.0, 2)
            v_tot = round(mm.total / 1073741824.0, 2)
        return {
            "name": self.name or "NVIDIA GPU",
            "core": round(core, 1),
            "temp": temp,
            "fan": fan,
            "pwr": pwr,
            "clk": clk,
            "vramUsed": v_used,
            "vramTotal": v_tot,
        }


# =============================================================================
# 4. WINDOWS BACKEND (Win32 ctypes + NVML + PDH for AMD/Intel/Any GPU)
# =============================================================================
if IS_WINDOWS:
    import winreg
    from ctypes import wintypes

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    class _MIB_IFROW(ctypes.Structure):
        _fields_ = [
            ("wszName", wintypes.WCHAR * 256), ("dwIndex", wintypes.DWORD),
            ("dwType", wintypes.DWORD), ("dwMtu", wintypes.DWORD),
            ("dwSpeed", wintypes.DWORD), ("dwPhysAddrLen", wintypes.DWORD),
            ("bPhysAddr", ctypes.c_ubyte * 8), ("dwAdminStatus", wintypes.DWORD),
            ("dwOperStatus", wintypes.DWORD), ("dwLastChange", wintypes.DWORD),
            ("dwInOctets", wintypes.DWORD), ("dwInUcastPkts", wintypes.DWORD),
            ("dwInNUcastPkts", wintypes.DWORD), ("dwInDiscards", wintypes.DWORD),
            ("dwInErrors", wintypes.DWORD), ("dwInUnknownProtos", wintypes.DWORD),
            ("dwOutOctets", wintypes.DWORD), ("dwOutUcastPkts", wintypes.DWORD),
            ("dwOutNUcastPkts", wintypes.DWORD), ("dwOutDiscards", wintypes.DWORD),
            ("dwOutErrors", wintypes.DWORD), ("dwOutQLen", wintypes.DWORD),
            ("dwDescrLen", wintypes.DWORD), ("bDescr", ctypes.c_ubyte * 256),
        ]

    class _PDH_FMT_COUNTERVALUE(ctypes.Structure):
        class _VAL(ctypes.Union):
            _fields_ = [("longValue", ctypes.c_long), ("doubleValue", ctypes.c_double), ("largeValue", ctypes.c_longlong)]
        _fields_ = [("CStatus", wintypes.DWORD), ("val", _VAL)]

    class _PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
        _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _PDH_FMT_COUNTERVALUE)]

    class WinPdhGpuBackend:
        """Universal Windows 10/11 GPU telemetry via Registry + native PDH (AMD, Intel, NVIDIA)."""

        def __init__(self):
            self.name, self.vram_tot = self._detect_gpu_from_registry()
            self.pdh = None
            self.query = ctypes.c_void_p()
            self.c_util = ctypes.c_void_p()
            self.c_vram = ctypes.c_void_p()
            self.active = False

            try:
                self.pdh = ctypes.WinDLL("pdh.dll")
                self.pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
                self.pdh.PdhOpenQueryW.restype = ctypes.c_ulong
                self.pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
                self.pdh.PdhAddEnglishCounterW.restype = ctypes.c_ulong
                self.pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
                self.pdh.PdhCollectQueryData.restype = ctypes.c_ulong
                self.pdh.PdhGetFormattedCounterArrayW.argtypes = [
                    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p
                ]
                self.pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_ulong
                if self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.query)) == 0:
                    ok1 = self.pdh.PdhAddEnglishCounterW(
                        self.query, r"\GPU Engine(*engtype_3D)\Utilization Percentage", None, ctypes.byref(self.c_util)
                    ) == 0
                    ok2 = self.pdh.PdhAddEnglishCounterW(
                        self.query, r"\GPU Adapter Memory(*)\Dedicated Usage", None, ctypes.byref(self.c_vram)
                    ) == 0
                    if ok1 or ok2:
                        self.pdh.PdhCollectQueryData(self.query)
                        self.active = True
            except Exception:
                self.active = False

        @staticmethod
        def _detect_gpu_from_registry():
            best_name = "System Display Adapter"
            best_vram = 0.0
            base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            for idx in range(10):
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{base}\\{idx:04d}") as k:
                        desc = str(winreg.QueryValueEx(k, "DriverDesc")[0]).strip()
                        if not desc or "Microsoft Basic" in desc or "Virtual" in desc:
                            continue
                        vram_b = 0
                        for val_name in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                v = winreg.QueryValueEx(k, val_name)[0]
                                if isinstance(v, bytes):
                                    v = int.from_bytes(v, "little")
                                vram_b = max(vram_b, int(v))
                            except Exception:
                                pass
                        vram_gb = round(vram_b / 1073741824.0, 2) if vram_b > 0 else 0.0
                        # Prefer discrete GPU (highest VRAM or NVIDIA/AMD over integrated)
                        score = vram_gb + (2.0 if ("NVIDIA" in desc.upper() or "RADEON" in desc.upper() or "ARC" in desc.upper()) else 0.0)
                        best_score = best_vram + (2.0 if ("NVIDIA" in best_name.upper() or "RADEON" in best_name.upper() or "ARC" in best_name.upper()) else 0.0)
                        if best_name == "System Display Adapter" or score > best_score:
                            best_name = desc
                            best_vram = vram_gb
                except OSError:
                    continue
            return best_name, best_vram

        def _sum_counter_array(self, counter_handle, fmt_flag):
            if not counter_handle:
                return 0.0
            buf_sz = wintypes.DWORD(0)
            count = wintypes.DWORD(0)
            self.pdh.PdhGetFormattedCounterArrayW(counter_handle, fmt_flag, ctypes.byref(buf_sz), ctypes.byref(count), None)
            if buf_sz.value == 0 or count.value == 0:
                return 0.0
            buf = ctypes.create_string_buffer(buf_sz.value)
            if self.pdh.PdhGetFormattedCounterArrayW(counter_handle, fmt_flag, ctypes.byref(buf_sz), ctypes.byref(count), buf) != 0:
                return 0.0
            items = ctypes.cast(buf, ctypes.POINTER(_PDH_FMT_COUNTERVALUE_ITEM_W * count.value)).contents
            total = 0.0
            for it in items:
                if it.FmtValue.CStatus == 0:
                    total += it.FmtValue.val.doubleValue if fmt_flag == 0x00000200 else float(it.FmtValue.val.largeValue)
            return total

        def read(self):
            core = 0.0
            vram_used = 0.0
            if self.active and self.pdh.PdhCollectQueryData(self.query) == 0:
                core = min(100.0, max(0.0, self._sum_counter_array(self.c_util, 0x00000200)))
                vram_bytes = self._sum_counter_array(self.c_vram, 0x00000400)
                if vram_bytes > 0:
                    vram_used = round(vram_bytes / 1073741824.0, 2)
            vram_tot = max(self.vram_tot, vram_used, 1.0)
            return {
                "name": self.name,
                "core": round(core, 1),
                "temp": -1,
                "fan": -1,
                "pwr": -1.0,
                "clk": -1,
                "vramUsed": vram_used,
                "vramTotal": round(vram_tot, 2),
            }

    class WindowsCollector:
        def __init__(self):
            self.cpu_name = self._detect_cpu_name()
            self.threads = os.cpu_count() or 4
            self.cores = self._detect_physical_cores()
            self.sys_info = self._detect_sys_info()

            self.nvml = NvmlBackend()
            self.pdh_gpu = None if self.nvml.active else WinPdhGpuBackend()

            if self.nvml.active:
                self.bus = "PCIe // WIN32+NVML"
            else:
                gname = (self.pdh_gpu.name if self.pdh_gpu else "").upper()
                if "AMD" in gname or "RADEON" in gname:
                    self.bus = "PCIe // WIN32+AMD/PDH"
                elif "INTEL" in gname:
                    self.bus = "PCIe // WIN32+INTEL/PDH"
                else:
                    self.bus = "PCIe // WIN32+PDH"

            self.prev_cpu = self._get_cpu_times()
            self.prev_net = self._get_net_octets()

        @staticmethod
        def _detect_cpu_name():
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                    raw = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
                    return re.sub(r"\s+", " ", raw)
            except Exception:
                return platform.processor() or "Unknown CPU"

        def _detect_physical_cores(self):
            try:
                # Query native Win32 GetLogicalProcessorInformation for exact core count
                ret_len = wintypes.DWORD(0)
                ctypes.windll.kernel32.GetLogicalProcessorInformation(None, ctypes.byref(ret_len))
                if ret_len.value > 0:
                    buf = ctypes.create_string_buffer(ret_len.value)
                    if ctypes.windll.kernel32.GetLogicalProcessorInformation(buf, ctypes.byref(ret_len)):
                        # SYSTEM_LOGICAL_PROCESSOR_INFORMATION size: 32 bytes on 64-bit, 24 on 32-bit
                        step = 32 if ctypes.sizeof(ctypes.c_void_p) == 8 else 24
                        rel_off = 8 if step == 32 else 4
                        cores = 0
                        for off in range(0, ret_len.value, step):
                            rel = ctypes.c_uint.from_buffer(buf, off + rel_off).value
                            if rel == 0:  # RelationProcessorCore
                                cores += 1
                        if 1 <= cores <= self.threads:
                            return cores
            except Exception:
                pass
            return max(1, self.threads // 2)

        @staticmethod
        def _detect_sys_info():
            host = socket.gethostname() or "WORKSTATION"
            os_name = f"Windows {platform.release()}"
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
                    prod = str(winreg.QueryValueEx(k, "ProductName")[0]).strip()
                    build = int(str(winreg.QueryValueEx(k, "CurrentBuildNumber")[0]).strip() or "0")
                    if build >= 22000 and "Windows 10" in prod:
                        prod = prod.replace("Windows 10", "Windows 11")
                    os_name = prod
            except Exception:
                pass
            mach = platform.machine().upper()
            arch = "x64" if mach in ("AMD64", "X86_64") else ("ARM64" if "ARM" in mach else mach or "x64")
            return {"host": host, "os": os_name, "arch": arch}

        @staticmethod
        def _get_cpu_times():
            idle, kern, usr = _FILETIME(), _FILETIME(), _FILETIME()
            ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(usr))
            return (
                (idle.dwHighDateTime << 32) | idle.dwLowDateTime,
                (kern.dwHighDateTime << 32) | kern.dwLowDateTime,
                (usr.dwHighDateTime << 32) | usr.dwLowDateTime,
            )

        @staticmethod
        def _get_net_octets():
            sz = wintypes.ULONG(0)
            ctypes.windll.iphlpapi.GetIfTable(None, ctypes.byref(sz), False)
            if sz.value == 0:
                return 0, 0
            buf = ctypes.create_string_buffer(sz.value)
            if ctypes.windll.iphlpapi.GetIfTable(buf, ctypes.byref(sz), False) != 0:
                return 0, 0
            num = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD)).contents.value
            rows = ctypes.cast(ctypes.addressof(buf) + 4, ctypes.POINTER(_MIB_IFROW * num)).contents
            rx, tx = 0, 0
            for r in rows:
                if r.dwType != 24 and r.dwInOctets > 0:
                    rx += r.dwInOctets
                    tx += r.dwOutOctets
            return rx, tx

        def read_cpu_load(self):
            cur = self._get_cpu_times()
            d_idle = cur[0] - self.prev_cpu[0]
            d_tot = (cur[1] - self.prev_cpu[1]) + (cur[2] - self.prev_cpu[2])
            self.prev_cpu = cur
            return max(0.0, min(100.0, (1.0 - d_idle / max(1, d_tot)) * 100.0))

        def read_gpu(self):
            if self.nvml.active:
                return self.nvml.read()
            return self.pdh_gpu.read()

        def read_ram(self):
            ms = _MEMORYSTATUSEX(dwLength=ctypes.sizeof(_MEMORYSTATUSEX))
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            tot = max(0.1, ms.ullTotalPhys / 1073741824.0)
            used = max(0.0, (ms.ullTotalPhys - ms.ullAvailPhys) / 1073741824.0)
            return {"pct": round((used / tot) * 100.0, 1), "used": round(used, 2), "total": round(tot, 2)}

        def read_net(self, dt):
            cur = self._get_net_octets()
            d_rx = (cur[0] - self.prev_net[0]) & 0xFFFFFFFF
            d_tx = (cur[1] - self.prev_net[1]) & 0xFFFFFFFF
            self.prev_net = cur
            return {"downKBs": round(max(0.0, d_rx / dt / 1024.0), 1), "upKBs": round(max(0.0, d_tx / dt / 1024.0), 1)}

        def read_drives(self):
            out = []
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            for i in range(26):
                if bitmask & (1 << i):
                    letter = chr(65 + i)
                    root = f"{letter}:\\"
                    dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
                    if dtype in (2, 3, 6):  # Removable, Fixed, RAMDisk
                        free_b = ctypes.c_ulonglong()
                        tot_b = ctypes.c_ulonglong()
                        if ctypes.windll.kernel32.GetDiskFreeSpaceExW(root, None, ctypes.byref(tot_b), ctypes.byref(free_b)):
                            tot_gb = tot_b.value / 1073741824.0
                            free_gb = free_b.value / 1073741824.0
                            if tot_gb > 0.05:
                                pct = max(0.0, min(100.0, (1.0 - free_gb / tot_gb) * 100.0))
                                out.append({"mount": f"{letter}:", "pct": round(pct, 1), "free": round(free_gb, 1), "total": round(tot_gb, 1)})
            return out[:5]


# =============================================================================
# 5. LINUX BACKEND (Pure /proc + /sys + NVML / AMDGPU / Intel DRM — zero pip deps!)
# =============================================================================
class LinuxDrmGpuBackend:
    """Native Linux sysfs GPU reader for AMD (amdgpu) & Intel (i915/xe) GPUs."""

    def __init__(self):
        self.vendor = "GENERIC"
        self.card_dir = None
        self.dev_dir = None
        self.hwmon_dir = None
        self.name = "Linux Display GPU"
        self._detect()

    @staticmethod
    def _read_text(path):
        try:
            return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
        except Exception:
            return ""

    @staticmethod
    def _lspci_name(pci_slot):
        try:
            res = subprocess.run(
                ["lspci", "-s", pci_slot],
                capture_output=True, text=True, timeout=1.5
            )
            line = res.stdout.strip()
            if ":" in line:
                # Strip slot & class prefix: "03:00.0 VGA compatible controller: AMD ... [Radeon RX 6700 XT] (rev c1)"
                desc = line.split(":", 2)[-1].strip()
                desc = re.sub(r"\s*\(rev [^)]+\)\s*$", "", desc)
                # Prefer clean marketing bracket name if long
                br = re.findall(r"\[([^\]]+)\]", desc)
                if br and len(desc) > 42:
                    prefix = "AMD " if "AMD" in desc.upper() else ("Intel " if "INTEL" in desc.upper() else "")
                    return f"{prefix}{br[-1]}".strip()
                return desc
        except Exception:
            pass
        return None

    def _detect(self):
        cards = sorted(glob.glob("/sys/class/drm/card[0-9]"))
        best = None
        for c in cards:
            dev = Path(c) / "device"
            vendor = self._read_text(dev / "vendor").lower()
            if vendor not in ("0x1002", "0x8086", "0x10de"):
                continue
            has_vram = (dev / "mem_info_vram_total").is_file()
            score = (3 if vendor == "0x1002" else (2 if vendor == "0x10de" else 1)) + (2 if has_vram else 0)
            if best is None or score > best[0]:
                best = (score, Path(c), dev, vendor)

        if not best:
            return
        _, self.card_dir, self.dev_dir, vendor = best
        self.vendor = "AMDGPU" if vendor == "0x1002" else ("INTEL" if vendor == "0x8086" else "DRM")

        hwmons = sorted(glob.glob(str(self.dev_dir / "hwmon" / "hwmon*")))
        if hwmons:
            self.hwmon_dir = Path(hwmons[0])

        # Resolve PCI slot -> friendly name via lspci once at startup
        uevent = self._read_text(self.dev_dir / "uevent")
        m = re.search(r"PCI_SLOT_NAME=([^\s]+)", uevent)
        if m:
            friendly = self._lspci_name(m.group(1))
            if friendly:
                self.name = friendly
        if self.name == "Linux Display GPU":
            self.name = "AMD Radeon GPU" if self.vendor == "AMDGPU" else ("Intel Graphics" if self.vendor == "INTEL" else "Linux GPU")

    def read(self):
        core, temp, fan, pwr, clk, v_used, v_tot = 0.0, -1, -1, -1.0, -1, 0.0, 0.0
        if not self.dev_dir:
            return {"name": self.name, "core": 0.0, "temp": -1, "fan": -1, "pwr": -1.0, "clk": -1, "vramUsed": 0.0, "vramTotal": 0.0}

        # AMD gpu_busy_percent & VRAM
        busy = self._read_text(self.dev_dir / "gpu_busy_percent")
        if busy.isdigit():
            core = float(busy)
        vu = self._read_text(self.dev_dir / "mem_info_vram_used")
        vt = self._read_text(self.dev_dir / "mem_info_vram_total")
        if vu.isdigit() and vt.isdigit() and int(vt) > 0:
            v_used = round(int(vu) / 1073741824.0, 2)
            v_tot = round(int(vt) / 1073741824.0, 2)

        # AMD active shader clock from pp_dpm_sclk (line marked with *)
        sclk = self._read_text(self.dev_dir / "pp_dpm_sclk")
        if sclk:
            m = re.search(r"(\d+)\s*Mhz\s*\*", sclk, re.IGNORECASE)
            if m:
                clk = int(m.group(1))

        # Intel frequency fallback (gt_act_freq_mhz / gt_max_freq_mhz)
        if self.vendor == "INTEL" and self.card_dir:
            cur_f = self._read_text(self.card_dir / "gt_act_freq_mhz") or self._read_text(self.card_dir / "gt_cur_freq_mhz")
            max_f = self._read_text(self.card_dir / "gt_max_freq_mhz") or self._read_text(self.card_dir / "gt_RP0_freq_mhz")
            if cur_f.isdigit():
                clk = int(cur_f)
                if max_f.isdigit() and int(max_f) > 0 and core == 0.0:
                    core = round(min(100.0, (clk / float(max_f)) * 100.0), 1)

        # hwmon: temp, fan %, power W
        if self.hwmon_dir:
            t_raw = self._read_text(self.hwmon_dir / "temp1_input")
            if t_raw.lstrip("-").isdigit():
                temp = int(round(int(t_raw) / 1000.0))
            pwm = self._read_text(self.hwmon_dir / "pwm1")
            pwm_max = self._read_text(self.hwmon_dir / "pwm1_max") or "255"
            if pwm.isdigit() and pwm_max.isdigit() and int(pwm_max) > 0:
                fan = int(round((int(pwm) / float(pwm_max)) * 100.0))
            p_raw = self._read_text(self.hwmon_dir / "power1_average") or self._read_text(self.hwmon_dir / "power1_input")
            if p_raw.isdigit():
                pwr = round(int(p_raw) / 1000000.0, 1)

        return {
            "name": self.name,
            "core": round(core, 1),
            "temp": temp,
            "fan": fan,
            "pwr": pwr,
            "clk": clk,
            "vramUsed": v_used,
            "vramTotal": v_tot,
        }


class LinuxCollector:
    def __init__(self):
        self.cpu_name, self.cores, self.threads = self._detect_cpu_info()
        self.sys_info = self._detect_sys_info()

        self.nvml = NvmlBackend()
        self.drm_gpu = None if self.nvml.active else LinuxDrmGpuBackend()
        self.bus = "PCIe // LINUX+NVML" if self.nvml.active else f"PCIe // LINUX+{self.drm_gpu.vendor}"

        self.prev_cpu = self._read_proc_stat()
        self.prev_net = self._read_proc_net()

    @staticmethod
    def _detect_cpu_info():
        name = platform.processor() or "Linux CPU"
        threads = os.cpu_count() or 4
        core_pairs = set()
        phys_id = None
        try:
            txt = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore")
            for line in txt.splitlines():
                if ":" not in line:
                    continue
                k, v = [p.strip() for p in line.split(":", 1)]
                if k in ("model name", "Hardware") and name in ("", "Linux CPU", platform.processor()):
                    name = re.sub(r"\s+", " ", v)
                elif k == "physical id":
                    phys_id = v
                elif k == "core id":
                    core_pairs.add((phys_id or "0", v))
        except Exception:
            pass
        cores = len(core_pairs) if core_pairs else max(1, threads // 2)
        return name, cores, threads

    @staticmethod
    def _detect_sys_info():
        host = socket.gethostname() or "linux-node"
        os_name = f"Linux {platform.release()}"
        try:
            for line in Path("/etc/os-release").read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("PRETTY_NAME="):
                    os_name = line.split("=", 1)[1].strip().strip('"')
                    break
        except Exception:
            pass
        mach = platform.machine().lower()
        arch = "x64" if mach in ("x86_64", "amd64") else ("ARM64" if mach in ("aarch64", "arm64") else mach)
        return {"host": host, "os": os_name, "arch": arch}

    @staticmethod
    def _read_proc_stat():
        try:
            first = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0]
            nums = [int(x) for x in first.split()[1:]]
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            total = sum(nums)
            return idle, total
        except Exception:
            return 0, 1

    @staticmethod
    def _read_proc_net():
        rx, tx = 0, 0
        try:
            lines = Path("/proc/net/dev").read_text(encoding="utf-8").splitlines()[2:]
            for line in lines:
                if ":" not in line:
                    continue
                iface, rest = line.split(":", 1)
                iface = iface.strip()
                if iface == "lo" or iface.startswith(("docker", "br-", "veth")):
                    continue
                cols = rest.split()
                if len(cols) >= 9:
                    rx += int(cols[0])
                    tx += int(cols[8])
        except Exception:
            pass
        return rx, tx

    def read_cpu_load(self):
        cur = self._read_proc_stat()
        d_idle = cur[0] - self.prev_cpu[0]
        d_tot = cur[1] - self.prev_cpu[1]
        self.prev_cpu = cur
        return max(0.0, min(100.0, (1.0 - d_idle / max(1, d_tot)) * 100.0))

    def read_gpu(self):
        if self.nvml.active:
            return self.nvml.read()
        return self.drm_gpu.read()

    def read_ram(self):
        info = {}
        try:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    parts = v.strip().split()
                    if parts and parts[0].isdigit():
                        info[k] = int(parts[0])  # KiB
        except Exception:
            pass
        tot_gb = max(0.1, info.get("MemTotal", 1048576) / 1048576.0)
        avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
        used_gb = max(0.0, (info.get("MemTotal", 0) - avail_kb) / 1048576.0)
        return {"pct": round((used_gb / tot_gb) * 100.0, 1), "used": round(used_gb, 2), "total": round(tot_gb, 2)}

    def read_net(self, dt):
        cur = self._read_proc_net()
        d_rx = max(0, cur[0] - self.prev_net[0])
        d_tx = max(0, cur[1] - self.prev_net[1])
        self.prev_net = cur
        return {"downKBs": round(d_rx / dt / 1024.0, 1), "upKBs": round(d_tx / dt / 1024.0, 1)}

    def read_drives(self):
        real_fs = {"ext4", "ext3", "btrfs", "xfs", "f2fs", "zfs", "ntfs", "ntfs3", "fuseblk", "vfat", "exfat"}
        out = []
        seen_devs = set()
        try:
            for line in Path("/proc/mounts").read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = line.split()
                if len(parts) < 3:
                    continue
                dev, mnt, fstype = parts[0], parts[1].replace("\\040", " "), parts[2]
                if fstype not in real_fs:
                    continue
                if mnt.startswith(("/boot", "/snap", "/var/snap", "/run/")):
                    continue
                try:
                    st = os.stat(mnt)
                    if st.st_dev in seen_devs:
                        continue
                    seen_devs.add(st.st_dev)
                    vfs = os.statvfs(mnt)
                    tot_gb = (vfs.f_blocks * vfs.f_frsize) / 1073741824.0
                    free_gb = (vfs.f_bavail * vfs.f_frsize) / 1073741824.0
                    if tot_gb < 1.0:
                        continue
                    pct = max(0.0, min(100.0, (1.0 - free_gb / tot_gb) * 100.0))
                    label = mnt if len(mnt) <= 5 else ("/" + Path(mnt).name)[:5]
                    out.append({"mount": label, "pct": round(pct, 1), "free": round(free_gb, 1), "total": round(tot_gb, 1)})
                except OSError:
                    continue
        except Exception:
            pass
        out.sort(key=lambda d: (0 if d["mount"] == "/" else (1 if d["mount"] == "/home" else 2), d["mount"]))
        return out[:5]


# =============================================================================
# 6. MAIN TELEMETRY LOOP
# =============================================================================
def write_payload_atomic(target_dirs, payload):
    js_text = f"if(window.__onX3Telemetry)window.__onX3Telemetry({json.dumps(payload, ensure_ascii=False)});\n"
    for d in target_dirs:
        try:
            d.mkdir(parents=True, exist_ok=True)
            out_js = d / "telemetry_live.js"
            tmp_js = d / "telemetry_live.js.tmp"
            tmp_js.write_text(js_text, encoding="utf-8")
            os.replace(tmp_js, out_js)
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="X3LYZE Universal Hardware Telemetry Bridge (Windows & Linux)")
    parser.add_argument("--out", help="Explicit wallpaper directory or telemetry_live.js path", default=None)
    parser.add_argument("--interval", type=float, default=1.0, help="Polling interval in seconds (default: 1.0)")
    parser.add_argument("--once", action="store_true", help="Sample once, write telemetry_live.js, print JSON, and exit")
    args = parser.parse_args()

    if not args.once and not acquire_single_instance_lock():
        sys.exit(0)

    target_dirs = find_wallpaper_dirs(args.out)
    collector = WindowsCollector() if IS_WINDOWS else LinuxCollector()

    cpu_hist = deque([0.0] * 22, maxlen=22)
    gpu_hist = deque([0.0] * 22, maxlen=22)
    cpu_samples = deque(maxlen=60)

    prev_t = time.perf_counter()
    cached_drives = collector.read_drives()
    drive_tick = 0
    interval = max(0.4, min(5.0, args.interval))

    while True:
        time.sleep(0.35 if args.once else interval)
        now_t = time.perf_counter()
        dt = max(0.2, now_t - prev_t)
        prev_t = now_t

        cpu_load = collector.read_cpu_load()
        cpu_hist.append(round(cpu_load, 1))
        cpu_samples.append(cpu_load)
        cpu_peak = int(round(max(cpu_samples)))
        cpu_avg = int(round(sum(cpu_samples) / len(cpu_samples)))

        gpu = collector.read_gpu()
        gpu_hist.append(round(gpu["core"], 1))
        vram_tot = max(0.0, float(gpu["vramTotal"]))
        vram_used = max(0.0, float(gpu["vramUsed"]))
        vram_pct = round((vram_used / vram_tot) * 100.0, 1) if vram_tot > 0.05 else 0.0

        ram = collector.read_ram()
        net = collector.read_net(dt)

        drive_tick += 1
        if drive_tick >= 10:
            drive_tick = 0
            cached_drives = collector.read_drives()

        payload = {
            "ts": int(time.time() * 1000),
            "sys": collector.sys_info,
            "bus": collector.bus,
            "cpu": {
                "name": collector.cpu_name,
                "load": round(cpu_load, 1),
                "peak": cpu_peak,
                "avg": cpu_avg,
                "cores": collector.cores,
                "threads": collector.threads,
                "wave": list(cpu_hist),
            },
            "gpu": {
                "name": gpu["name"],
                "core": round(gpu["core"], 1),
                "temp": gpu["temp"],
                "fan": gpu["fan"],
                "pwr": gpu["pwr"],
                "clk": gpu["clk"],
                "vramUsed": vram_used,
                "vramTotal": vram_tot,
                "vramPct": vram_pct,
                "wave": list(gpu_hist),
            },
            "ram": ram,
            "net": net,
            "drives": cached_drives,
        }

        write_payload_atomic(target_dirs, payload)

        if args.once:
            print(json.dumps({"targets": [str(d) for d in target_dirs], "payload": payload}, indent=2, ensure_ascii=False))
            break


if __name__ == "__main__":
    main()
