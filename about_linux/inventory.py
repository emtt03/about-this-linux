"""Linux hardware, system and session inventory. All readers are optional."""
from __future__ import annotations

import math
import os
import platform
import re
import shlex
import shutil
import socket
from dataclasses import dataclass
from pathlib import Path

from .common import devicetree, probe, read_bytes, read_text, run_cmd


def format_inches(value: float) -> str:
    text = f"{value:.1f}"
    return text[:-2] if text.endswith(".0") else text


def diagonal_inches(width_mm: float, height_mm: float) -> float | None:
    """Screen diagonal in inches, or None when the size is missing or absurd."""
    if width_mm <= 0 or height_mm <= 0:
        return None
    inches = math.hypot(width_mm, height_mm) / 25.4
    return inches if 5 <= inches <= 120 else None


def format_capacity(nbytes: float) -> str:
    """Disk size the way it is sold: decimal units, 512 GB, 1 TB, 1.5 TB."""
    gb = nbytes / 1e9
    if gb >= 995:
        text = f"{gb / 1000:.1f}"
        return f"{text[:-2] if text.endswith('.0') else text} TB"
    if gb < 1:
        return f"{round(nbytes / 1e6)} MB"
    return f"{round(gb)} GB"


# ==========================================================================
# System information (no GTK needed)
# ==========================================================================

DMI = Path("/sys/class/dmi/id")
DRM = Path("/sys/class/drm")
PCI_DEVICES = Path("/sys/bus/pci/devices")
POWER_SUPPLY = Path("/sys/class/power_supply")
CPU_DIR = Path("/sys/devices/system/cpu")
SYS_BLOCK = Path("/sys/class/block")
SYS_DEV_BLOCK = Path("/sys/dev/block")

# --------------------------------------------------------------------------
# DMI helpers
# --------------------------------------------------------------------------

_PLACEHOLDER_SUBSTRINGS = (
    "to be filled",
    "o.e.m",
    "default string",
    "system product name",
    "system version",
    "type1productconfigid",
    "not applicable",
    "not specified",
)
_PLACEHOLDER_EXACT = {"", "none", "n/a", "na", "unknown", "default", "123456789"}


def is_placeholder(value: str) -> bool:
    """True for the junk strings many firmwares put in DMI fields."""
    v = value.strip().lower()
    if v in _PLACEHOLDER_EXACT or re.fullmatch(r"[0\W_]+", v):
        return True
    return any(s in v for s in _PLACEHOLDER_SUBSTRINGS)


def _dmi(field: str) -> str:
    value = read_text(DMI / field)
    return "" if is_placeholder(value) else value


def get_model() -> str:
    vendor, name, version = _dmi("sys_vendor"), _dmi("product_name"), _dmi("product_version")
    # Lenovo stores the marketing name ("ThinkPad L14 Gen 2") in product_version.
    if "lenovo" in vendor.lower() and version:
        return version
    if name:
        return name
    board = _dmi("board_name")
    if board:
        return board
    board_model = devicetree("model")  # ARM boards have no DMI at all
    if board_model:
        return board_model
    return f"{vendor} PC" if vendor else "Linux PC"


_LAPTOP_CHASSIS = {8, 9, 10, 11, 14, 30, 31, 32}


_DESKTOP_CHASSIS = {3, 4, 5, 6, 7, 13, 15, 16, 17, 23, 24, 35, 36}
ACPI_LIDS = Path("/proc/acpi/button/lid")


def has_system_battery() -> bool:
    """Ignore UPS units, absent batteries and batteries in USB/Bluetooth devices."""
    for supply in POWER_SUPPLY.glob("*"):
        if read_text(supply / "type") != "Battery":
            continue
        if read_text(supply / "present") == "0":
            continue
        scope = read_text(supply / "scope")
        if scope == "System" or (not scope and supply.name.upper().startswith("BAT")):
            return True
    return False


def is_laptop(displays: tuple[Display, ...] = ()) -> bool:
    """Prefer portable chassis or a lid. Use panel evidence for ambiguous PCs."""
    raw = read_text(DMI / "chassis_type")
    chassis = int(raw) & 0x7F if raw.isdecimal() else None
    if chassis in _LAPTOP_CHASSIS or any(ACPI_LIDS.glob("*/state")):
        return True
    panel = any(d.connector.lower().startswith(("edp", "lvds")) for d in displays)
    battery = probe(has_system_battery, False)
    if chassis in _DESKTOP_CHASSIS:
        return battery and panel
    return battery or panel


# --------------------------------------------------------------------------
# CPU
# --------------------------------------------------------------------------

_CPU_NOISE = re.compile(
    r"\((?:R|TM)\)|\bCPU\b|\bProcessor\b|\bwith Radeon Graphics\b|\b\d+-Core\b", re.IGNORECASE
)


def clean_cpu_name(raw: str) -> str:
    name = _CPU_NOISE.sub("", raw.split("@")[0])
    return re.sub(r"\s+", " ", name).strip()


def _cpu_model_raw() -> str:
    fallback = ""
    for line in read_text("/proc/cpuinfo").splitlines():
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "model name" and value:
            return value
        if key in ("cpu", "processor", "uarch") and value and not value.isdecimal():
            fallback = fallback or value
    for line in run_cmd(["lscpu"]).splitlines():  # ARM and friends
        key, _, value = line.partition(":")
        if key.strip().lower() == "model name":
            return value.strip()
    return fallback or platform.processor()


def get_cpu(raw: str) -> str | None:
    return clean_cpu_name(raw) or None


def get_cpu_topology() -> tuple[int | None, int | None]:
    """(physical cores, hardware threads)."""
    threads = os.cpu_count()
    cores = set()
    active = 0
    for cpu in CPU_DIR.glob("cpu[0-9]*"):
        if read_text(cpu / "online") == "0":
            continue
        active += 1
        topology = cpu / "topology"
        # Sibling sets are unique even on multi-cluster ARM systems where
        # distinct clusters may reuse core IDs.
        siblings = read_text(topology / "thread_siblings_list")
        if not siblings:
            return None, threads
        cores.add(siblings)
    if cores and (threads is None or active == threads):
        return len(cores), threads
    return None, threads


def get_cpu_ghz(raw: str) -> float | None:
    khz = read_text(CPU_DIR / "cpu0" / "cpufreq" / "cpuinfo_max_freq")
    if khz.isdigit() and int(khz) > 0:
        return int(khz) / 1e6
    match = re.search(r"@\s*(\d+(?:\.\d+)?)\s*GHz", raw, re.IGNORECASE)
    return float(match.group(1)) if match else None


# --------------------------------------------------------------------------
# GPU
# --------------------------------------------------------------------------

_GPU_CLASS = re.compile(r"VGA|3D controller|Display controller", re.IGNORECASE)
_VENDORS = (
    (re.compile(r"nvidia", re.I), "NVIDIA"),
    (re.compile(r"advanced micro|\bamd\b|\bati\b", re.I), "AMD"),
    (re.compile(r"intel", re.I), "Intel"),
)
_PCI_VENDOR_IDS = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD", "0x1022": "AMD"}
_PCI_IDS_FILES = (
    "/usr/share/hwdata/pci.ids",
    "/usr/share/misc/pci.ids",
    "/usr/share/pci.ids",
    "/usr/local/share/hwdata/pci.ids",
    "/var/lib/pciutils/pci.ids",
)
# DRM driver -> GPU name, for SoCs that have no PCI bus (Raspberry Pi, Apple Silicon...)
_SOC_DRIVERS = {
    "vc4": "Broadcom VideoCore", "v3d": "Broadcom VideoCore", "panfrost": "ARM Mali",
    "panthor": "ARM Mali", "lima": "ARM Mali", "msm": "Qualcomm Adreno", "asahi": "Apple GPU",
    "etnaviv": "Vivante GPU", "tegra": "NVIDIA Tegra", "rockchip": "Rockchip Graphics",
}


def pretty_gpu_name(vendor: str, device: str) -> str:
    short = next((label for rx, label in _VENDORS if rx.search(vendor)), "")
    if not short:
        short = re.sub(r",?\s*(Inc\.?|Corporation|Corp\.?|Ltd\.?)$", "", vendor).strip()
    if not device.strip():
        return f"{short} Graphics".strip()
    brackets = re.findall(r"\[([^\]]+)\]", device)
    name = (brackets[-1] if brackets else device).strip()
    if name.lower().startswith(short.lower()):
        return name
    return f"{short} {name}".strip()


def parse_lspci_slots(text: str) -> dict[str, str]:
    """Parse the output of ``lspci -mm``: {slot: GPU name} for display devices."""
    gpus: dict[str, str] = {}
    for line in text.splitlines():
        try:
            parts = shlex.split(line)
        except ValueError:
            continue
        # slot, class, vendor, device, ...
        if len(parts) < 4 or not _GPU_CLASS.search(parts[1]):
            continue
        gpus[parts[0]] = pretty_gpu_name(parts[2], parts[3])
    return gpus


def parse_lspci(text: str) -> list[str]:
    return list(dict.fromkeys(parse_lspci_slots(text).values()))


def pci_ids_lookup(vendor_id: str, device_id: str) -> tuple[str, str]:
    """(vendor name, device name) from the system pci.ids; '' for what is unknown."""
    vendor_id, device_id = vendor_id.lower(), device_id.lower()
    if not vendor_id:
        return "", ""
    for path in _PCI_IDS_FILES:
        vendor = device = ""
        in_vendor = False
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if line.startswith("#") or not line.strip():
                        continue
                    if line[0] != "\t":
                        if in_vendor or line.startswith("C "):
                            break  # past our vendor's block
                        if line[:4].lower() == vendor_id:
                            vendor, in_vendor = line[4:].strip(), True
                    elif in_vendor and line[1] != "\t" and line[1:5].lower() == device_id:
                        device = line[5:].strip()
                        break
        except OSError:
            continue
        if vendor:
            return vendor, device
    return "", ""


def format_vram(nbytes: float) -> str:
    gib = nbytes / 2**30
    if gib < 0.95:
        return f"{round(nbytes / 2**20)}\u00a0MB"
    return f"{format_inches(round(gib * 2) / 2)}\u00a0GB"


def _nvidia_vram() -> dict[str, int]:
    """{'01:00.0': bytes} from nvidia-smi, if the proprietary driver is around."""
    out = run_cmd(
        ["nvidia-smi", "--query-gpu=pci.bus_id,memory.total", "--format=csv,noheader,nounits"],
        timeout=1.5,
    )
    result: dict[str, int] = {}
    for line in out.splitlines():
        bus, _, mib = line.partition(",")
        if mib.strip().isdigit():
            result[bus.strip().lower()[-7:]] = int(mib.strip()) * 2**20
    return result


def _pci_display_devices() -> list[dict]:
    devices = []
    for dev in sorted(PCI_DEVICES.glob("*")):
        if not read_text(dev / "class").startswith("0x03"):  # display controllers
            continue
        devices.append(
            {
                "addr": dev.name,
                "path": dev,
                "vendor": read_text(dev / "vendor")[2:].lower(),
                "device": read_text(dev / "device")[2:].lower(),
            }
        )
    return devices


def _gpus_from_drm() -> list[str]:
    """Last resort: name GPUs by their kernel driver (SoCs without PCI)."""
    gpus: list[str] = []
    for card in sorted(DRM.glob("card*")):
        if not re.fullmatch(r"card\d+", card.name):
            continue
        vendor = _PCI_VENDOR_IDS.get(read_text(card / "device" / "vendor").lower())
        driver = Path(os.path.realpath(card / "device" / "driver")).name
        label = f"{vendor} Graphics" if vendor else _SOC_DRIVERS.get(driver)
        if label and label not in gpus:
            gpus.append(label)
    return gpus


def get_gpus() -> tuple[str, ...]:
    """GPU names (with video memory when the driver tells us), most capable first."""
    found: list[tuple[int, str]] = []  # (video memory in bytes, label)
    lspci_slots: dict[str, str] | None = None
    nvidia: dict[str, int] | None = None
    for dev in _pci_display_devices():
        vendor, device = pci_ids_lookup(dev["vendor"], dev["device"])
        name = pretty_gpu_name(vendor, device) if vendor else ""
        if not device:  # unknown to pci.ids (or pci.ids missing): ask lspci
            if lspci_slots is None:
                lspci_slots = parse_lspci_slots(run_cmd(["lspci", "-mm"]))
            name = lspci_slots.get(dev["addr"][5:]) or lspci_slots.get(dev["addr"]) or name
        name = name or f"{_PCI_VENDOR_IDS.get('0x' + dev['vendor'], '')} Graphics".strip()

        vram = 0
        if dev["vendor"] in ("1002", "1022"):  # amdgpu exposes it in sysfs
            raw = read_text(dev["path"] / "mem_info_vram_total")
            vram = int(raw) if raw.isdigit() else 0
        elif dev["vendor"] == "10de":
            nvidia = _nvidia_vram() if nvidia is None else nvidia
            vram = nvidia.get(dev["addr"][-7:], 0)
        found.append((vram, f"{name} {format_vram(vram)}" if vram >= 256 * 2**20 else name))
    found.sort(key=lambda gpu: -gpu[0])  # stable: cards with dedicated memory first
    names = [label for _, label in found]
    if not names:
        names = _gpus_from_drm() or parse_lspci(run_cmd(["lspci", "-mm"]))
    return tuple(names)


# --------------------------------------------------------------------------
# Displays (EDID straight from the kernel: no X11/Wayland tools needed)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Display:
    name: str  # monitor model from its EDID ('' if unknown)
    connector: str  # eDP-1, HDMI-A-1...
    width: int  # native resolution
    height: int
    inches: float | None
    builtin: bool


_BUILTIN_CONNECTORS = ("edp", "lvds", "dsi")


def parse_edid(data: bytes) -> dict:
    """Pull the native size, physical size and monitor name out of an EDID block."""
    if len(data) < 128 or data[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return {}
    info: dict = {}
    mm_w = mm_h = 0
    if data[54] or data[55]:  # first detailed timing = preferred (native) mode
        info["width"] = data[56] | ((data[58] & 0xF0) << 4)
        info["height"] = data[59] | ((data[61] & 0xF0) << 4)
        mm_w = data[66] | ((data[68] & 0xF0) << 4)
        mm_h = data[67] | ((data[68] & 0x0F) << 8)
    if not (mm_w and mm_h):  # fall back to the coarse size in centimetres
        mm_w, mm_h = data[21] * 10, data[22] * 10
    info["mm"] = (mm_w, mm_h)
    for offset in (54, 72, 90, 108):
        block = data[offset:offset + 18]
        if block[0] == 0 and block[1] == 0 and block[3] == 0xFC:
            info["name"] = block[5:18].split(b"\n")[0].decode("ascii", "ignore").strip()
    return info


def get_displays() -> tuple[Display, ...]:
    displays: list[Display] = []
    for conn in sorted(DRM.glob("card*-*")):
        if read_text(conn / "status") != "connected":
            continue
        connector = conn.name.split("-", 1)[1]
        edid = parse_edid(read_bytes(conn / "edid"))
        width = height = 0
        modes = read_text(conn / "modes").splitlines()  # the kernel lists the preferred mode first
        match = re.match(r"(\d+)x(\d+)", modes[0]) if modes else None
        if match:
            width, height = int(match.group(1)), int(match.group(2))
        elif edid.get("width"):
            width, height = edid["width"], edid["height"]
        if not width:
            continue
        inches = diagonal_inches(*edid.get("mm", (0, 0)))
        displays.append(
            Display(
                name=edid.get("name", ""),
                connector=connector,
                width=width,
                height=height,
                inches=round(inches, 1) if inches else None,
                builtin=connector.lower().startswith(_BUILTIN_CONNECTORS),
            )
        )
    displays.sort(key=lambda d: not d.builtin)  # built-in panel first
    return tuple(displays)


# --------------------------------------------------------------------------
# Memory, storage, uptime
# --------------------------------------------------------------------------

_RAM_SIZES = (1, 2, 3, 4, 6, 8, 12, 16, 20, 24, 32, 40, 48, 64, 96, 128, 192, 256, 384, 512)


def format_ram(mem_total_kb: int) -> str:
    """MemTotal is lower than installed RAM (firmware/GPU reservations).

    Round up to the nearest common size when it is close enough; otherwise show
    the real figure instead of inventing one.
    """
    gib = mem_total_kb / 1024 / 1024
    for size in _RAM_SIZES:
        if size >= gib and size - gib <= 0.08 * size + 0.5:
            return f"{size} GB"
    return f"{gib:.1f} GB"


# SMBIOS type 17 reports technology independently of capacity and clock speed.
_RAM_TYPE = re.compile(
    r"(?:(?:LP)?DDR[2-6]?(?:X|_FB_DIMM)?|SDRAM|RDRAM|HBM[23]?|"
    r"FBD2|FBDIMM|DRAM|EDO|RAMBUS|LOGICAL NON-VOLATILE DEVICE)"
)


def memory_types(values: list[str]) -> str | None:
    """Keep distinct technologies in slot order. Never guess from MT/s."""
    types = []
    for raw in values:
        name = raw.upper().strip()
        if "DDR" in name:
            name = name.replace(" ", "")
        if _RAM_TYPE.fullmatch(name) and name not in types:
            types.append(name)
    return " / ".join(types) or None


def parse_udev_memory(text: str) -> str | None:
    """Read systemd's DMI properties from udevadm or the udev cache."""
    props = {}
    for line in text.splitlines():
        key, sep, value = line.removeprefix("E:").partition("=")
        if sep:
            props[key] = value.strip()
    values = []
    for key, value in props.items():
        match = re.fullmatch(r"(MEMORY_DEVICE_\d+)_TYPE", key)
        if not match:
            continue
        slot = match[1]
        if props.get(slot + "_PRESENT") == "0" or props.get(slot + "_SIZE") == "0":
            continue
        values.append(value)
    return memory_types(values)


def parse_dmidecode_memory(text: str) -> str | None:
    """Parse each DMI record independently, skipping unpopulated slots."""
    values = []
    for block in re.split(r"(?m)^\s*Memory Device[ \t]*$", text):
        if re.search(r"(?im)^\s*Size:\s*(?:No Module Installed|0\b)", block):
            continue
        values.extend(re.findall(r"(?m)^[ \t]*Type:[ \t]*(.+)$", block))
    return memory_types(values)


def get_ram_type() -> str | None:
    """Try unprivileged inventory first, then optional firmware tools."""
    def udev_type() -> str | None:
        # udevadm queries the same database. Only spawn it if the file is absent.
        properties = read_text("/run/udev/data/+dmi:id")
        if not properties and DMI.exists():
            properties = run_cmd([
                "udevadm", "info", "--query=property", "--path=/sys/class/dmi/id",
            ])
        return parse_udev_memory(properties)

    def edac_type() -> str | None:
        controller = Path("/sys/devices/system/edac/mc")
        slots = sorted(controller.glob("mc*/dimm*/dimm_mem_type"))
        return memory_types([read_text(path) for path in slots])

    def firmware_type() -> str | None:
        return parse_dmidecode_memory(run_cmd(["dmidecode", "--type", "17"]))

    sources = (edac_type, udev_type, firmware_type)
    for source in sources:
        result = probe(source)
        if result:
            return result
    return None


def get_ram() -> str | None:
    for line in read_text("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            try:
                total = int(line.split()[1])
                return format_ram(total) if total > 0 else None
            except (IndexError, ValueError):
                return None
    return None


def _root_block_name() -> str:
    """Kernel name of the block device holding '/', or ''."""
    source = majmin = ""
    for line in read_text("/proc/self/mountinfo").splitlines():
        left, _, right = line.partition(" - ")
        fields, rest = left.split(), right.split()
        if len(fields) > 4 and fields[4] == "/" and len(rest) >= 2:
            majmin, source = fields[2], rest[1]  # the last mount on '/' wins
    if source.startswith("/dev/"):
        name = Path(os.path.realpath(source)).name
        if (SYS_BLOCK / name).exists():
            return name
    if majmin and not majmin.startswith("0:"):  # btrfs & co. report an anonymous device
        link = SYS_DEV_BLOCK / majmin
        if link.exists():
            return link.resolve().name
    return ""


def _physical_disk(name: str, depth: int = 0) -> Path | None:
    """sysfs directory of the whole physical disk behind a block device."""
    node = SYS_BLOCK / name
    if not node.exists():
        return None
    real = node.resolve()
    if (real / "partition").exists():  # partition -> its disk
        real = real.parent
    slaves = sorted((real / "slaves").glob("*")) if (real / "slaves").is_dir() else []
    if slaves and depth < 6:  # LVM / LUKS / RAID: follow the stack down
        return _physical_disk(slaves[0].name, depth + 1) or real
    return real


def get_storage(name: str) -> tuple[str | None, str | None, str | None]:
    """(capacity such as '512 GB SSD', disk model, free space) of the startup disk."""
    capacity = None
    model = kind = ""
    disk = _physical_disk(name) if name else None
    if disk:
        size = read_text(disk / "size")
        capacity = int(size) * 512 if size.isdigit() and int(size) > 0 else None
        model = re.sub(r"\s+", " ", read_text(disk / "device" / "model"))
        rotational = read_text(disk / "queue" / "rotational")
        if disk.name.startswith("nvme") or rotational == "0":
            kind = "SSD"
        elif rotational == "1" and model:  # virtual disks always claim to be rotational
            kind = "HDD"
    try:
        usage = shutil.disk_usage("/")
    except OSError:
        usage = None
    if capacity is None and usage:
        capacity = usage.total
    if capacity is None:
        return None, None, None
    free = format_capacity(usage.free) if usage else None
    return f"{format_capacity(capacity)} {kind}".strip(), model or None, free


def get_startup_disk(name: str) -> str | None:
    """Return the filesystem label of the root volume."""
    if not name:
        return None
    root = os.path.realpath(f"/dev/{name}")
    for entry in Path("/dev/disk/by-label").glob("*"):
        if os.path.realpath(entry) == root:
            label = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), entry.name)
            return label.strip() or None
    return None


def format_uptime(seconds: int) -> str:
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    parts = []
    if days:
        parts.append(f"{days}d")
    if days or hours:
        parts.append(f"{hours}h")
    parts.append(f"{rest // 60}m")
    return " ".join(parts)


def get_uptime() -> str | None:
    try:
        return format_uptime(int(float(read_text("/proc/uptime").split()[0])))
    except (IndexError, ValueError):
        return None


# --------------------------------------------------------------------------
# OS / session
# --------------------------------------------------------------------------


def parse_os_release(text: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        try:
            parts = shlex.split(value)
        except ValueError:
            parts = [value.strip("\"'")]
        data[key] = parts[0] if parts else ""
    return data


def get_os_name() -> str:
    text = read_text("/etc/os-release") or read_text("/usr/lib/os-release")
    data = parse_os_release(text)
    pretty = data.get("PRETTY_NAME") or " ".join(
        p for p in (data.get("NAME"), data.get("VERSION_ID")) if p
    )
    pretty = re.sub(r"\s*\(.*?\)", "", pretty).strip()  # drop "(trixie)" and similar
    return pretty or platform.system() or "Linux"


# Window managers that do not set XDG_CURRENT_DESKTOP but leave a trace in the environment.
_WM_ENV_HINTS = (
    ("SWAYSOCK", "sway"), ("HYPRLAND_INSTANCE_SIGNATURE", "Hyprland"), ("NIRI_SOCKET", "niri"),
    ("WAYFIRE_SOCKET", "Wayfire"), ("I3SOCK", "i3"), ("BSPWM_SOCKET", "bspwm"),
)


def _desktop_raw() -> str:
    for var in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION", "GDMSESSION"):
        if os.environ.get(var):
            return os.environ[var]
    return next((name for var, name in _WM_ENV_HINTS if os.environ.get(var)), "")


def get_desktop() -> str | None:
    desktop = _desktop_raw().replace(":", " / ")
    session = os.environ.get("XDG_SESSION_TYPE") or (
        "wayland" if os.environ.get("WAYLAND_DISPLAY") else "x11" if os.environ.get("DISPLAY") else ""
    )
    if desktop and session:
        return f"{desktop} ({session})"
    return desktop or session or None


# --------------------------------------------------------------------------
# Everything together
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class SystemInfo:
    model: str
    laptop: bool
    cpu: str | None
    cpu_cores: int | None
    cpu_threads: int | None
    cpu_ghz: float | None
    gpus: tuple[str, ...]
    ram: str | None
    os_name: str
    kernel: str | None
    arch: str | None
    hostname: str | None
    desktop: str | None
    uptime: str | None
    displays: tuple[Display, ...]
    storage: str | None
    storage_model: str | None
    storage_free: str | None
    startup_disk: str | None
    ram_type: str | None = None


def collect() -> SystemInfo:
    """Read each field separately, preserving partial results."""
    # Share results only within this snapshot. Later calls see hardware changes.
    raw_cpu = probe(_cpu_model_raw, "")
    root = probe(_root_block_name, "")
    displays = probe(get_displays, ())
    cores, threads = probe(get_cpu_topology, (None, None))
    storage, storage_model, storage_free = probe(lambda: get_storage(root), (None, None, None))
    return SystemInfo(
        model=probe(get_model, "Linux PC"),
        laptop=probe(lambda: is_laptop(displays), False),
        cpu=probe(lambda: get_cpu(raw_cpu)),
        cpu_cores=cores,
        cpu_threads=threads,
        cpu_ghz=probe(lambda: get_cpu_ghz(raw_cpu)),
        gpus=probe(get_gpus, ()),
        ram=probe(get_ram),
        ram_type=probe(get_ram_type),
        os_name=probe(get_os_name, "Linux"),
        kernel=probe(platform.release),
        arch=probe(platform.machine),
        hostname=probe(socket.gethostname),
        desktop=probe(get_desktop),
        uptime=probe(get_uptime),
        displays=displays,
        storage=storage,
        storage_model=storage_model,
        storage_free=storage_free,
        startup_disk=probe(lambda: get_startup_disk(root)),
    )
