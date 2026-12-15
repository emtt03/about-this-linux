"""English and Spanish presentation shared by GTK and terminal reports."""
from __future__ import annotations

import os
import re

from .inventory import Display, SystemInfo, format_inches


STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "win_title": "About This Linux",
        "load_error": "Could not read system information.",
        "subtitle_laptop": "Laptop",
        "subtitle_desktop": "Desktop",
        "subtitle_laptop_size": "Laptop · {size}-inch",
        "subtitle_desktop_size": "Desktop · {size}-inch",
        "startup_disk": "Startup Disk",
        "cpu": "Processor",
        "gpu": "Graphics",
        "ram": "Memory",
        "os": "OS",
        "storage": "Storage",
        "displays": "Displays",
        "builtin_display": "Built-in Display",
        "inch": "{size}-inch",
        "cores": "Cores",
        "threads": "Threads",
        "cores_value": "{cores} ({threads} threads)",
        "clock": "Clock Speed",
        "clock_value": "{ghz} GHz max",
        "available": "{free} available",
        "more_info": "More Info...",
        "back": "Back",
        "close": "Close",
        "unknown": "Unknown",
        "missing": "Unavailable",
        "hostname": "Name",
        "kernel": "Kernel",
        "arch": "Architecture",
        "desktop": "Desktop",
        "uptime": "Uptime",
        "footer": "About This Linux {version}\nReleased under the MIT License",
    },
    "es": {
        "win_title": "Acerca de este Linux",
        "load_error": "No se pudo leer la información del sistema.",
        "subtitle_laptop": "Portátil",
        "subtitle_desktop": "Escritorio",
        "subtitle_laptop_size": "Portátil · {size} pulgadas",
        "subtitle_desktop_size": "Escritorio · {size} pulgadas",
        "startup_disk": "Disco de arranque",
        "cpu": "Procesador",
        "gpu": "Gráficos",
        "ram": "Memoria",
        "os": "Sistema",
        "storage": "Almacenamiento",
        "displays": "Pantallas",
        "builtin_display": "Pantalla integrada",
        "inch": "{size} pulgadas",
        "cores": "Núcleos",
        "threads": "Hilos",
        "cores_value": "{cores} ({threads} hilos)",
        "clock": "Frecuencia",
        "clock_value": "{ghz} GHz máx.",
        "available": "{free} disponibles",
        "more_info": "Más información...",
        "back": "Atrás",
        "close": "Cerrar",
        "unknown": "Desconocido",
        "missing": "No disponible",
        "hostname": "Nombre",
        "kernel": "Kernel",
        "arch": "Arquitectura",
        "desktop": "Escritorio",
        "uptime": "Tiempo encendido",
        "footer": "About This Linux {version}\nLicencia MIT",
    },
}


def detect_language() -> str:
    """Pick a language from the usual gettext environment variables."""
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var, "")
        for candidate in value.split(":"):
            code = re.split(r"[._@-]", candidate, maxsplit=1)[0].lower()
            if code in STRINGS:
                return code
    return "en"


def get_strings(lang: str | None = None) -> dict[str, str]:
    lang = re.split(r"[._@-]", lang or detect_language(), maxsplit=1)[0].lower()
    # English is the fallback for any missing language or key.
    return {**STRINGS["en"], **STRINGS.get(lang, {})}


# ==========================================================================
# What the card says (shared by the window and the text report)
# ==========================================================================


def builtin_inches(info: SystemInfo) -> str | None:
    panel = next((d for d in info.displays if d.builtin and d.inches), None)
    return format_inches(panel.inches) if panel else None


def subtitle_text(info: SystemInfo, tr: dict[str, str]) -> str:
    kind = "laptop" if info.laptop else "desktop"
    size = builtin_inches(info)
    if size:
        return tr[f"subtitle_{kind}_size"].format(size=size)
    return tr[f"subtitle_{kind}"]


def main_rows(info: SystemInfo, tr: dict[str, str]) -> list[tuple[str, str]]:
    rows = [
        (tr["cpu"], info.cpu or tr["unknown"]),
        (tr["gpu"], "\n".join(info.gpus) or tr["unknown"]),
        (tr["ram"], " ".join(filter(None, (info.ram, info.ram_type))) or tr["missing"]),
    ]
    if info.startup_disk or info.storage:
        rows.append((tr["startup_disk"], info.startup_disk or info.storage))
    rows.append((tr["os"], info.os_name))
    return rows


def display_label(display: Display, tr: dict[str, str]) -> str:
    if display.builtin:
        return tr["builtin_display"]
    return display.name or display.connector


def display_value(display: Display, tr: dict[str, str]) -> str:
    resolution = f"{display.width}\u00a0×\u00a0{display.height}"
    if display.inches:
        return f"{tr['inch'].format(size=format_inches(display.inches))} ({resolution})"
    return resolution


def detail_rows(info: SystemInfo, tr: dict[str, str]) -> list[tuple[str, str | None]]:
    """Rows of the 'More Info' page. A value of None marks a section heading."""
    rows: list[tuple[str, str | None]] = [(tr["hostname"], info.hostname)]
    if info.cpu_cores:
        threads = info.cpu_threads or info.cpu_cores
        rows.append((tr["cores"], tr["cores_value"].format(cores=info.cpu_cores, threads=threads)
                     if threads != info.cpu_cores else str(info.cpu_cores)))
    elif info.cpu_threads:
        rows.append((tr["threads"], str(info.cpu_threads)))
    if info.cpu_ghz:
        rows.append((tr["clock"], tr["clock_value"].format(ghz=f"{info.cpu_ghz:.1f}")))
    rows += [
        (tr["kernel"], info.kernel),
        (tr["arch"], info.arch),
        (tr["desktop"], info.desktop or ""),
        (tr["uptime"], info.uptime or ""),
    ]
    rows = [(k, v) for k, v in rows if v]
    if info.displays:
        rows.append((tr["displays"], None))
        rows += [(display_label(d, tr), display_value(d, tr)) for d in info.displays]
    if info.storage:
        lines = [info.storage]
        if info.storage_model:
            lines.append(info.storage_model)
        if info.storage_free:
            lines.append(tr["available"].format(free=info.storage_free))
        rows.append((tr["storage"], "\n".join(lines)))
    return rows


def format_text(info: SystemInfo, tr: dict[str, str]) -> str:
    """Plain-text version of the card, for terminals and for systems without GTK."""
    rows = main_rows(info, tr) + [(tr["more_info"].rstrip("."), None)] + detail_rows(info, tr)
    width = max(len(k) for k, v in rows if v is not None)
    out = [info.model, subtitle_text(info, tr), ""]
    for key, value in rows:
        if value is None:
            out += ["", key]
            continue
        first, *rest = value.split("\n")
        out.append(f"  {key:>{width}}  {first}")
        out += [f"  {'':>{width}}  {line}" for line in rest]
    return "\n".join(out)
