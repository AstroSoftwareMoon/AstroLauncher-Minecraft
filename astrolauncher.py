#!/usr/bin/env python3
"""
AstroLauncher 3.7 - Launcher de Minecraft multiplataforma (Windows, Linux, macOS)
"""
import os
import subprocess
import sys
from pathlib import Path

# --------------------------------------------------------------------------- #
#  Autoinstalación de dependencias
# --------------------------------------------------------------------------- #
import platform as _platform

VENV_DIR = Path.home() / ".local" / "share" / "astrolauncher" / "venv"
REQUIREMENTS = ["customtkinter", "pillow", "minecraft-launcher-lib>=6.0"]

_IS_WINDOWS = _platform.system() == "Windows"
_IS_MACOS = _platform.system() == "Darwin"


def _venv_python() -> Path:
    if _IS_WINDOWS:
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def _bootstrap():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        if _IS_WINDOWS:
            sys.exit("Falta tkinter. Reinstala Python desde python.org con la opción 'tcl/tk'.")
        elif _IS_MACOS:
            sys.exit("Falta tkinter. Instala Python desde python.org o ejecuta:\n  brew install python-tk")
        else:
            sys.exit("Falta tkinter. Ejecuta:\n  sudo apt install python3-tk python3-venv")
    try:
        import customtkinter  # noqa: F401
        import minecraft_launcher_lib  # noqa: F401
        import PIL  # noqa: F401
        return
    except ImportError:
        pass
    if Path(sys.prefix) == VENV_DIR:
        sys.exit("No se pudieron instalar las dependencias. Revisa tu conexión.")
    print("Primera ejecución: instalando dependencias...")
    py = _venv_python()
    try:
        if not py.exists():
            import venv
            venv.create(VENV_DIR, with_pip=True)
        subprocess.check_call([str(py), "-m", "pip", "install", "--upgrade", *REQUIREMENTS])
    except Exception as exc:
        msg = f"No se pudo preparar el entorno ({exc}).\n"
        if _IS_WINDOWS:
            msg += "Prueba: pip install customtkinter pillow minecraft-launcher-lib"
        elif _IS_MACOS:
            msg += "Prueba: pip3 install customtkinter pillow minecraft-launcher-lib"
        else:
            msg += "Prueba: sudo apt install python3-venv python3-pip"
        sys.exit(msg)
    os.execv(str(py), [str(py), os.path.abspath(__file__), *sys.argv[1:]])


def _install_desktop_entry():
    if _IS_WINDOWS or _IS_MACOS:
        print("El acceso directo solo se crea en Linux con este comando.")
        return
    apps = Path.home() / ".local" / "share" / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    (apps / "astrolauncher.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=AstroLauncher\n"
        "Comment=Launcher de Minecraft (premium y no premium)\n"
        f'Exec=python3 "{os.path.abspath(__file__)}"\nTerminal=false\nCategories=Game;\n'
    )
    print("Acceso directo creado: busca 'AstroLauncher' en el menú.")


_bootstrap()
if "--install" in sys.argv:
    _install_desktop_entry()
    sys.exit(0)

# --------------------------------------------------------------------------- #
import datetime
import hashlib
import http.server
import io
import json
import re
import shlex
import shutil
import socket
import struct
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
import webbrowser
import zipfile
from tkinter import filedialog, messagebox
from urllib.parse import parse_qs, quote, urlparse

import customtkinter as ctk
import minecraft_launcher_lib as mll
from minecraft_launcher_lib.microsoft_account import (
    complete_login, complete_refresh, get_secure_login_data, parse_auth_code_url,
)
from PIL import Image

# --------------------------------------------------------------------------- #
#  Paleta AstroLauncher
# --------------------------------------------------------------------------- #
BG          = ("#f4f5f8", "#0a0c10")
PANEL       = ("#ffffff", "#101319")
CARD        = ("#ffffff", "#161a22")
RAISED      = ("#eceef2", "#1d222c")
BORDER      = ("#d8dbe2", "#242a36")
TEXT        = ("#0e1118", "#eef0f6")
MUTED       = ("#6b7280", "#8891a3")
DIM         = ("#9aa0ad", "#5b6375")

ACCENT      = "#4ade80"
ACCENT_HOV  = "#22c55e"
ACCENT_TXT  = "#04240f"
BLUE        = "#6366f1"
BLUE_HOV    = "#818cf8"
DANGER      = "#ef4444"
DANGER_HOV  = "#f87171"
MOSS        = "#10b981"
MOSS_HOV    = "#34d399"
AMBER       = "#f59e0b"
AMBER_HOV   = "#fbbf24"
PURPLE      = "#a855f7"
PURPLE_HOV  = "#c084fc"

SEG_OFF     = ("#e4e6ea", "#222833")
SEG_OFF_HOV = ("#d8dbe2", "#2b3240")
SEG_ON      = ACCENT
SEG_ON_HOV  = ACCENT_HOV

FONT = "Segoe UI" if _IS_WINDOWS else ("Helvetica Neue" if _IS_MACOS else "Ubuntu")

APP_NAME = "AstroLauncher"
APP_VERSION = "3.7"
DISCORD_URL = "https://discord.gg/eBszxvAuhN"

if _IS_WINDOWS:
    _cfg_base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    CONFIG_DIR = _cfg_base / "astrolauncher"
elif _IS_MACOS:
    CONFIG_DIR = Path.home() / "Library" / "Application Support" / "astrolauncher"
else:
    CONFIG_DIR = Path.home() / ".config" / "astrolauncher"

CONFIG_FILE = CONFIG_DIR / "config.json"
ERROR_LOG = CONFIG_DIR / "error.log"
SKINS_DIR = CONFIG_DIR / "skins"
DEFAULT_REDIRECT = "http://localhost"
MODRINTH = "https://api.modrinth.com/v2"
USER_AGENT = f"AstroLauncher/{APP_VERSION} ({_platform.system()})"
AZURE_PORTAL = "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade"
AZURE_ACCESS_INFO = "https://aka.ms/AppRegInfo"

# --------------------------------------------------------------------------- #
#  Servidores predeterminados
# --------------------------------------------------------------------------- #
SERVERS_VERSION = 3

DEFAULT_SERVERS = [
    {"name": "2b2t", "address": "2b2t.org", "category": "Anarquía", "favorite": True},
    {"name": "Minewind", "address": "mcbs.minewind.net", "category": "Anarquía", "favorite": True},
    {"name": "8b8t", "address": "8b8t.me", "category": "Anarquía", "favorite": False},
    {"name": "3b9t", "address": "play.3b9t.com", "category": "Anarquía", "favorite": False},
    {"name": "6b6t", "address": "join.6b6t.org", "category": "Anarquía", "favorite": False},
    {"name": "Nova Anarchy", "address": "nova-anarchy.net", "category": "Anarquía", "favorite": False},
    {"name": "LBLT", "address": "lblt.xyz", "category": "Anarquía", "favorite": False},
    {"name": "Anarchy.ae", "address": "anarchy.ae", "category": "Anarquía", "favorite": False},
    {"name": "VolcanWare Anarchy", "address": "play.volcanware.xyz", "category": "Anarquía", "favorite": False},
    {"name": "Constantiam", "address": "constantiam.net", "category": "Anarquía", "favorite": False},
    {"name": "9b9t", "address": "9b9t.com", "category": "Anarquía", "favorite": False},
    {"name": "Hypixel", "address": "mc.hypixel.net", "category": "Minijuegos", "favorite": True},
    {"name": "CubeCraft", "address": "play.cubecraft.net", "category": "Minijuegos", "favorite": False},
    {"name": "PikaNetwork", "address": "play.pika-network.net", "category": "Minijuegos", "favorite": False},
    {"name": "JartexNetwork", "address": "play.jartexnetwork.com", "category": "Minijuegos", "favorite": False},
    {"name": "Minehut", "address": "minehut.com", "category": "Minijuegos", "favorite": False},
    {"name": "LoyisaCraft", "address": "play.loyisa.cn", "category": "Minijuegos", "favorite": False},
    {"name": "Minemen Club", "address": "minemen.club", "category": "PvP", "favorite": False},
    {"name": "Hoplite", "address": "hoplite.gg", "category": "PvP", "favorite": False},
    {"name": "Bridger Land", "address": "bridger.land", "category": "PvP", "favorite": False},
    {"name": "DonutSMP", "address": "donutsmp.net", "category": "SMP", "favorite": True},
    {"name": "Wynncraft", "address": "play.wynncraft.com", "category": "MMORPG", "favorite": True},
    {"name": "Mineberry", "address": "go.mineberry.org", "category": "SMP", "favorite": False},
    {"name": "ManaCube", "address": "play.manacube.com", "category": "SMP", "favorite": False},
    {"name": "Complex Gaming", "address": "hub.mc-complex.com", "category": "SMP", "favorite": False},
    {"name": "Purple Prison", "address": "purpleprison.net", "category": "SMP", "favorite": False},
    {"name": "Mineplex (legacy)", "address": "mineplex.com", "category": "Clásicos", "favorite": False},
]

JVM_PRESETS = {
    "Ninguno": [],
    "Rendimiento (G1)": [
        "-XX:+UseG1GC", "-XX:MaxGCPauseMillis=50", "-XX:+UnlockExperimentalVMOptions",
        "-XX:G1NewSizePercent=20", "-XX:G1ReservePercent=20", "-XX:+DisableExplicitGC"],
    "Aikar (servidores / modpacks)": [
        "-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200",
        "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC", "-XX:+AlwaysPreTouch",
        "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40", "-XX:G1HeapRegionSize=8M",
        "-XX:G1ReservePercent=20", "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
        "-XX:InitiatingHeapOccupancyPercent=15", "-XX:G1MixedGCLiveThresholdPercent=90",
        "-XX:G1RSetUpdatingPauseTimePercent=5", "-XX:SurvivorRatio=32",
        "-XX:+PerfDisableSharedMem", "-XX:MaxTenuringThreshold=1"],
}

CONTENT_TYPES = {
    "Mods": {"dir": "mods", "ext": ".jar", "mr": "mod", "loader": True},
    "Texturas": {"dir": "resourcepacks", "ext": ".zip", "mr": "resourcepack", "loader": False},
    "Shaders": {"dir": "shaderpacks", "ext": ".zip", "mr": "shader", "loader": False},
}

DEFAULT_PROFILE = {
    "version": "", "loader": "Vanilla", "loader_version": "", "ram_gb": 4,
    "jvm_preset": "Ninguno", "jvm_args": "", "width": 0, "height": 0, "fullscreen": False,
    "game_args": "", "playtime_s": 0, "last_played": "",
}
DEFAULT_CONFIG = {
    "theme": "dark",
    "mode": "offline",
    "username": "Steve",
    "selected_profile": "Principal",
    "profiles": {"Principal": dict(DEFAULT_PROFILE)},
    "servers": list(DEFAULT_SERVERS),
    "servers_version": SERVERS_VERSION,
    "root_dir": str(Path.home() / ".astrolauncher"),
    "java_path": "",
    "show_snapshots": False,
    "close_on_launch": False,
    "compact_mode": False,
    "ms_client_id": "",
    "ms_redirect": DEFAULT_REDIRECT,
    "ms_name": "",
    "ms_uuid": "",
    "ms_refresh": "",
    "total_playtime_s": 0,
    "total_launches": 0,
}

LOGO_ASCII = r"""
 █████╗ ███████╗████████╗██████╗  ██████╗
██╔══██╗██╔════╝╚══██╔══╝██╔══██╗██╔═══██╗
███████║███████╗   ██║   ██████╔╝██║   ██║
██╔══██║╚════██║   ██║   ██╔══██╗██║   ██║
██║  ██║███████║   ██║   ██║  ██║╚██████╔╝
╚═╝  ╚═╝╚══════╝   ╚═╝   ╚═╝  ╚═╝ ╚═════╝
"""

POPULAR_SKINS = [
    "Notch", "jeb_", "Dinnerbone", "Grumm", "Herobrine",
    "Dream", "Technoblade", "GeorgeNotFound", "Sapnap", "TommyInnit",
    "Ph1LzA", "CaptainSparklez", "DanTDM", "MrBeast", "KreekCraft",
    "Skeppy", "BadBoyHalo", "WilburSoot", "Eret", "Fundy",
    "Tubbo", "Ranboo", "Quackity", "KarlJacobs", "Niki",
    "Punz", "Purpled", "Antfrost", "Velvet", "Awesamdude",
    "Ninja", "xQc", "PewDiePie", "Markiplier", "jacksepticeye",
    "SkyDoesMinecraft", "Syndicate", "KSI", "Logdotzip", "PopularMMOs",
]

CAPE_BADGES = {
    "Migrator": ("Migrator", ACCENT, ACCENT_TXT),
    "Mojang": ("Mojang", PURPLE, "#ffffff"),
    "MineCon": ("MineCon", BLUE, "#ffffff"),
    "MineCon2012": ("MineCon 2012", BLUE, "#ffffff"),
    "MineCon2013": ("MineCon 2013", BLUE, "#ffffff"),
    "MineCon2015": ("MineCon 2015", BLUE, "#ffffff"),
    "MineCon2016": ("MineCon 2016", BLUE, "#ffffff"),
    "Translator": ("Traductor", MOSS, "#04240f"),
    "Chinese Translator": ("Traductor CN", MOSS, "#04240f"),
    "MapMaker": ("Map Maker", AMBER, "#221800"),
    "Realms MapMaker": ("Realms MapMaker", AMBER, "#221800"),
    "Optifine": ("OptiFine", "#e8642a", "#ffffff"),
    "Lunar": ("Lunar Client", "#8b5cf6", "#ffffff"),
    "Badlion": ("Badlion", "#d97706", "#ffffff"),
    "Labymod": ("LabyMod", "#0ea5e9", "#ffffff"),
    "MinecraftCapes Mod": ("MinecraftCapes", "#14b8a6", "#ffffff"),
    "Cape-Optifine": ("OptiFine Cape", "#e8642a", "#ffffff"),
    "Capes Mod": ("Capes Mod", "#14b8a6", "#ffffff"),
    "OF Cape": ("OptiFine", "#e8642a", "#ffffff"),
    "5 Year Anniversary": ("5º Aniversario", AMBER, "#221800"),
    "10 Year Anniversary": ("10º Aniversario", AMBER, "#221800"),
    "15 Year Anniversary": ("15º Aniversario", AMBER, "#221800"),
    "Vanilla Cape": ("Vanilla", ACCENT, ACCENT_TXT),
    "Follower's Cape": ("Follower's", "#06b6d4", "#04241f"),
    "Purple Heart": ("Purple Heart", PURPLE, "#ffffff"),
    "Veteran": ("Veteran", AMBER, "#221800"),
    "Menace": ("Menace", DANGER, "#ffffff"),
    "Home Cape": ("Home", MOSS, "#04240f"),
}


# --------------------------------------------------------------------------- #
#  Utilidades
# --------------------------------------------------------------------------- #
def _merge_default_servers(cfg: dict) -> dict:
    current_version = int(cfg.get("servers_version", 0))
    if current_version >= SERVERS_VERSION:
        return cfg
    servers = cfg.get("servers") or []
    existing = {s.get("address", "").lower() for s in servers}
    added = 0
    for srv in DEFAULT_SERVERS:
        addr = srv["address"].lower()
        if addr not in existing:
            servers.append(dict(srv))
            existing.add(addr)
            added += 1
    cfg["servers"] = servers
    cfg["servers_version"] = SERVERS_VERSION
    if added:
        print(f"[AstroLauncher] Añadidos {added} servidores predeterminados nuevos.")
    return cfg


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    exists = False
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text()))
        exists = True
    except Exception:
        pass
    if not cfg["profiles"]:
        cfg["profiles"] = {"Principal": dict(DEFAULT_PROFILE)}
    if cfg["selected_profile"] not in cfg["profiles"]:
        cfg["selected_profile"] = next(iter(cfg["profiles"]))
    for p in cfg["profiles"].values():
        for k, v in DEFAULT_PROFILE.items():
            p.setdefault(k, v)
    for s in cfg.get("servers", []):
        s.setdefault("category", "Otros")
        s.setdefault("favorite", False)
    cfg = _merge_default_servers(cfg)
    if exists and cfg.get("servers_version") == SERVERS_VERSION:
        try:
            save_config(cfg)
        except Exception:
            pass
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))
    if not _IS_WINDOWS:
        os.chmod(CONFIG_FILE, 0o600)


def offline_uuid(name: str) -> str:
    digest = hashlib.md5(f"OfflinePlayer:{name}".encode()).digest()
    return str(uuid.UUID(bytes=digest, version=3))


def total_ram_gb() -> int:
    try:
        if _IS_WINDOWS:
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return max(1, int(stat.ullTotalPhys / (1024 ** 3)))
            return 8
        elif _IS_MACOS:
            import subprocess as _sp
            out = _sp.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
            return max(1, int(out) // (1024 ** 3))
        else:
            return max(1, int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 ** 3)))
    except Exception:
        return 8


def fmt_time(seconds) -> str:
    h, m = divmod(int(seconds) // 60, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def fmt_size(n) -> str:
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def fmt_count(n) -> str:
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def fmt_version_date(date_value) -> str:
    """Acepta str ISO o datetime.datetime. Devuelve '14 feb 2025'."""
    if not date_value:
        return ""
    if isinstance(date_value, datetime.datetime):
        try:
            return date_value.strftime("%d %b %Y").lower()
        except Exception:
            return ""
    s = str(date_value)
    try:
        dt = datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
        return dt.strftime("%d %b %Y").lower()
    except Exception:
        return s[:10]


def dir_size(path: Path) -> int:
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += (Path(dirpath) / f).stat().st_size
            except OSError:
                pass
    return total


def open_path(path) -> None:
    p = str(path)
    if _IS_WINDOWS:
        os.startfile(p)
    elif _IS_MACOS:
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


def reset_scroll(scrollable_frame) -> None:
    """Reinicia el scroll vertical al inicio (arriba) para evitar que quede desplazado."""
    try:
        if hasattr(scrollable_frame, "_parent_canvas"):
            scrollable_frame._parent_canvas.yview_moveto(0.0)
    except Exception:
        pass


def http_get(url: str, timeout: int = 15, headers: dict = None) -> bytes:
    h = {"User-Agent": USER_AGENT}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    return urllib.request.urlopen(req, timeout=timeout).read()


def http_json(url: str, timeout: int = 15):
    return json.loads(http_get(url, timeout=timeout))


def http_post_json(url: str, payload: dict, timeout: int = 30):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    tmp.replace(dest)


def sha1_of(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def uses_quickplay(mc_version: str) -> bool:
    m = re.match(r"1\.(\d+)", mc_version or "")
    if m:
        return int(m.group(1)) >= 20
    return bool(re.match(r"\d\dw\d\d", mc_version or ""))


def parse_address(address: str, default_port: int = 25565):
    address = address.strip()
    if address.count(":") == 1:
        host, port = address.rsplit(":", 1)
        if port.isdigit():
            return host, int(port)
    return address, default_port


# ---------------------------------------------------------------- Modrinth --
def _modrinth_search(query: str, kind: str, version: str, loader: str = None,
                     sort_index: str = "relevance", limit: int = 20,
                     use_version: bool = True) -> list:
    """Búsqueda flexible en Modrinth. Devuelve los hits."""
    spec = CONTENT_TYPES.get(kind) if kind in CONTENT_TYPES else None
    if kind == "Modpacks":
        facets = [["project_type:modpack"]]
        if loader:
            facets.append([f"categories:{loader}", "categories:fabric", "categories:forge"])
    else:
        mr_type = spec["mr"] if spec else "mod"
        facets = [[f"project_type:{mr_type}"]]
        if use_version and version:
            facets.append([f"versions:{version}"])
        if loader and spec and spec["loader"]:
            facets.append([f"categories:{loader}"])

    url = (f"{MODRINTH}/search?query={quote(query)}&limit={limit}"
           f"&index={sort_index}&facets={quote(json.dumps(facets))}")
    return http_json(url, timeout=20).get("hits", [])


def _featured_mods(kind: str, version: str, loader: str = None) -> list:
    """Mods populares destacados para mostrar antes de buscar."""
    return _modrinth_search("", kind, version, loader, sort_index="downloads",
                            limit=20, use_version=False)


def modrinth_install(pid, mc_ver, loader, dest_dir: Path, seen: set, depth=0) -> list:
    if pid in seen or depth > 2:
        return []
    seen.add(pid)
    url = f"{MODRINTH}/project/{pid}/version?game_versions={quote(json.dumps([mc_ver]))}"
    if loader:
        url += f"&loaders={quote(json.dumps([loader]))}"
    versions = http_json(url)
    if not versions:
        # Reintento sin filtro de versión
        url2 = f"{MODRINTH}/project/{pid}/version"
        if loader:
            url2 += f"?loaders={quote(json.dumps([loader]))}"
        versions = http_json(url2)
    if not versions:
        raise RuntimeError(f"No hay versión compatible con {mc_ver}"
                           + (f" ({loader})" if loader else ""))
    v = versions[0]
    f = next((x for x in v["files"] if x.get("primary")), v["files"][0])
    dest = dest_dir / f["filename"]
    if not dest.exists():
        download_file(f["url"], dest)
    done = [f["filename"]]
    for dep in v.get("dependencies", []):
        if dep.get("dependency_type") == "required" and dep.get("project_id"):
            try:
                done += modrinth_install(dep["project_id"], mc_ver, loader, dest_dir, seen,
                                         depth + 1)
            except Exception:
                pass
    return done


def update_mods(mods_dir: Path, loader: str, mc_ver: str, progress=lambda t: None) -> list:
    jars = list(mods_dir.glob("*.jar"))
    if not jars:
        return []
    hashes = {sha1_of(f): f for f in jars}
    result = http_post_json(f"{MODRINTH}/version_files/update", {
        "hashes": list(hashes), "algorithm": "sha1",
        "loaders": [loader.lower()], "game_versions": [mc_ver]})
    updated = []
    for h, ver in result.items():
        old = hashes.get(h)
        if old is None:
            continue
        f = next((x for x in ver["files"] if x.get("primary")), ver["files"][0])
        if f.get("hashes", {}).get("sha1") == h:
            continue
        progress(f"Actualizando {old.name}...")
        dest = mods_dir / f["filename"]
        download_file(f["url"], dest)
        if dest != old:
            old.unlink(missing_ok=True)
        updated.append((old.name, dest.name))
    return updated


def install_mrpack(mrpack: Path, inst: Path, progress=lambda t: None) -> dict:
    with zipfile.ZipFile(mrpack) as z:
        index = json.loads(z.read("modrinth.index.json"))
        deps = index.get("dependencies", {})
        mc = deps.get("minecraft")
        if "fabric-loader" in deps:
            loader, lv = "Fabric", deps["fabric-loader"]
        elif "forge" in deps:
            loader, lv = "Forge", f"{mc}-{deps['forge']}"
        else:
            raise RuntimeError("Este modpack usa un loader no soportado (solo Fabric y Forge).")
        inst.mkdir(parents=True, exist_ok=True)
        base = inst.resolve()
        files = [f for f in index.get("files", [])
                 if (f.get("env") or {}).get("client") != "unsupported"]
        for i, f in enumerate(files, 1):
            dest = (inst / f["path"]).resolve()
            if base not in dest.parents:
                raise RuntimeError(f"Ruta no válida dentro del modpack: {f['path']}")
            progress(f"Descargando {i}/{len(files)}: {dest.name}")
            if not dest.exists():
                download_file(f["downloads"][0], dest)
            expected = (f.get("hashes") or {}).get("sha1")
            if expected and sha1_of(dest) != expected:
                dest.unlink(missing_ok=True)
                raise RuntimeError(f"Archivo corrupto: {dest.name}")
        progress("Copiando configuración del modpack...")
        for prefix in ("overrides/", "client-overrides/"):
            for info in z.infolist():
                if info.is_dir() or not info.filename.startswith(prefix):
                    continue
                dest = (inst / info.filename[len(prefix):]).resolve()
                if base not in dest.parents:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
    return {"name": index.get("name", "Modpack"), "version": mc, "loader": loader,
            "loader_version": lv}


# ----------------------------------------------------------------- Archivos --
def zip_dir(src: Path, dest: Path, exclude=(), prefix: str = "") -> None:
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for dirpath, dirnames, filenames in os.walk(src):
            here = Path(dirpath)
            if here == src:
                dirnames[:] = [d for d in dirnames if d not in exclude]
            for fname in filenames:
                p = here / fname
                z.write(p, Path(prefix) / p.relative_to(src))


def backup_world(saves: Path, name: str, backups: Path) -> Path:
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = backups / f"{name}__{stamp}.zip"
    zip_dir(saves / name, dest, prefix=name)
    return dest


def restore_world(zip_path: Path, saves: Path) -> str:
    saves.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        if "level.dat" in names:
            world = zip_path.stem.split("__")[0]
            target = saves / world
            if target.exists():
                shutil.rmtree(target)
            z.extractall(target)
            return world
        world = names[0].split("/")[0]
        target = saves / world
        if target.exists():
            shutil.rmtree(target)
        z.extractall(saves)
        return world


# ---------------------------------------------------------------- Servidores --
def _varint(n: int) -> bytes:
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | 0x80 if n else b])
        if not n:
            return out


def _read_varint(sock) -> int:
    result = 0
    for i in range(5):
        b = sock.recv(1)
        if not b:
            raise ConnectionError("conexión cerrada")
        v = b[0]
        result |= (v & 0x7F) << (7 * i)
        if not v & 0x80:
            return result
    raise ConnectionError("varint demasiado largo")


def ping_server(host: str, port: int = 25565, timeout: float = 4.0) -> dict:
    t0 = time.time()
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.settimeout(timeout)
        hs = b"\x00" + _varint(765) + _varint(len(host.encode())) + host.encode() \
            + struct.pack(">H", port) + _varint(1)
        s.sendall(_varint(len(hs)) + hs)
        s.sendall(b"\x01\x00")
        _read_varint(s)
        _read_varint(s)
        n = _read_varint(s)
        data = b""
        while len(data) < n:
            chunk = s.recv(n - len(data))
            if not chunk:
                raise ConnectionError("respuesta incompleta")
            data += chunk
    ms = int((time.time() - t0) * 1000)
    j = json.loads(data.decode("utf-8", "replace"))
    desc = j.get("description", "")
    if isinstance(desc, dict):
        text = desc.get("text", "") + "".join(
            e.get("text", "") if isinstance(e, dict) else str(e) for e in desc.get("extra", []))
    else:
        text = str(desc)
    text = re.sub(r"§.", "", text).replace("\n", " ").strip()
    players = j.get("players", {})
    return {"motd": text, "online": players.get("online", 0), "max": players.get("max", 0),
            "version": j.get("version", {}).get("name", "?"), "ms": ms}


# --------------------------------------------------------------------- Skins --
def render_skin_front(img: Image.Image, scale: int = 8) -> Image.Image:
    img = img.convert("RGBA")
    legacy = img.height == 32
    out = Image.new("RGBA", (16, 32), (0, 0, 0, 0))

    def part(x, y, w, h):
        return img.crop((x, y, x + w, y + h))

    def put(p, pos):
        out.alpha_composite(p, pos)

    put(part(8, 8, 8, 8), (4, 0))
    put(part(20, 20, 8, 12), (4, 8))
    rarm, rleg = part(44, 20, 4, 12), part(4, 20, 4, 12)
    if legacy:
        larm = rarm.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        lleg = rleg.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    else:
        larm, lleg = part(36, 52, 4, 12), part(20, 52, 4, 12)
    put(rarm, (0, 8))
    put(larm, (12, 8))
    put(rleg, (4, 20))
    put(lleg, (8, 20))
    put(part(40, 8, 8, 8), (4, 0))
    if not legacy:
        put(part(20, 36, 8, 12), (4, 8))
        put(part(44, 36, 4, 12), (0, 8))
        put(part(52, 52, 4, 12), (12, 8))
        put(part(4, 36, 4, 12), (4, 20))
        put(part(4, 52, 4, 12), (8, 20))
    return out.resize((16 * scale, 32 * scale), Image.Resampling.NEAREST)


def upload_skin(token: str, path: Path, variant: str) -> None:
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="variant"\r\n\r\n'
            f"{variant}\r\n").encode()
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
             f'filename="skin.png"\r\nContent-Type: image/png\r\n\r\n').encode()
    body += path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        "https://api.minecraftservices.com/minecraft/profile/skins", data=body, method="POST",
        headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT,
                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Mojang respondió {exc.code}: {exc.read().decode(errors='ignore')[:200]}")


# ------------------------------------------------------ Capas (API directa) --
def mojang_get_profile(token: str) -> dict:
    """Devuelve el perfil de Minecraft: name, id, skins[], capes[]."""
    data = http_get("https://api.minecraftservices.com/minecraft/profile",
                    timeout=15, headers={"Authorization": f"Bearer {token}"})
    return json.loads(data)


def mojang_get_capes(token: str) -> tuple:
    """Devuelve (lista_capas, id_capa_activa_o_None)."""
    try:
        profile = mojang_get_profile(token)
    except Exception:
        return [], None
    capes = profile.get("capes", []) or []
    active_id = None
    for c in capes:
        if c.get("state") == "ACTIVE":
            active_id = c.get("id")
            break
    return capes, active_id


def mojang_set_active_cape(token: str, cape_id: str) -> None:
    body = json.dumps({"capeId": cape_id}).encode()
    req = urllib.request.Request(
        "https://api.minecraftservices.com/minecraft/profile/capes/active",
        data=body, method="PUT",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json",
                 "User-Agent": USER_AGENT})
    try:
        urllib.request.urlopen(req, timeout=15).read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Mojang respondió {exc.code}: {exc.read().decode(errors='ignore')[:200]}")


def mojang_hide_active_cape(token: str) -> None:
    req = urllib.request.Request(
        "https://api.minecraftservices.com/minecraft/profile/capes/active",
        method="DELETE",
        headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT})
    try:
        urllib.request.urlopen(req, timeout=15).read()
    except urllib.error.HTTPError as exc:
        # 204 No Content es normal también
        if exc.code not in (204, 200):
            raise RuntimeError(f"Mojang respondió {exc.code}")


# ---------------------------------------------------------- Skins online --
def fetch_skin_bytes(username: str, timeout: int = 8) -> bytes:
    url = f"https://mc-heads.net/skin/{quote(username)}"
    return http_get(url, timeout=timeout)


def fetch_skin_head_render(username: str, size: int = 64) -> Image.Image:
    url = f"https://mc-heads.net/avatar/{quote(username)}/{size}"
    return Image.open(io.BytesIO(http_get(url, timeout=8))).convert("RGBA")


def java_info(java_path: str = "") -> str:
    out = subprocess.run([java_path or "java", "-version"], capture_output=True, text=True,
                         timeout=15)
    return (out.stderr or out.stdout).strip()


# --------------------------------------------------------------------------- #
#  Widgets
# --------------------------------------------------------------------------- #
def w_label(parent, text, size=13, bold=False, color=TEXT, **kw):
    return ctk.CTkLabel(parent, text=text, text_color=color,
                        font=(FONT, size, "bold" if bold else "normal"), **kw)


def w_button(parent, text, command, kind="ghost", **kw):
    styles = {
        "main":   (ACCENT, ACCENT_HOV, ACCENT_TXT),
        "ghost":  (RAISED, BORDER, TEXT),
        "blue":   (BLUE, BLUE_HOV, "#ffffff"),
        "danger": (DANGER, DANGER_HOV, "#ffffff"),
        "moss":   (MOSS, MOSS_HOV, "#04240f"),
        "amber":  (AMBER, AMBER_HOV, "#221800"),
        "purple": (PURPLE, PURPLE_HOV, "#ffffff"),
    }
    fg, hv, tc = styles[kind]
    kw.setdefault("height", 38)
    kw.setdefault("corner_radius", 10)
    return ctk.CTkButton(parent, text=text, command=command, fg_color=fg, hover_color=hv,
                         text_color=tc, font=(FONT, 14, "bold" if kind == "main" else "normal"),
                         **kw)


def w_entry(parent, width=420, **kw):
    return ctk.CTkEntry(parent, width=width, height=38, font=(FONT, 13), fg_color=RAISED,
                        border_color=BORDER, text_color=TEXT, corner_radius=10, **kw)


def w_card(parent, **kw):
    kw.setdefault("fg_color", CARD)
    kw.setdefault("corner_radius", 16)
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", BORDER)
    return ctk.CTkFrame(parent, **kw)


def w_segmented(parent, values, command, text_color=None):
    return ctk.CTkSegmentedButton(
        parent, values=values, command=command, font=(FONT, 13, "bold"), height=36,
        corner_radius=10,
        selected_color=SEG_ON, selected_hover_color=SEG_ON_HOV,
        unselected_color=SEG_OFF, unselected_hover_color=SEG_OFF_HOV,
        text_color=text_color or "#ffffff")


def w_menu(parent, values, command, width=190):
    return ctk.CTkOptionMenu(
        parent, values=values, command=command, width=width, height=38, font=(FONT, 14),
        corner_radius=10,
        fg_color=RAISED, button_color=RAISED, button_hover_color=BORDER, text_color=TEXT,
        dropdown_fg_color=CARD, dropdown_text_color=TEXT, dropdown_hover_color=RAISED,
        dropdown_font=(FONT, 13))


def w_switch(parent, text, **kw):
    return ctk.CTkSwitch(parent, text=text, font=(FONT, 13), text_color=TEXT,
                         progress_color=kw.pop("progress_color", ACCENT),
                         button_color=kw.pop("button_color", "#ffffff"),
                         **kw)


# --------------------------------------------------------------------------- #
#  Toast
# --------------------------------------------------------------------------- #
class Toast(ctk.CTkToplevel):
    def __init__(self, master, message, kind="info", duration=3000):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        colors = {
            "info": (PANEL, BLUE, "ℹ"),
            "success": (PANEL, MOSS, "✓"),
            "error": (PANEL, DANGER, "✕"),
            "warning": (PANEL, AMBER, "⚠"),
        }
        bg, accent, icon = colors.get(kind, colors["info"])
        frame = ctk.CTkFrame(self, fg_color=bg, border_width=2, border_color=accent,
                             corner_radius=12)
        frame.pack(fill="both", expand=True)
        ctk.CTkLabel(frame, text=icon, font=(FONT, 18, "bold"),
                     text_color=accent).pack(side="left", padx=(16, 8), pady=14)
        ctk.CTkLabel(frame, text=message, font=(FONT, 13), text_color=TEXT,
                     wraplength=340, justify="left").pack(side="left", padx=(0, 20), pady=14)
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"+{sw - w - 40}+{sh - h - 80}")
        self.after(duration, self.destroy)


# --------------------------------------------------------------------------- #
#  Splash screen
# --------------------------------------------------------------------------- #
class SplashScreen(ctk.CTkToplevel):
    STEPS = [
        (0.12, "Iniciando AstroLauncher...", 450),
        (0.32, "Cargando configuración...", 400),
        (0.52, "Preparando la interfaz...", 400),
        (0.72, "Comprobando versiones de Minecraft...", 550),
        (0.88, "Cargando tu cuenta...", 400),
        (1.00, "¡Todo listo!", 600),
    ]

    def __init__(self, master, on_done):
        super().__init__(master)
        self.on_done = on_done
        self.overrideredirect(True)
        self.attributes("-topmost", True)

        w, h = 600, 430
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

        border = ctk.CTkFrame(self, fg_color=ACCENT, corner_radius=18)
        border.pack(fill="both", expand=True, padx=2, pady=2)

        outer = ctk.CTkFrame(border, fg_color=PANEL, corner_radius=16)
        outer.pack(fill="both", expand=True, padx=2, pady=2)

        content = ctk.CTkFrame(outer, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=32, pady=28)

        ctk.CTkLabel(content, text=LOGO_ASCII, font=("DejaVu Sans Mono", 5),
                     text_color=ACCENT, justify="left").pack(pady=(8, 4))

        w_label(content, f"v{APP_VERSION}  ·  Minecraft Launcher", 10, color=MUTED).pack()

        ctk.CTkFrame(content, height=20, fg_color="transparent").pack()

        self.progress = ctk.CTkProgressBar(content, height=10, corner_radius=5,
                                            fg_color=RAISED, progress_color=ACCENT)
        self.progress.pack(fill="x", pady=(10, 14))
        self.progress.set(0)

        self.status = w_label(content, "Preparando...", 12, color=MUTED)
        self.status.pack()

        w_label(content, "No cierres esta ventana", 10, color=DIM).pack(
            side="bottom", pady=(10, 0))

        self.step_idx = 0
        self.after(250, self._next_step)

    def _next_step(self):
        if self.step_idx >= len(self.STEPS):
            self.after(150, self._finish)
            return
        target, text, delay = self.STEPS[self.step_idx]
        self.step_idx += 1
        self.status.configure(text=text)
        self._smooth_to(target, delay)

    def _smooth_to(self, target, total_ms):
        start = self.progress.get()
        steps = 18
        step_ms = max(10, total_ms // steps)
        delta = (target - start) / steps

        def tick(i):
            if i > steps:
                self.after(30, self._next_step)
                return
            self.progress.set(start + delta * i)
            self.after(step_ms, lambda: tick(i + 1))

        tick(0)

    def _finish(self):
        try:
            self.on_done()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
#  Selector de versiones (modal)
# --------------------------------------------------------------------------- #
class VersionPicker(ctk.CTkToplevel):
    TYPE_COLORS = {
        "release": (ACCENT, "Release", ACCENT_TXT),
        "snapshot": (AMBER, "Snapshot", "#221800"),
        "old_beta": (PURPLE, "Beta", "#ffffff"),
        "old_alpha": (DANGER, "Alpha", "#ffffff"),
    }

    def __init__(self, master, versions_meta, installed_ids, current, on_select):
        super().__init__(master)
        self.title("Seleccionar versión")
        self.configure(fg_color=BG)
        self.transient(master)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.destroy())

        self.versions_meta = versions_meta
        self.installed_ids = installed_ids
        self.current = current
        self.on_select = on_select
        self.filter = "Todas"
        self.search_text = ""

        w, h = 780, 720
        master.update_idletasks()
        mx = master.winfo_rootx()
        my = master.winfo_rooty()
        mw = master.winfo_width()
        mh = master.winfo_height()
        x = mx + (mw - w) // 2
        y = my + (mh - h) // 2
        if y < 0:
            y = 40
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(680, 560)

        self._build()
        self._refresh_list()

    def _build(self):
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=28, pady=(24, 12))
        hcol = ctk.CTkFrame(head, fg_color="transparent")
        hcol.pack(side="left")
        w_label(hcol, "Seleccionar versión", 24, True).pack(anchor="w")
        w_label(hcol, "Elige la versión de Minecraft que quieres usar",
                12, color=MUTED).pack(anchor="w", pady=(2, 0))
        close_btn = ctk.CTkButton(head, text="✕", width=40, height=40, corner_radius=10,
                                   fg_color=RAISED, hover_color=DANGER, text_color=TEXT,
                                   font=(FONT, 16, "bold"), command=self.destroy)
        close_btn.pack(side="right")

        search_wrap = ctk.CTkFrame(self, fg_color="transparent")
        search_wrap.pack(fill="x", padx=28, pady=(0, 10))
        self.search = w_entry(search_wrap, width=1000,
                              placeholder_text="🔍  Busca una versión (1.21, 1.20.4, 1.8...)")
        self.search.pack(fill="x")
        self.search.bind("<KeyRelease>", self._on_search)

        filt_frame = ctk.CTkFrame(self, fg_color="transparent")
        filt_frame.pack(fill="x", padx=28, pady=(0, 8))
        self.seg = w_segmented(
            filt_frame,
            ["Todas", "Release", "Snapshot", "Antiguas", "Instaladas"],
            self._on_filter)
        self.seg.pack(anchor="w")
        self.seg.set("Todas")

        info = ctk.CTkFrame(self, fg_color="transparent")
        info.pack(fill="x", padx=28, pady=(0, 8))
        self.count_lbl = w_label(info, "", 12, color=MUTED)
        self.count_lbl.pack(side="left")
        self.current_lbl = w_label(info, f"Actual: {self.current or '—'}",
                                    12, True, ACCENT)
        self.current_lbl.pack(side="right")

        self.list_frame = ctk.CTkScrollableFrame(
            self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=14)
        self.list_frame.pack(fill="both", expand=True, padx=28, pady=(0, 24))

    def _on_search(self, event=None):
        self.search_text = self.search.get().strip().lower()
        self._refresh_list()

    def _on_filter(self, value):
        self.filter = value
        self._refresh_list()

    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        reset_scroll(self.list_frame)
        self.after(20, lambda: reset_scroll(self.list_frame))

        filtered = []
        for v in self.versions_meta:
            vid = v["id"]
            vtype = v.get("type", "release")
            if self.filter == "Release" and vtype != "release":
                continue
            if self.filter == "Snapshot" and vtype != "snapshot":
                continue
            if self.filter == "Antiguas" and vtype not in ("old_beta", "old_alpha"):
                continue
            if self.filter == "Instaladas" and vid not in self.installed_ids:
                continue
            if self.search_text and self.search_text not in vid.lower():
                continue
            filtered.append(v)

        self.count_lbl.configure(text=f"{len(filtered)} versiones disponibles")

        if not filtered:
            w_label(self.list_frame, "No hay versiones que coincidan con tu búsqueda.",
                    13, color=MUTED).pack(anchor="w", padx=14, pady=16)
            return

        def sort_key(v):
            t = v.get("type", "release")
            order = {"release": 0, "snapshot": 1, "old_beta": 2, "old_alpha": 3}
            return (order.get(t, 9), v.get("releaseTime", ""))
        filtered.sort(key=sort_key)
        filtered.reverse()
        filtered.sort(key=lambda v: {"release": 0, "snapshot": 1,
                                       "old_beta": 2, "old_alpha": 3}.get(
            v.get("type", "release"), 9))

        for v in filtered[:300]:
            self._add_version_card(v)

    def _add_version_card(self, v):
        vid = v["id"]
        vtype = v.get("type", "release")
        installed = vid in self.installed_ids
        is_current = vid == self.current

        row = ctk.CTkFrame(
            self.list_frame,
            fg_color=RAISED,
            corner_radius=10,
            border_width=2 if is_current else 1,
            border_color=ACCENT if is_current else BORDER)
        row.pack(fill="x", pady=3, padx=4)

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=16, pady=12)

        top = ctk.CTkFrame(left, fg_color="transparent")
        top.pack(anchor="w")

        w_label(top, vid, 16, True).pack(side="left")

        color, label, tcol = self.TYPE_COLORS.get(vtype, (MUTED, vtype, "#ffffff"))
        ctk.CTkLabel(top, text=label, font=(FONT, 10, "bold"), fg_color=color,
                     text_color=tcol, corner_radius=6, padx=8, pady=2).pack(
            side="left", padx=(10, 4))

        if installed:
            ctk.CTkLabel(top, text="✓ Instalada", font=(FONT, 10, "bold"),
                         fg_color=MOSS, text_color="#04240f", corner_radius=6,
                         padx=8, pady=2).pack(side="left", padx=4)

        if is_current:
            ctk.CTkLabel(top, text="● En uso", font=(FONT, 10, "bold"),
                         fg_color=BLUE, text_color="#ffffff", corner_radius=6,
                         padx=8, pady=2).pack(side="left", padx=4)

        date_str = fmt_version_date(v.get("releaseTime", ""))
        if date_str:
            w_label(left, f"Lanzada el {date_str}", 11, color=MUTED).pack(
                anchor="w", pady=(4, 0))

        if is_current:
            w_button(row, "Seleccionada", None, "ghost", width=120, height=36).pack(
                side="right", padx=16)
        else:
            w_button(row, "Seleccionar",
                     lambda i=vid: self._select(i), "main", width=120, height=36).pack(
                side="right", padx=16)

    def _select(self, vid):
        try:
            self.on_select(vid)
        finally:
            self.destroy()


# --------------------------------------------------------------------------- #
#  Aplicación principal
# --------------------------------------------------------------------------- #
class Launcher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.withdraw()

        self.cfg = load_config()
        ctk.set_appearance_mode("light" if self.cfg["theme"] == "light" else "dark")
        self.busy = False
        self.proc = None
        self.avatar_img = None
        self.skin_img = None
        self.skin_path = None
        self.profile_menus = []
        self.inst_type = "Mods"
        self.find_type = "Mods"
        self.ping_cache = {}
        self._thumbs = []
        self.on_show = {}
        self.compact_mode = self.cfg.get("compact_mode", False)
        self._version_meta = []
        self._installed_ids = set()
        self._splash = None
        self._online_thumbs = []
        self._online_row = 0
        self._online_col = 0
        self._online_cols = 5
        self._cape_images = []
        self._redraw_job = None
        self._pending_filter = "Todos"
        self._find_loaded = False   # featured mods cargados

        self.title(APP_NAME)
        self.geometry("1240x820")
        self.minsize(1060, 700)
        self.configure(fg_color=BG)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.bind("<Control-p>", lambda e: self.show("play"))
        self.bind("<Control-s>", lambda e: self.show("servers"))
        self.bind("<Control-v>", lambda e: self.show("versions"))
        self.bind("<Control-comma>", lambda e: self.show("settings"))
        self.bind("<F5>", lambda e: self.refresh_versions())

        self._build_sidebar()
        self.container = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.container.grid(row=0, column=1, sticky="nsew")
        self.container.grid_columnconfigure(0, weight=1)
        self.container.grid_rowconfigure(0, weight=1)

        self.pages = {
            "play": self._build_play(),
            "versions": self._build_versions(),
            "profiles": self._build_profiles(),
            "content": self._build_content(),
            "worlds": self._build_worlds(),
            "servers": self._build_servers(),
            "shots": self._build_shots(),
            "skins": self._build_skins(),
            "account": self._build_account(),
            "settings": self._build_settings(),
        }
        self.on_show = {
            "content": self.refresh_installed,
            "worlds": self.refresh_worlds,
            "servers": self.refresh_servers,
            "shots": self.refresh_shots,
            "versions": self.refresh_versions_page,
        }

        self.show("play")
        self.refresh_account_ui()
        self.refresh_versions()
        self.sync_profile_ui()

        self.after(80, self._show_splash)

    # --------------------------------------------------------- splash ------
    def _show_splash(self):
        self._splash = SplashScreen(self, self._splash_done)

    def _splash_done(self):
        try:
            if self._splash is not None:
                self._splash.destroy()
                self._splash = None
        except Exception:
            pass
        self.deiconify()
        self.lift()
        self.focus_force()

    # --------------------------------------------------------- accesores ---
    @property
    def prof(self) -> dict:
        return self.cfg["profiles"][self.cfg["selected_profile"]]

    @property
    def root(self) -> Path:
        return Path(self.cfg["root_dir"])

    def inst_dir(self, name=None) -> Path:
        return self.root / "instances" / (name or self.cfg["selected_profile"])

    def save(self):
        save_config(self.cfg)

    def ui(self, fn, *args, **kwargs):
        try:
            self.after(0, lambda: fn(*args, **kwargs))
        except Exception:
            pass

    def toast(self, message, kind="info"):
        self.ui(Toast, self, message, kind)

    def report_callback_exception(self, exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            with open(ERROR_LOG, "a") as f:
                f.write(f"--- {datetime.datetime.now()} ---\n{text}\n")
            self.log(text)
        except Exception:
            pass
        try:
            messagebox.showerror(
                APP_NAME,
                f"Error inesperado:\n{val}\n\n(Detalles en {ERROR_LOG})\n\n"
                f"¿Necesitas ayuda? Únete a nuestro Discord:\n{DISCORD_URL}"
            )
        except Exception:
            pass

    def run_bg(self, work, error_prefix="Error"):
        def target():
            try:
                work()
            except Exception as exc:
                self.ui(self.set_status, f"{error_prefix}: {exc}")
                self.ui(self.log, f"{error_prefix}: {exc}")
                self.ui(self.toast, f"{error_prefix}: {exc}", "error")
        threading.Thread(target=target, daemon=True).start()

    # --------------------------------------------------------- estructura --
    def _page(self, scroll=False):
        holder = ctk.CTkFrame(self.container, fg_color=BG, corner_radius=0)
        holder.grid(row=0, column=0, sticky="nsew")
        if scroll:
            inner = ctk.CTkScrollableFrame(holder, fg_color=BG, corner_radius=0)
            inner.pack(fill="both", expand=True)
            inner.grid_columnconfigure(0, weight=1)
            return holder, inner
        holder.grid_columnconfigure(0, weight=1)
        return holder, holder

    def _title(self, page, title, subtitle, pad=40):
        w_label(page, title, 30, True).grid(row=0, column=0, sticky="w", padx=pad,
                                            pady=(30, 2))
        if subtitle:
            w_label(page, subtitle, 13, color=MUTED).grid(row=1, column=0, sticky="w",
                                                          padx=pad)

    def _build_sidebar(self):
        bar = ctk.CTkFrame(self, width=250, fg_color=PANEL, corner_radius=0)
        bar.grid(row=0, column=0, sticky="nsw")
        bar.grid_propagate(False)

        logo_frame = ctk.CTkFrame(bar, fg_color="transparent")
        logo_frame.pack(fill="x", padx=12, pady=(18, 4))
        ctk.CTkLabel(logo_frame, text=LOGO_ASCII, font=("DejaVu Sans Mono", 5),
                     text_color=ACCENT, justify="left").pack(anchor="w")
        w_label(bar, f"v{APP_VERSION}  ·  Minecraft Launcher", 10, color=MUTED).pack(
            anchor="w", padx=20, pady=(0, 16))

        self.nav = {}
        items = (
            ("play",     "▶", "Jugar"),
            ("versions", "⧉", "Versiones"),
            ("profiles", "☰", "Perfiles"),
            ("content",  "◈", "Contenido"),
            ("worlds",   "⌂", "Mundos"),
            ("servers",  "☁", "Servidores"),
            ("shots",    "▣", "Capturas"),
            ("skins",    "☻", "Skins"),
            ("account",  "◉", "Cuenta"),
            ("settings", "⚙", "Ajustes"),
        )
        for key, icon, label in items:
            b = ctk.CTkButton(
                bar, text=f"  {icon}   {label}", anchor="w", height=42, corner_radius=10,
                fg_color="transparent", hover_color=RAISED, text_color=TEXT,
                font=(FONT, 14), command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=14, pady=2)
            self.nav[key] = b

        self._build_sidebar_account(bar)

    def _build_sidebar_account(self, bar):
        wrap = ctk.CTkFrame(bar, fg_color=RAISED, corner_radius=12)
        wrap.pack(side="bottom", fill="x", padx=14, pady=14)
        inner = ctk.CTkFrame(wrap, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=12)
        self.side_avatar = ctk.CTkLabel(inner, text="", width=40, height=40,
                                        fg_color=PANEL, corner_radius=8)
        self.side_avatar.pack(side="left")
        col = ctk.CTkFrame(inner, fg_color="transparent")
        col.pack(side="left", padx=10, fill="x", expand=True)
        self.side_name = w_label(col, "Steve", 13, True, anchor="w")
        self.side_name.pack(anchor="w")
        self.side_mode = w_label(col, "No premium", 11, color=MUTED, anchor="w")
        self.side_mode.pack(anchor="w")
        gear = ctk.CTkButton(inner, text="⚙", width=32, height=32, corner_radius=8,
                             fg_color="transparent", hover_color=BORDER, text_color=MUTED,
                             font=(FONT, 16), command=lambda: self.show("account"))
        gear.pack(side="right")

        discord_btn = ctk.CTkButton(
            bar, text="💬  Discord Soporte", anchor="center", height=36, corner_radius=10,
            fg_color="#5865F2", hover_color="#4752C4", text_color="#ffffff",
            font=(FONT, 13, "bold"), command=lambda: webbrowser.open(DISCORD_URL))
        discord_btn.pack(side="bottom", fill="x", padx=14, pady=(0, 6))

    def show(self, name: str):
        self.pages[name].tkraise()
        for key, btn in self.nav.items():
            if key == name:
                btn.configure(fg_color=RAISED, text_color=ACCENT)
            else:
                btn.configure(fg_color="transparent", text_color=TEXT)
        hook = self.on_show.get(name)
        if hook:
            hook()
        # Cargar mods destacados la primera vez que se abre Contenido
        if name == "content" and not self._find_loaded:
            self._find_loaded = True
            self._load_featured()

    # ======================================================== PÁGINA JUGAR ==
    def _build_play(self):
        holder, page = self._page()
        page.grid_rowconfigure(6, weight=1)

        hero = ctk.CTkFrame(page, fg_color=RAISED, corner_radius=18,
                            border_width=1, border_color=BORDER, height=190)
        hero.grid(row=0, column=0, sticky="ew", padx=40, pady=(28, 14))
        hero.grid_propagate(False)
        hero.grid_columnconfigure(0, weight=1)

        hero_inner = ctk.CTkFrame(hero, fg_color="transparent")
        hero_inner.place(relx=0.04, rely=0.5, anchor="w")
        w_label(hero_inner, "LISTO PARA JUGAR", 11, True, ACCENT).pack(anchor="w")
        self.hero_title = w_label(hero_inner, "Minecraft", 34, True)
        self.hero_title.pack(anchor="w", pady=(4, 2))
        self.hero_sub = w_label(hero_inner, "Sin versión seleccionada", 13, color=MUTED)
        self.hero_sub.pack(anchor="w")

        hero_user = ctk.CTkFrame(hero, fg_color="transparent")
        hero_user.place(relx=0.96, rely=0.5, anchor="e")
        self.avatar_lbl = ctk.CTkLabel(hero_user, text="", width=88, height=88,
                                       fg_color=PANEL, corner_radius=14)
        self.avatar_lbl.pack(side="left")
        uinfo = ctk.CTkFrame(hero_user, fg_color="transparent")
        uinfo.pack(side="left", padx=16)
        self.name_lbl = w_label(uinfo, "Steve", 22, True, anchor="w")
        self.name_lbl.pack(anchor="w")
        self.badge_lbl = ctk.CTkLabel(uinfo, text="", font=(FONT, 11, "bold"),
                                      corner_radius=8, padx=10, pady=3,
                                      text_color=ACCENT_TXT)
        self.badge_lbl.pack(anchor="w", pady=(6, 0))

        card = w_card(page)
        card.grid(row=1, column=0, sticky="ew", padx=40, pady=6)
        sel = ctk.CTkFrame(card, fg_color="transparent")
        sel.pack(fill="x", padx=24, pady=20)

        col = ctk.CTkFrame(sel, fg_color="transparent")
        col.pack(side="left")
        w_label(col, "Perfil", 11, True, MUTED).pack(anchor="w")
        m = w_menu(col, [""], self.on_profile_select, 220)
        m.pack(pady=(6, 0))
        self.profile_menus.append(m)

        col = ctk.CTkFrame(sel, fg_color="transparent")
        col.pack(side="left", padx=22)
        w_label(col, "Versión", 11, True, MUTED).pack(anchor="w")
        self.version_btn = ctk.CTkButton(
            col, text="Cargando...  ▾", command=self.open_version_picker,
            fg_color=RAISED, hover_color=BORDER, text_color=TEXT, font=(FONT, 14),
            anchor="w", width=200, height=38, corner_radius=10)
        self.version_btn.pack(pady=(6, 0))

        col = ctk.CTkFrame(sel, fg_color="transparent")
        col.pack(side="left")
        w_label(col, "Loader", 11, True, MUTED).pack(anchor="w")
        self.loader_seg = w_segmented(col, ["Vanilla", "Fabric", "Forge"],
                                      self._on_loader_change)
        self.loader_seg.pack(pady=(6, 0))

        prog = ctk.CTkFrame(page, fg_color="transparent")
        prog.grid(row=2, column=0, sticky="ew", padx=40, pady=(14, 6))
        prog.grid_columnconfigure(0, weight=1)
        self.status_lbl = w_label(prog, "Listo para jugar", 12, color=MUTED, anchor="w")
        self.status_lbl.grid(row=0, column=0, sticky="ew")
        self.progress = ctk.CTkProgressBar(prog, height=6, corner_radius=3, fg_color=RAISED,
                                           progress_color=ACCENT)
        self.progress.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.progress.set(0)

        self.play_btn = ctk.CTkButton(
            page, text="JUGAR", command=self.on_play,
            fg_color=ACCENT, hover_color=ACCENT_HOV, text_color=ACCENT_TXT,
            font=(FONT, 26, "bold"), height=72, corner_radius=16)
        self.play_btn.grid(row=3, column=0, sticky="ew", padx=40, pady=(6, 10))

        row = ctk.CTkFrame(page, fg_color="transparent")
        row.grid(row=4, column=0, sticky="ew", padx=40)
        w_button(row, "Solo descargar", lambda: self.start_task("install"),
                 width=140, height=34).pack(side="left")
        w_button(row, "Reparar archivos", lambda: self.start_task("repair"),
                 width=150, height=34).pack(side="left", padx=8)
        self.stop_btn = w_button(row, "Detener juego", self.stop_game, "danger",
                                 width=130, height=34)
        self.stop_btn.pack(side="left")
        self.stop_btn.configure(state="disabled")
        w_button(row, "Carpeta del perfil", self.open_instance_dir,
                 width=150, height=34).pack(side="right")

        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=5, column=0, sticky="ew", padx=40, pady=(18, 0))
        w_label(bar, "Consola", 13, True).pack(side="left")
        for text, cmd in (("Último log", self.open_latest_log), ("Guardar", self.log_save),
                          ("Copiar", self.log_copy), ("Limpiar", self.log_clear)):
            w_button(bar, text, cmd, width=90, height=28).pack(side="right", padx=(6, 0))

        self.log_box = ctk.CTkTextbox(page, fg_color=CARD, text_color=MUTED, border_width=1,
                                      border_color=BORDER, corner_radius=12,
                                      font=("DejaVu Sans Mono", 11))
        self.log_box.grid(row=6, column=0, sticky="nsew", padx=40, pady=(8, 28))
        self.log_box.configure(state="disabled")
        return holder

    def log(self, text):
        try:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", text if text.endswith("\n") else text + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        except Exception:
            pass

    def log_clear(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def log_copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.log_box.get("1.0", "end"))
        self.set_status("Consola copiada al portapapeles")

    def log_save(self):
        f = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="astro-log.txt")
        if f:
            Path(f).write_text(self.log_box.get("1.0", "end"))
            self.set_status(f"Log guardado en {f}")

    def open_latest_log(self):
        for p in (self.inst_dir() / "logs" / "latest.log",):
            if p.exists():
                open_path(p)
                return
        messagebox.showinfo(APP_NAME, "Todavía no hay un log de este perfil.")

    def set_status(self, text):
        try:
            self.status_lbl.configure(text=text)
        except Exception:
            pass

    def set_progress(self, frac):
        try:
            self.progress.set(max(0.0, min(1.0, frac)))
        except Exception:
            pass

    # ------------------------------------------------- selector de versión -
    def open_version_picker(self):
        if not self._version_meta:
            self.toast("Cargando versiones, espera unos segundos...", "info")
            self.refresh_versions()
            return
        VersionPicker(self, self._version_meta, self._installed_ids,
                      self.prof["version"], self._on_version_pick)

    def _on_version_pick(self, vid):
        self.prof["version"] = vid
        self.prof["loader_version"] = ""
        self.save()
        self.sync_profile_ui()
        self.toast(f"Versión seleccionada: {vid}", "success")

    def _on_version_change(self, value):
        self.prof["version"] = value
        self.prof["loader_version"] = ""
        self.save()
        self.sync_profile_ui()

    def _update_version_btn(self):
        v = self.prof["version"] or "—"
        self.version_btn.configure(text=f"{v}   ▾")

    # ==================================================== PÁGINA VERSIONES ==
    def _build_versions(self):
        holder, page = self._page()
        page.grid_rowconfigure(3, weight=1)
        self._title(page, "Versiones descargadas",
                    "Todas las versiones de Minecraft instaladas en tu carpeta de datos.")

        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=40, pady=(16, 8))
        w_button(bar, "Actualizar", self.refresh_versions_page, width=110).pack(side="left")
        w_button(bar, "Añadir versión...", self.open_version_picker, "main",
                 width=150).pack(side="left", padx=8)
        self.ver_count_lbl = w_label(bar, "", 12, color=MUTED)
        self.ver_count_lbl.pack(side="left", padx=16)
        self.ver_compact_sw = w_switch(bar, "Modo compacto",
                                       command=self._toggle_compact)
        self.ver_compact_sw.pack(side="right")
        if self.compact_mode:
            self.ver_compact_sw.select()

        self.versions_list = ctk.CTkScrollableFrame(page, fg_color=CARD, border_width=1,
                                                    border_color=BORDER, corner_radius=16)
        self.versions_list.grid(row=3, column=0, sticky="nsew", padx=40, pady=(0, 20))
        return holder

    def _toggle_compact(self):
        self.compact_mode = bool(self.ver_compact_sw.get())
        self.cfg["compact_mode"] = self.compact_mode
        self.save()
        self.refresh_versions_page()

    def refresh_versions_page(self):
        if not hasattr(self, "versions_list"):
            return
        for w in self.versions_list.winfo_children():
            w.destroy()
        self.ver_count_lbl.configure(text="Cargando...")

        def work():
            try:
                installed = mll.utils.get_installed_versions(str(self.root))
            except Exception:
                installed = []
            self.ui(self._show_versions, installed)

        threading.Thread(target=work, daemon=True).start()

    def _show_versions(self, installed):
        lst = self.versions_list
        for w in lst.winfo_children():
            w.destroy()
        reset_scroll(lst)
        self.after(20, lambda: reset_scroll(lst))
        if not installed:
            w_label(lst, "No hay versiones descargadas todavía.\n"
                         "Pulsa «Añadir versión...» o ve a Jugar y usa «Solo descargar».",
                    13, color=MUTED, justify="left").pack(anchor="w", padx=14, pady=14)
            self.ver_count_lbl.configure(text="0 versiones")
            return

        vanilla, fabric, forge, otros = [], [], [], []
        for v in installed:
            vid = v["id"]
            if vid.startswith("fabric-loader"):
                fabric.append(v)
            elif "forge" in vid.lower():
                forge.append(v)
            elif re.match(r"^1\.\d+(\.\d+)?$", vid):
                vanilla.append(v)
            else:
                otros.append(v)

        self.ver_count_lbl.configure(
            text=f"{len(installed)} versiones  ·  {len(vanilla)} vanilla  ·  "
                 f"{len(fabric)} Fabric  ·  {len(forge)} Forge  ·  {len(otros)} otras")

        sections = [
            ("Vanilla", vanilla, ACCENT),
            ("Fabric", fabric, BLUE),
            ("Forge", forge, AMBER),
            ("Otras", otros, MUTED),
        ]
        for title, items, color in sections:
            if not items:
                continue
            w_label(lst, f"{title}  ({len(items)})", 15, True, color).pack(
                anchor="w", padx=14, pady=(14, 4))
            for v in sorted(items, key=lambda x: x["id"], reverse=True):
                self._version_row(lst, v, color)

    def _version_row(self, parent, v, color):
        vid = v["id"]
        vdir = self.root / "versions" / vid
        size = dir_size(vdir) if vdir.exists() else 0

        if self.compact_mode:
            row = ctk.CTkFrame(parent, fg_color=RAISED, corner_radius=8, height=40)
            row.pack(fill="x", pady=2, padx=6)
            row.pack_propagate(False)
            ctk.CTkLabel(row, text="●", text_color=color, font=(FONT, 14)).pack(
                side="left", padx=(12, 8))
            w_label(row, vid, 13, True).pack(side="left")
            w_label(row, fmt_size(size), 11, color=MUTED).pack(side="left", padx=12)
            w_button(row, "Jugar", lambda i=vid: self._play_version(i), "main",
                     width=70, height=26).pack(side="right", padx=8)
            return

        row = ctk.CTkFrame(parent, fg_color=RAISED, corner_radius=10)
        row.pack(fill="x", pady=3, padx=6)
        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", padx=14, pady=10)
        w_label(left, vid, 14, True).pack(anchor="w")
        w_label(left, f"{fmt_size(size)}  ·  {v.get('type', 'release')}",
                12, color=MUTED).pack(anchor="w")
        w_button(row, "Borrar", lambda i=vid: self._delete_version(i), "danger",
                 width=70, height=30).pack(side="right", padx=(4, 12))
        w_button(row, "Abrir carpeta", lambda i=vid: self._open_version_dir(i),
                 width=110, height=30).pack(side="right", padx=4)
        w_button(row, "Jugar", lambda i=vid: self._play_version(i), "main",
                 width=90, height=30).pack(side="right", padx=4)

    def _play_version(self, vid):
        self.prof["version"] = vid
        self.save()
        self.sync_profile_ui()
        self.show("play")
        self.toast(f"Versión {vid} seleccionada. Pulsa JUGAR.", "info")

    def _open_version_dir(self, vid):
        d = self.root / "versions" / vid
        if d.exists():
            open_path(d)

    def _delete_version(self, vid):
        if not messagebox.askyesno(APP_NAME, f"¿Borrar la versión «{vid}»?\n"
                                             "Se eliminarán sus archivos descargados."):
            return
        d = self.root / "versions" / vid
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
        self.toast(f"Versión {vid} borrada", "success")
        self.refresh_versions_page()
        self.refresh_versions()

    # ===================================================== PÁGINA PERFILES ==
    def _build_profiles(self):
        holder, page = self._page(scroll=True)
        self._title(page, "Perfiles", "Cada perfil tiene sus propios mundos, mods y ajustes.",
                    pad=24)

        card = w_card(page)
        card.grid(row=2, column=0, sticky="ew", padx=24, pady=(18, 8))
        w_label(card, "Perfil activo", 11, True, MUTED).pack(anchor="w", padx=24, pady=(22, 6))
        m = w_menu(card, [""], self.on_profile_select, 280)
        m.pack(anchor="w", padx=24)
        self.profile_menus.append(m)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(anchor="w", padx=24, pady=(16, 4))
        w_button(row, "Nuevo", self.profile_new, "main", width=100).pack(side="left")
        w_button(row, "Duplicar", self.profile_duplicate, width=100).pack(side="left", padx=6)
        w_button(row, "Renombrar", self.profile_rename, width=110).pack(side="left")
        w_button(row, "Eliminar", self.profile_delete, "danger", width=100).pack(side="left",
                                                                                padx=6)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(anchor="w", padx=24, pady=(4, 22))
        w_button(row, "Exportar (.zip)", self.profile_export, width=140).pack(side="left")
        w_button(row, "Importar (.zip)", self.profile_import, width=140).pack(side="left",
                                                                              padx=6)
        w_button(row, "Abrir carpeta", self.open_instance_dir, width=130).pack(side="left")

        card = w_card(page)
        card.grid(row=3, column=0, sticky="ew", padx=24, pady=8)
        self.prof_info = w_label(card, "", 13, color=MUTED, justify="left")
        self.prof_info.pack(anchor="w", padx=24, pady=(22, 6))
        self.ram_lbl = w_label(card, "", 14, True)
        self.ram_lbl.pack(anchor="w", padx=24, pady=(10, 4))
        max_ram = max(2, total_ram_gb() - 1)
        self.ram_slider = ctk.CTkSlider(
            card, from_=1, to=max_ram, number_of_steps=max(1, max_ram - 1), width=420,
            progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOV,
            fg_color=RAISED, command=lambda v: self.ram_lbl.configure(
                text=f"Memoria RAM del perfil: {int(round(v))} GB"))
        self.ram_slider.pack(anchor="w", padx=24)

        w_label(card, "Preset de rendimiento (JVM)", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(18, 6))
        self.preset_menu = w_menu(card, list(JVM_PRESETS), None, 300)
        self.preset_menu.pack(anchor="w", padx=24)
        w_label(card, "Argumentos JVM extra", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(18, 6))
        self.jvm_entry = w_entry(card, 560, placeholder_text="-Dalgo=valor")
        self.jvm_entry.pack(anchor="w", padx=24)

        w_label(card, "Ventana del juego (0 = automático)", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(18, 6))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(anchor="w", padx=24)
        self.width_entry = w_entry(row, 100, placeholder_text="Ancho")
        self.width_entry.pack(side="left")
        w_label(row, "×", 14, color=MUTED).pack(side="left", padx=10)
        self.height_entry = w_entry(row, 100, placeholder_text="Alto")
        self.height_entry.pack(side="left")
        self.full_sw = w_switch(row, "Pantalla completa")
        self.full_sw.pack(side="left", padx=26)

        w_label(card, "Argumentos extra del juego", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(18, 6))
        self.gargs_entry = w_entry(card, 560, placeholder_text="--demo")
        self.gargs_entry.pack(anchor="w", padx=24)
        w_button(card, "Guardar perfil", self.profile_save, "main", width=180).pack(
            anchor="w", padx=24, pady=24)
        return holder

    def sync_profile_ui(self):
        names = list(self.cfg["profiles"])
        sel = self.cfg["selected_profile"]
        for m in self.profile_menus:
            m.configure(values=names)
            m.set(sel)
        p = self.prof
        self.loader_seg.set(p["loader"])
        self._update_version_btn()
        self.ram_slider.set(min(p["ram_gb"], self.ram_slider.cget("to")))
        self.ram_lbl.configure(text=f"Memoria RAM del perfil: {int(p['ram_gb'])} GB")
        self.preset_menu.set(p["jvm_preset"] if p["jvm_preset"] in JVM_PRESETS else "Ninguno")
        for entry, value in ((self.jvm_entry, p["jvm_args"]), (self.gargs_entry, p["game_args"]),
                             (self.width_entry, p["width"] or ""),
                             (self.height_entry, p["height"] or "")):
            entry.delete(0, "end")
            entry.insert(0, str(value))
        if p["fullscreen"]:
            self.full_sw.select()
        else:
            self.full_sw.deselect()
        last = p["last_played"] or "nunca"
        self.prof_info.configure(
            text=f"Versión: {p['version'] or '-'}   ·   Loader: {p['loader']}   ·   "
                 f"Tiempo jugado: {fmt_time(p['playtime_s'])}   ·   Última vez: {last}")
        self.hero_title.configure(text=sel)
        loader_txt = p["loader"] if p["loader"] == "Vanilla" else \
            f"{p['loader']} {p['loader_version'] or ''}".strip()
        ver_txt = p["version"] or "sin versión"
        self.hero_sub.configure(text=f"{ver_txt}   ·   {loader_txt}")
        self.content_info.configure(
            text=f"Perfil: {sel}   ·   Versión: {p['version'] or '-'}   ·   "
                 f"Loader: {p['loader']}")
        self.refresh_installed()

    def on_profile_select(self, name):
        self.cfg["selected_profile"] = name
        self.save()
        self.sync_profile_ui()

    def _on_loader_change(self, value):
        self.prof["loader"] = value
        self.prof["loader_version"] = ""
        self.save()
        self.sync_profile_ui()
        # Refrescar featured mods al cambiar loader
        if hasattr(self, "_find_loaded") and self._find_loaded:
            self._load_featured()

    def _ask_profile_name(self, title, default=""):
        dialog = ctk.CTkInputDialog(title=title, text="Nombre del perfil:")
        name = (dialog.get_input() or "").strip() or default
        if not name:
            return None
        if not re.fullmatch(r"[\w .\-]{1,32}", name):
            messagebox.showerror(APP_NAME, "Nombre no válido (máx. 32; sin símbolos raros).")
            return None
        if name in self.cfg["profiles"]:
            messagebox.showerror(APP_NAME, "Ya existe un perfil con ese nombre.")
            return None
        return name

    def profile_new(self):
        name = self._ask_profile_name("Nuevo perfil")
        if name:
            self.cfg["profiles"][name] = dict(DEFAULT_PROFILE, version=self.prof["version"])
            self.cfg["selected_profile"] = name
            self.save()
            self.sync_profile_ui()
            self.toast(f"Perfil «{name}» creado", "success")

    def profile_duplicate(self):
        src = self.cfg["selected_profile"]
        name = self._ask_profile_name(f"Duplicar «{src}»")
        if not name:
            return
        self.cfg["profiles"][name] = dict(self.prof, playtime_s=0, last_played="")
        self.cfg["selected_profile"] = name
        self.save()
        self.sync_profile_ui()
        self.set_status(f"Copiando archivos de «{src}»...")

        def work():
            if self.inst_dir(src).exists():
                shutil.copytree(self.inst_dir(src), self.inst_dir(name), dirs_exist_ok=True)
            self.ui(self.set_status, f"Perfil «{name}» creado")
            self.ui(self.toast, f"Perfil «{name}» duplicado", "success")
            self.ui(self.refresh_installed)

        self.run_bg(work, "Error al copiar")

    def profile_rename(self):
        old = self.cfg["selected_profile"]
        new = self._ask_profile_name(f"Renombrar «{old}»")
        if not new:
            return
        if self.inst_dir(old).exists():
            self.inst_dir(old).rename(self.inst_dir(new))
        self.cfg["profiles"] = {(new if k == old else k): v
                                for k, v in self.cfg["profiles"].items()}
        self.cfg["selected_profile"] = new
        self.save()
        self.sync_profile_ui()

    def profile_delete(self):
        name = self.cfg["selected_profile"]
        if len(self.cfg["profiles"]) <= 1:
            messagebox.showinfo(APP_NAME, "Debe existir al menos un perfil.")
            return
        if not messagebox.askyesno(APP_NAME, f"¿Eliminar el perfil «{name}»?"):
            return
        if self.inst_dir(name).exists() and messagebox.askyesno(
                APP_NAME, "¿Borrar también su carpeta (mundos, mods, capturas)?\n"
                          "Esta acción no se puede deshacer."):
            shutil.rmtree(self.inst_dir(name), ignore_errors=True)
        del self.cfg["profiles"][name]
        self.cfg["selected_profile"] = next(iter(self.cfg["profiles"]))
        self.save()
        self.sync_profile_ui()

    def profile_save(self):
        p = self.prof
        p["ram_gb"] = int(round(self.ram_slider.get()))
        p["jvm_preset"] = self.preset_menu.get()
        p["jvm_args"] = self.jvm_entry.get().strip()
        p["game_args"] = self.gargs_entry.get().strip()
        p["fullscreen"] = bool(self.full_sw.get())
        for key, entry in (("width", self.width_entry), ("height", self.height_entry)):
            txt = entry.get().strip()
            p[key] = int(txt) if txt.isdigit() else 0
        self.save()
        self.sync_profile_ui()
        self.set_status("Perfil guardado")
        self.toast("Perfil guardado", "success")

    def open_instance_dir(self):
        d = self.inst_dir()
        d.mkdir(parents=True, exist_ok=True)
        open_path(d)

    def profile_export(self):
        name = self.cfg["selected_profile"]
        include_worlds = messagebox.askyesno(APP_NAME, "¿Incluir los mundos en el archivo?")
        f = filedialog.asksaveasfilename(defaultextension=".zip", initialfile=f"{name}.zip",
                                         filetypes=[("Perfil AstroLauncher", "*.zip")])
        if not f:
            return
        inst = self.inst_dir(name)
        inst.mkdir(parents=True, exist_ok=True)
        (inst / "astrolauncher_profile.json").write_text(json.dumps(self.prof, indent=2))
        exclude = ["logs", "crash-reports", "backups", "screenshots"]
        if not include_worlds:
            exclude.append("saves")
        self.set_status("Exportando perfil...")

        def work():
            zip_dir(inst, Path(f), exclude=tuple(exclude))
            self.ui(self.set_status, f"Perfil exportado: {f}")
            self.ui(self.toast, "Perfil exportado", "success")

        self.run_bg(work, "Error al exportar")

    def profile_import(self):
        f = filedialog.askopenfilename(title="Importar perfil", filetypes=[("Perfil", "*.zip")])
        if not f:
            return
        name = self._ask_profile_name("Nombre del perfil importado", Path(f).stem)
        if not name:
            return
        self.set_status("Importando perfil...")

        def work():
            inst = self.inst_dir(name)
            inst.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(f) as z:
                z.extractall(inst)
            meta = {}
            for marker in ("astrolauncher_profile.json", "pycraft_profile.json"):
                info = inst / marker
                if info.exists():
                    meta = json.loads(info.read_text())
                    break
            prof = dict(DEFAULT_PROFILE)
            prof.update({k: v for k, v in meta.items() if k in DEFAULT_PROFILE})
            prof.update(playtime_s=0, last_played="")
            self.cfg["profiles"][name] = prof
            self.cfg["selected_profile"] = name
            self.save()
            self.ui(self.sync_profile_ui)
            self.ui(self.set_status, f"Perfil «{name}» importado")
            self.ui(self.toast, f"Perfil «{name}» importado", "success")

        self.run_bg(work, "Error al importar")

    # ===================================================== PÁGINA CONTENIDO ==
    def _build_content(self):
        holder, page = self._page()
        page.grid_rowconfigure(2, weight=1)
        self._title(page, "Contenido", "", pad=40)
        self.content_info = w_label(page, "", 13, color=MUTED)
        self.content_info.grid(row=1, column=0, sticky="w", padx=40)

        tabs = ctk.CTkTabview(
            page, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=16,
            segmented_button_fg_color=SEG_OFF, segmented_button_selected_color=SEG_ON,
            segmented_button_selected_hover_color=SEG_ON_HOV,
            segmented_button_unselected_color=SEG_OFF,
            segmented_button_unselected_hover_color=SEG_OFF_HOV, text_color="#ffffff")
        tabs.grid(row=2, column=0, sticky="nsew", padx=40, pady=(14, 6))
        t_inst = tabs.add("Instalado")
        t_find = tabs.add("Explorar Modrinth")

        t_inst.grid_columnconfigure(0, weight=1)
        t_inst.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(t_inst, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(4, 10))
        self.inst_seg = w_segmented(bar, list(CONTENT_TYPES), self._on_inst_type)
        self.inst_seg.pack(side="left")
        self.inst_seg.set("Mods")
        w_button(bar, "Añadir archivo", self.content_add_files, "main", height=34).pack(
            side="left", padx=(12, 6))
        w_button(bar, "Abrir carpeta", self.open_content_dir, height=34).pack(side="left")
        self.update_btn = w_button(bar, "Actualizar mods", self.mods_update, "blue", height=34)
        self.update_btn.pack(side="left", padx=6)
        self.content_list = ctk.CTkScrollableFrame(t_inst, fg_color="transparent")
        self.content_list.grid(row=1, column=0, sticky="nsew")

        t_find.grid_columnconfigure(0, weight=1)
        t_find.grid_rowconfigure(2, weight=1)
        self.find_seg = w_segmented(t_find, list(CONTENT_TYPES) + ["Modpacks"],
                                    self._on_find_type)
        self.find_seg.grid(row=0, column=0, sticky="w", pady=(4, 10))
        self.find_seg.set("Mods")
        bar = ctk.CTkFrame(t_find, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.find_query = w_entry(bar, 380, placeholder_text="Buscar: Sodium, JourneyMap...")
        self.find_query.pack(side="left")
        self.find_query.bind("<Return>", lambda e: self.content_search())
        w_button(bar, "Buscar", self.content_search, "main").pack(side="left", padx=8)
        w_button(bar, "Destacados", self._load_featured, height=38).pack(side="left", padx=4)
        self.find_sort = w_menu(bar, ["Relevancia", "Descargas", "Recientes"],
                                self._on_sort_change, 140)
        self.find_sort.set("Relevancia")
        self.find_sort.pack(side="left", padx=4)
        self.find_results = ctk.CTkScrollableFrame(t_find, fg_color="transparent")
        self.find_results.grid(row=2, column=0, sticky="nsew")

        self.content_status = w_label(page, "", 12, color=MUTED, anchor="w")
        self.content_status.grid(row=3, column=0, sticky="ew", padx=40, pady=(0, 20))
        return holder

    def _on_inst_type(self, value):
        self.inst_type = value
        self.refresh_installed()

    def _on_find_type(self, value):
        self.find_type = value
        self.find_query.configure(placeholder_text=(
            "Buscar un modpack..." if value == "Modpacks"
            else f"Buscar {value.lower()}..."))
        # Al cambiar de pestaña recargar destacados
        self._load_featured()

    def _on_sort_change(self, value):
        # Solo recargamos si hay resultados en pantalla
        if self.find_results.winfo_children():
            if self.find_query.get().strip():
                self.content_search()
            else:
                self._load_featured()

    def content_dir(self, kind=None) -> Path:
        return self.inst_dir() / CONTENT_TYPES[kind or self.inst_type]["dir"]

    def open_content_dir(self):
        d = self.content_dir()
        d.mkdir(parents=True, exist_ok=True)
        open_path(d)

    def refresh_installed(self):
        if not hasattr(self, "content_list"):
            return
        for w in self.content_list.winfo_children():
            w.destroy()
        reset_scroll(self.content_list)
        self.after(20, lambda: reset_scroll(self.content_list))
        ext = CONTENT_TYPES[self.inst_type]["ext"]
        d = self.content_dir()
        files = []
        if d.exists():
            files = sorted((f for f in d.iterdir() if f.name.endswith((ext, ext + ".disabled"))),
                           key=lambda f: f.name.lower())
        if not files:
            w_label(self.content_list,
                    f"Este perfil no tiene {self.inst_type.lower()}. Usa «Añadir archivo» o "
                    "la pestaña «Explorar Modrinth».", 13, color=MUTED, wraplength=640,
                    justify="left").pack(anchor="w", pady=10)
            return
        for f in files:
            enabled = f.name.endswith(ext)
            row = ctk.CTkFrame(self.content_list, fg_color=RAISED, corner_radius=10)
            row.pack(fill="x", pady=3, padx=2)
            sw = ctk.CTkSwitch(row, text="", width=46, progress_color=MOSS,
                               button_color="#ffffff",
                               command=lambda p=f: self.content_toggle(p))
            sw.pack(side="left", padx=(12, 4), pady=8)
            if enabled:
                sw.select()
            w_label(row, f.name.removesuffix(".disabled"), 13,
                    color=TEXT if enabled else MUTED).pack(side="left", padx=6)
            w_label(row, fmt_size(f.stat().st_size), 12, color=MUTED).pack(side="right",
                                                                           padx=(0, 8))
            w_button(row, "Borrar", lambda p=f: self.content_delete(p), "danger", width=70,
                     height=28).pack(side="right", padx=8)

    def content_toggle(self, path: Path):
        new = (path.with_name(path.name.removesuffix(".disabled"))
               if path.name.endswith(".disabled") else path.with_name(path.name + ".disabled"))
        path.rename(new)
        self.refresh_installed()

    def content_delete(self, path: Path):
        if messagebox.askyesno(APP_NAME, f"¿Borrar {path.name.removesuffix('.disabled')}?"):
            path.unlink(missing_ok=True)
            self.refresh_installed()

    def content_add_files(self):
        ext = CONTENT_TYPES[self.inst_type]["ext"]
        files = filedialog.askopenfilenames(title="Elige archivos",
                                            filetypes=[(self.inst_type, f"*{ext}")])
        if files:
            self.content_dir().mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy(f, self.content_dir())
            self.refresh_installed()

    def _mod_loader(self):
        loader = self.prof["loader"].lower()
        return loader if loader in ("fabric", "forge") else None

    def mods_update(self):
        loader, ver = self._mod_loader(), self.prof["version"]
        if self.inst_type != "Mods":
            self.content_status.configure(text="Cambia a la lista «Mods» para actualizar.")
            return
        if not loader:
            self.content_status.configure(text="El perfil usa Vanilla: no hay mods que actualizar.")
            return
        self.content_status.configure(text="Buscando actualizaciones...")

        def work():
            done = update_mods(self.content_dir("Mods"), loader, ver,
                               lambda t: self.ui(self.content_status.configure, text=t))
            text = (f"{len(done)} mod(s) actualizado(s): " + ", ".join(n for _o, n in done)
                    if done else "Todos tus mods están al día.")
            self.ui(self.content_status.configure, text=text)
            self.ui(self.toast, text, "success" if done else "info")
            self.ui(self.refresh_installed)

        self.run_bg(work, "No se pudo actualizar")

    # -------------------------------------------------- explorar Modrinth -
    def _sort_index_for(self, value: str) -> str:
        return {"Relevancia": "relevance", "Descargas": "downloads",
                "Recientes": "newest"}.get(value, "relevance")

    def _load_featured(self):
        """Carga mods/packs populares sin necesidad de buscar."""
        kind = self.find_type
        ver = self.prof["version"]
        loader = self._mod_loader() if kind in CONTENT_TYPES and \
            CONTENT_TYPES[kind]["loader"] else None
        sort_index = self._sort_index_for(self.find_sort.get())

        self.content_status.configure(text="Cargando destacados...")

        def work():
            hits = []
            try:
                hits = _featured_mods(kind, ver, loader)
            except Exception as exc:
                self.ui(self.content_status.configure,
                        text=f"No se pudieron cargar destacados: {exc}")
                return
            self.ui(self._show_results, kind, hits,
                    f"⭐ Destacados en {kind.lower()} — los más populares")

        threading.Thread(target=work, daemon=True).start()

    def content_search(self):
        kind = self.find_type
        query = self.find_query.get().strip()
        ver = self.prof["version"]
        loader = self._mod_loader() if kind in CONTENT_TYPES and \
            CONTENT_TYPES[kind]["loader"] else None

        if kind in CONTENT_TYPES and CONTENT_TYPES[kind]["loader"] and not loader:
            self.content_status.configure(
                text="Para buscar mods, cambia el loader del perfil a Fabric o Forge.")
            return

        if not query:
            # Sin texto → mostrar destacados
            self._load_featured()
            return

        self.content_status.configure(text="Buscando...")
        sort_index = self._sort_index_for(self.find_sort.get())

        def work():
            try:
                # 1er intento: con filtro de versión
                hits = _modrinth_search(query, kind, ver, loader, sort_index, 20,
                                        use_version=True)
                nota = ""
                if not hits:
                    # 2º intento: sin filtro de versión
                    hits = _modrinth_search(query, kind, ver, loader, sort_index, 20,
                                            use_version=False)
                    if hits:
                        nota = (f"  (Ningún resultado exacto para {ver}; "
                                "mostrando resultados para otras versiones)")
                if not hits:
                    # 3er intento: sin loader
                    hits = _modrinth_search(query, kind, ver, None, sort_index, 20,
                                            use_version=False)
                    if hits:
                        nota = "  (Resultados para otros loaders)"
                self.ui(self._show_results, kind, hits,
                        f"{len(hits)} resultados para «{query}»{nota}")
            except Exception as exc:
                self.ui(self.content_status.configure, text=f"Error de búsqueda: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def _show_results(self, kind, hits, status_msg=None):
        for w in self.find_results.winfo_children():
            w.destroy()
        reset_scroll(self.find_results)
        self.after(20, lambda: reset_scroll(self.find_results))
        if status_msg:
            self.content_status.configure(text=status_msg)
        else:
            self.content_status.configure(text=f"{len(hits)} resultados")

        if not hits:
            w_label(self.find_results,
                    "No se encontraron resultados. Prueba con otras palabras o "
                    "pulsa «Destacados».", 13, color=MUTED, wraplength=640,
                    justify="left").pack(anchor="w", padx=10, pady=14)
            return

        for h in hits:
            row = ctk.CTkFrame(self.find_results, fg_color=RAISED, corner_radius=10)
            row.pack(fill="x", pady=3, padx=2)

            icon = ctk.CTkLabel(row, text="📦", font=(FONT, 22), width=44, height=44,
                                fg_color=PANEL, corner_radius=8)
            icon.pack(side="left", padx=12, pady=10)
            # Cargar icono real
            if h.get("icon_url"):
                def _load_icon(url=h["icon_url"], lbl=icon):
                    try:
                        img = Image.open(io.BytesIO(http_get(url, 6))).convert("RGBA")
                        img.thumbnail((44, 44))
                        ctkimg = ctk.CTkImage(light_image=img, dark_image=img,
                                              size=img.size)
                        self._thumbs.append(ctkimg)
                        self.ui(lbl.configure, image=ctkimg, text="")
                    except Exception:
                        pass
                threading.Thread(target=_load_icon, daemon=True).start()

            text = ctk.CTkFrame(row, fg_color="transparent")
            text.pack(side="left", fill="x", expand=True, padx=6, pady=10)
            w_label(text, h.get("title", "?"), 14, True, anchor="w").pack(anchor="w")
            desc = h.get("description", "") or ""
            w_label(text, (desc[:110] + "...") if len(desc) > 110 else desc, 12,
                    color=MUTED, anchor="w", justify="left",
                    wraplength=520).pack(anchor="w")
            dl = fmt_count(h.get("downloads", 0))
            fol = fmt_count(h.get("follows", 0))
            w_label(text, f"⬇ {dl} descargas  ·  ★ {fol} seguidores", 11,
                    color=MUTED, anchor="w").pack(anchor="w")

            b = w_button(row, "Crear perfil" if kind == "Modpacks" else "Instalar", None,
                         "moss", width=110, height=34)
            b.configure(command=lambda pid=h["project_id"], t=h.get("title", "?"),
                                btn=b, k=kind: self.content_install(k, pid, t, btn))
            b.pack(side="right", padx=14)

    def content_install(self, kind, pid, title, btn):
        btn.configure(state="disabled", text="...")
        self.content_status.configure(text=f"Instalando {title}...")
        if kind == "Modpacks":
            return self._modpack_install(pid, title, btn)
        spec = CONTENT_TYPES[kind]
        loader = self._mod_loader() if spec["loader"] else None
        ver, dest = self.prof["version"], self.content_dir(kind)

        def work():
            try:
                done = modrinth_install(pid, ver, loader, dest, set())
                self.ui(self.content_status.configure, text=f"Instalado: {', '.join(done)}")
                self.ui(btn.configure, text="Instalado")
                self.ui(self.toast, f"Instalado: {title}", "success")
                self.ui(self.refresh_installed)
            except Exception as exc:
                self.ui(self.content_status.configure, text=f"No se pudo instalar: {exc}")
                self.ui(btn.configure, state="normal", text="Instalar")

        threading.Thread(target=work, daemon=True).start()

    def _modpack_install(self, pid, title, btn):
        def work():
            try:
                versions = http_json(f"{MODRINTH}/project/{pid}/version")
                chosen = None
                for v in versions:
                    if set(v.get("loaders", [])) & {"fabric", "forge"}:
                        f = next((x for x in v["files"] if x["filename"].endswith(".mrpack")),
                                 None)
                        if f:
                            chosen = f
                            break
                if not chosen:
                    raise RuntimeError("No hay una versión .mrpack compatible (Fabric/Forge)")
                tmp = CONFIG_DIR / "tmp" / chosen["filename"]
                self.ui(self.content_status.configure, text=f"Descargando {title}...")
                download_file(chosen["url"], tmp)
                name = re.sub(r"[^\w .\-]", "", title)[:32].strip() or "Modpack"
                base, i = name, 2
                while name in self.cfg["profiles"]:
                    name = f"{base} {i}"
                    i += 1
                meta = install_mrpack(
                    tmp, self.inst_dir(name),
                    lambda t: self.ui(self.content_status.configure, text=t))
                tmp.unlink(missing_ok=True)
                prof = dict(DEFAULT_PROFILE, version=meta["version"], loader=meta["loader"],
                            loader_version=meta["loader_version"], ram_gb=6,
                            jvm_preset="Aikar (servidores / modpacks)")
                self.cfg["profiles"][name] = prof
                self.cfg["selected_profile"] = name
                self.save()
                self.ui(self.sync_profile_ui)
                self.ui(self.refresh_versions)
                self.ui(self.content_status.configure,
                        text=f"Perfil «{name}» creado. Ve a Jugar: se descargará el loader.")
                self.ui(self.toast, f"Modpack «{name}» listo", "success")
                self.ui(btn.configure, text="Creado")
            except Exception as exc:
                self.ui(self.content_status.configure, text=f"No se pudo instalar: {exc}")
                self.ui(btn.configure, state="normal", text="Crear perfil")

        threading.Thread(target=work, daemon=True).start()

    # ======================================================= PÁGINA MUNDOS ==
    def _build_worlds(self):
        holder, page = self._page()
        page.grid_rowconfigure(3, weight=1)
        self._title(page, "Mundos", "Copias de seguridad y gestión de los mundos del perfil.")
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=40, pady=(16, 8))
        w_button(bar, "Actualizar", self.refresh_worlds, width=110).pack(side="left")
        w_button(bar, "Importar mundo (.zip)", self.world_import, "main").pack(side="left",
                                                                               padx=8)
        w_button(bar, "Abrir carpeta", self.open_saves_dir).pack(side="left")
        self.worlds_list = ctk.CTkScrollableFrame(page, fg_color=CARD, border_width=1,
                                                  border_color=BORDER, corner_radius=16)
        self.worlds_list.grid(row=3, column=0, sticky="nsew", padx=40, pady=(0, 6))
        self.worlds_status = w_label(page, "", 12, color=MUTED, anchor="w")
        self.worlds_status.grid(row=4, column=0, sticky="ew", padx=40, pady=(0, 20))
        return holder

    def saves_dir(self) -> Path:
        return self.inst_dir() / "saves"

    def open_saves_dir(self):
        self.saves_dir().mkdir(parents=True, exist_ok=True)
        open_path(self.saves_dir())

    def refresh_worlds(self):
        def work():
            saves = self.saves_dir()
            worlds = []
            if saves.exists():
                for d in sorted(saves.iterdir()):
                    if d.is_dir() and (d / "level.dat").exists():
                        worlds.append((d.name, dir_size(d), d.stat().st_mtime))
            backups = []
            bdir = self.inst_dir() / "backups"
            if bdir.exists():
                backups = sorted(bdir.glob("*.zip"), key=lambda p: p.stat().st_mtime,
                                 reverse=True)
            self.ui(self._show_worlds, worlds, backups)

        self.run_bg(work, "Error al leer mundos")

    def _show_worlds(self, worlds, backups):
        lst = self.worlds_list
        for w in lst.winfo_children():
            w.destroy()
        reset_scroll(lst)
        self.after(20, lambda: reset_scroll(lst))
        w_label(lst, "Mundos", 15, True).pack(anchor="w", padx=10, pady=(10, 4))
        if not worlds:
            w_label(lst, "Este perfil aún no tiene mundos.", 13, color=MUTED).pack(
                anchor="w", padx=10, pady=6)
        for name, size, mtime in worlds:
            row = ctk.CTkFrame(lst, fg_color=RAISED, corner_radius=10)
            row.pack(fill="x", pady=3, padx=6)
            text = ctk.CTkFrame(row, fg_color="transparent")
            text.pack(side="left", padx=14, pady=10)
            w_label(text, name, 14, True).pack(anchor="w")
            when = datetime.datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M")
            w_label(text, f"{fmt_size(size)}  ·  {when}", 12, color=MUTED).pack(anchor="w")
            w_button(row, "Borrar", lambda n=name: self.world_delete(n), "danger", width=70,
                     height=30).pack(side="right", padx=(4, 10))
            w_button(row, "Enviar a perfil", lambda n=name: self.world_send(n), width=130,
                     height=30).pack(side="right", padx=4)
            w_button(row, "Copia de seguridad", lambda n=name: self.world_backup(n), "moss",
                     width=150, height=30).pack(side="right", padx=4)

        w_label(lst, "Copias de seguridad", 15, True).pack(anchor="w", padx=10, pady=(20, 4))
        if not backups:
            w_label(lst, "Aún no hay copias.", 13, color=MUTED).pack(anchor="w", padx=10,
                                                                    pady=6)
        for b in backups:
            row = ctk.CTkFrame(lst, fg_color=RAISED, corner_radius=10)
            row.pack(fill="x", pady=3, padx=6)
            w_label(row, b.stem.replace("__", "  ·  "), 13).pack(side="left", padx=14, pady=10)
            w_label(row, fmt_size(b.stat().st_size), 12, color=MUTED).pack(side="left")
            w_button(row, "Borrar", lambda p=b: self.backup_delete(p), "danger", width=70,
                     height=30).pack(side="right", padx=(4, 10))
            w_button(row, "Restaurar", lambda p=b: self.world_restore(p), width=100,
                     height=30).pack(side="right", padx=4)

    def world_backup(self, name):
        self.worlds_status.configure(text=f"Creando copia de «{name}»...")

        def work():
            dest = backup_world(self.saves_dir(), name, self.inst_dir() / "backups")
            self.ui(self.worlds_status.configure, text=f"Copia creada: {dest.name}")
            self.ui(self.toast, f"Copia de «{name}» creada", "success")
            self.ui(self.refresh_worlds)

        self.run_bg(work, "Error en la copia")

    def world_delete(self, name):
        if messagebox.askyesno(APP_NAME, f"¿Borrar el mundo «{name}» para siempre?\n"
                                         "Haz antes una copia si no estás seguro."):
            shutil.rmtree(self.saves_dir() / name, ignore_errors=True)
            self.refresh_worlds()

    def world_send(self, name):
        others = [p for p in self.cfg["profiles"] if p != self.cfg["selected_profile"]]
        if not others:
            messagebox.showinfo(APP_NAME, "Crea otro perfil para poder enviarle mundos.")
            return
        target = (ctk.CTkInputDialog(
            title="Enviar mundo",
            text="Perfil destino (escribe el nombre exacto):\n" + "\n".join(others)
        ).get_input() or "").strip()
        if target not in others:
            return
        dest = self.inst_dir(target) / "saves" / name
        if dest.exists() and not messagebox.askyesno(APP_NAME, "Ya existe. ¿Sobrescribir?"):
            return

        def work():
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(self.saves_dir() / name, dest)
            self.ui(self.worlds_status.configure, text=f"«{name}» copiado a «{target}»")
            self.ui(self.toast, f"Mundo enviado a «{target}»", "success")

        self.run_bg(work, "Error al copiar")

    def world_restore(self, zpath: Path):
        def work():
            world = restore_world(zpath, self.saves_dir())
            self.ui(self.worlds_status.configure, text=f"Mundo «{world}» restaurado")
            self.ui(self.toast, f"Mundo «{world}» restaurado", "success")
            self.ui(self.refresh_worlds)

        if messagebox.askyesno(APP_NAME, "Si el mundo ya existe se reemplazará. ¿Continuar?"):
            self.run_bg(work, "Error al restaurar")

    def backup_delete(self, zpath: Path):
        if messagebox.askyesno(APP_NAME, "¿Borrar esta copia de seguridad?"):
            zpath.unlink(missing_ok=True)
            self.refresh_worlds()

    def world_import(self):
        f = filedialog.askopenfilename(title="Importar mundo", filetypes=[("Mundo", "*.zip")])
        if f:
            def work():
                world = restore_world(Path(f), self.saves_dir())
                self.ui(self.worlds_status.configure, text=f"Mundo «{world}» importado")
                self.ui(self.toast, f"Mundo «{world}» importado", "success")
                self.ui(self.refresh_worlds)

            self.run_bg(work, "Error al importar")

    # ==================================================== PÁGINA SERVIDORES ==
    def _build_servers(self):
        holder, page = self._page()
        page.grid_rowconfigure(4, weight=1)
        self._title(page, "Servidores",
                    "Lista ampliada con anárquicos, minijuegos, SMP y más.")

        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=40, pady=(16, 4))
        self.srv_filter_lbl = w_label(bar, "Filtrar:", 12, True, MUTED)
        self.srv_filter_lbl.pack(side="left", padx=(0, 8))
        self.srv_filter = w_segmented(
            bar, ["Todos", "Anarquía", "Minijuegos", "SMP", "PvP", "Favoritos"],
            self._on_server_filter)
        self.srv_filter.pack(side="left")
        self.srv_filter.set("Todos")

        bar2 = ctk.CTkFrame(page, fg_color="transparent")
        bar2.grid(row=3, column=0, sticky="ew", padx=40, pady=(10, 8))
        self.srv_name = w_entry(bar2, 170, placeholder_text="Nombre")
        self.srv_name.pack(side="left")
        self.srv_addr = w_entry(bar2, 260, placeholder_text="ip o dominio[:puerto]")
        self.srv_addr.pack(side="left", padx=8)
        w_button(bar2, "Añadir", self.server_add, "main", width=90).pack(side="left")
        w_button(bar2, "Actualizar estado", self.refresh_servers, width=150).pack(side="left",
                                                                                 padx=8)
        w_button(bar2, "Restaurar defaults", self.server_restore_defaults,
                 width=160).pack(side="left", padx=8)

        self.servers_list = ctk.CTkScrollableFrame(page, fg_color=CARD, border_width=1,
                                                   border_color=BORDER, corner_radius=16)
        self.servers_list.grid(row=4, column=0, sticky="nsew", padx=40, pady=(0, 20))
        return holder

    def _on_server_filter(self, value):
        reset_scroll(self.servers_list)
        self.after(20, lambda: reset_scroll(self.servers_list))
        self._draw_servers(filter_category=value)

    def server_restore_defaults(self):
        if not messagebox.askyesno(
                APP_NAME,
                "Se añadirán los servidores predeterminados que falten.\n"
                "Tus servidores personalizados NO se tocan.\n\n¿Continuar?"):
            return
        existing = {s.get("address", "").lower() for s in self.cfg["servers"]}
        added = 0
        for srv in DEFAULT_SERVERS:
            if srv["address"].lower() not in existing:
                self.cfg["servers"].append(dict(srv))
                added += 1
        self.save()
        self.toast(f"{added} servidores predeterminados restaurados", "success")
        self.refresh_servers()

    def server_add(self):
        name, addr = self.srv_name.get().strip(), self.srv_addr.get().strip()
        if not addr:
            return
        self.cfg["servers"].append({"name": name or addr, "address": addr,
                                    "category": "Otros", "favorite": False})
        self.save()
        self.srv_name.delete(0, "end")
        self.srv_addr.delete(0, "end")
        self.toast(f"Servidor «{name or addr}» añadido", "success")
        self.refresh_servers()

    def server_delete(self, srv):
        if srv in self.cfg["servers"]:
            self.cfg["servers"].remove(srv)
            self.save()
            self.ping_cache.pop(srv["address"], None)
            self.refresh_servers()

    def server_toggle_fav(self, srv):
        srv["favorite"] = not srv.get("favorite", False)
        self.save()
        self._draw_servers(filter_category=self.srv_filter.get())
        self.toast("Favorito actualizado", "success")

    def server_copy_ip(self, srv):
        self.clipboard_clear()
        self.clipboard_append(srv["address"])
        self.toast(f"IP copiada: {srv['address']}", "success")

    def refresh_servers(self):
        """Pinta con 'pendiente' y lanza los pings. Cada ping programa UN solo
        redibujado agrupado (debounce), no uno por servidor."""
        if not self.winfo_exists():
            return
        self._draw_servers(filter_category=self.srv_filter.get())
        for srv in list(self.cfg["servers"]):
            def work(s=srv):
                host, port = parse_address(s["address"])
                try:
                    self.ping_cache[s["address"]] = ping_server(host, port)
                except Exception:
                    self.ping_cache[s["address"]] = None
                self.ui(self._schedule_server_redraw,
                        filter_category=self.srv_filter.get())

            threading.Thread(target=work, daemon=True).start()

    def _schedule_server_redraw(self, filter_category="Todos"):
        self._pending_filter = filter_category
        if self._redraw_job is not None:
            return
        try:
            self._redraw_job = self.after(180, self._redraw_run)
        except Exception:
            self._redraw_job = None

    def _redraw_run(self):
        self._redraw_job = None
        try:
            if self.winfo_exists():
                self._draw_servers(filter_category=self._pending_filter)
        except Exception:
            pass

    def _draw_servers(self, filter_category="Todos"):
        if not self.winfo_exists():
            return
        try:
            lst = self.servers_list
            for w in lst.winfo_children():
                w.destroy()
        except Exception:
            return

        servers = self.cfg["servers"]
        if filter_category == "Favoritos":
            servers = [s for s in servers if s.get("favorite")]
        elif filter_category != "Todos":
            servers = [s for s in servers if s.get("category") == filter_category]

        if not servers:
            w_label(lst, f"No hay servidores en «{filter_category}».",
                    13, color=MUTED).pack(anchor="w", padx=10, pady=10)
            return

        if filter_category == "Todos":
            cats = {}
            for s in servers:
                cats.setdefault(s.get("category", "Otros"), []).append(s)
            for cat in sorted(cats):
                w_label(lst, cat, 14, True, ACCENT).pack(anchor="w", padx=10, pady=(12, 4))
                for srv in cats[cat]:
                    self._server_row(lst, srv)
        else:
            for srv in servers:
                self._server_row(lst, srv)

    def _server_row(self, lst, srv):
        if not self.winfo_exists():
            return
        st = self.ping_cache.get(srv["address"], "pending")
        row = ctk.CTkFrame(lst, fg_color=RAISED, corner_radius=10)
        row.pack(fill="x", pady=3, padx=6)

        star_text = "★" if srv.get("favorite") else "☆"
        star_color = AMBER if srv.get("favorite") else MUTED
        ctk.CTkButton(row, text=star_text, width=32, height=32, fg_color="transparent",
                      hover_color=BORDER, text_color=star_color, font=(FONT, 18),
                      command=lambda s=srv: self.server_toggle_fav(s)).pack(
            side="left", padx=(8, 2))

        color = MUTED if st == "pending" else (MOSS if st else DANGER)
        ctk.CTkLabel(row, text="●", text_color=color, font=(FONT, 20)).pack(
            side="left", padx=(2, 6))

        text = ctk.CTkFrame(row, fg_color="transparent")
        text.pack(side="left", padx=4, pady=10)
        w_label(text, srv["name"], 14, True).pack(anchor="w")
        if st == "pending":
            detail = f"{srv['address']}  ·  comprobando..."
        elif st:
            detail = (f"{srv['address']}  ·  {st['online']}/{st['max']} jugadores  ·  "
                      f"{st['ms']} ms  ·  {st['version']}")
        else:
            detail = f"{srv['address']}  ·  sin respuesta"
        w_label(text, detail, 12, color=MUTED).pack(anchor="w")
        if st and st != "pending" and st.get("motd"):
            w_label(text, st["motd"][:100], 11, color=MUTED).pack(anchor="w")

        w_button(row, "Borrar", lambda s=srv: self.server_delete(s), "danger", width=70,
                 height=30).pack(side="right", padx=(4, 10))
        w_button(row, "Copiar IP", lambda s=srv: self.server_copy_ip(s), width=90,
                 height=30).pack(side="right", padx=4)
        w_button(row, "Unirse", lambda s=srv: self.join_server(s), "main", width=90,
                 height=30).pack(side="right", padx=4)

    def join_server(self, srv):
        if self.busy:
            messagebox.showinfo(APP_NAME, "Ya hay una tarea en marcha.")
            return
        self.show("play")
        self.start_task("play", server=parse_address(srv["address"]))

    # ====================================================== PÁGINA CAPTURAS ==
    def _build_shots(self):
        holder, page = self._page()
        page.grid_rowconfigure(3, weight=1)
        self._title(page, "Capturas", "Las capturas de pantalla (F2) de tu perfil activo.")
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=40, pady=(16, 8))
        w_button(bar, "Actualizar", self.refresh_shots, width=110).pack(side="left")
        w_button(bar, "Abrir carpeta", self.open_shots_dir).pack(side="left", padx=8)
        self.shots_grid = ctk.CTkScrollableFrame(page, fg_color=CARD, border_width=1,
                                                 border_color=BORDER, corner_radius=16)
        self.shots_grid.grid(row=3, column=0, sticky="nsew", padx=40, pady=(0, 20))
        return holder

    def shots_dir(self) -> Path:
        return self.inst_dir() / "screenshots"

    def open_shots_dir(self):
        self.shots_dir().mkdir(parents=True, exist_ok=True)
        open_path(self.shots_dir())

    def refresh_shots(self):
        def work():
            d = self.shots_dir()
            files = []
            if d.exists():
                files = sorted((p for p in d.iterdir()
                                if p.suffix.lower() in (".png", ".jpg", ".jpeg")),
                               key=lambda p: p.stat().st_mtime, reverse=True)[:60]
            thumbs = []
            for p in files:
                try:
                    img = Image.open(p).convert("RGB")
                    img.thumbnail((200, 120))
                    thumbs.append((p, img))
                except Exception:
                    pass
            self.ui(self._show_shots, thumbs)

        self.run_bg(work, "Error al leer capturas")

    def _show_shots(self, thumbs):
        for w in self.shots_grid.winfo_children():
            w.destroy()
        reset_scroll(self.shots_grid)
        self.after(20, lambda: reset_scroll(self.shots_grid))
        self._thumbs = []
        if not thumbs:
            w_label(self.shots_grid, "Todavía no hay capturas en este perfil.", 13,
                    color=MUTED).grid(row=0, column=0, padx=10, pady=10)
            return
        cols = 4
        for i, (p, img) in enumerate(thumbs):
            cell = ctk.CTkFrame(self.shots_grid, fg_color=RAISED, corner_radius=10)
            cell.grid(row=i // cols, column=i % cols, padx=6, pady=6)
            ci = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            self._thumbs.append(ci)
            btn = ctk.CTkButton(cell, text="", image=ci, fg_color="transparent",
                                hover_color=BORDER, width=img.size[0], height=img.size[1],
                                command=lambda path=p: open_path(path))
            btn.pack(padx=6, pady=(6, 2))
            w_label(cell, p.stem[:22], 10, color=MUTED).pack()
            w_button(cell, "Borrar", lambda path=p: self.shot_delete(path), "danger",
                     width=60, height=22).pack(pady=(2, 6))

    def shot_delete(self, path: Path):
        if messagebox.askyesno(APP_NAME, f"¿Borrar {path.name}?"):
            path.unlink(missing_ok=True)
            self.refresh_shots()

    # ======================================================= PÁGINA SKINS ===
    def _build_skins(self):
        holder, page = self._page()
        page.grid_rowconfigure(2, weight=1)
        self._title(page, "Skins y capas",
                    "Elige una skin local, busca online o gestiona tus capas premium.",
                    pad=40)

        tabs = ctk.CTkTabview(
            page, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=16,
            segmented_button_fg_color=SEG_OFF, segmented_button_selected_color=SEG_ON,
            segmented_button_selected_hover_color=SEG_ON_HOV,
            segmented_button_unselected_color=SEG_OFF,
            segmented_button_unselected_hover_color=SEG_OFF_HOV, text_color="#ffffff")
        tabs.grid(row=2, column=0, sticky="nsew", padx=40, pady=(14, 20))

        t_local = tabs.add("Mi skin")
        self._build_skin_local_tab(t_local)

        t_online = tabs.add("Buscar online")
        self._build_skin_online_tab(t_online)

        t_capes = tabs.add("Capas")
        self._build_capes_tab(t_capes)

        self.skin_refresh_saved()
        return holder

    def _build_skin_local_tab(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(0, weight=1)

        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)

        self.skin_preview = ctk.CTkLabel(body, text="Sin skin\nseleccionada", width=128,
                                         height=256, fg_color=RAISED, corner_radius=12,
                                         text_color=MUTED, font=(FONT, 13))
        self.skin_preview.pack(side="left", anchor="n")

        ctl = ctk.CTkFrame(body, fg_color="transparent")
        ctl.pack(side="left", padx=30, anchor="n")

        w_button(ctl, "Elegir skin (PNG)...", self.skin_choose, "main").pack(anchor="w")

        w_label(ctl, "Biblioteca guardada", 11, True, MUTED).pack(anchor="w", pady=(20, 6))
        self.skin_menu = w_menu(ctl, ["(vacía)"], self.skin_pick_saved, 260)
        self.skin_menu.pack(anchor="w")

        w_label(ctl, "Modelo de brazos", 11, True, MUTED).pack(anchor="w", pady=(20, 6))
        self.skin_variant = w_segmented(ctl, ["Classic", "Slim"], None)
        self.skin_variant.pack(anchor="w")
        self.skin_variant.set("Classic")

        row = ctk.CTkFrame(ctl, fg_color="transparent")
        row.pack(anchor="w", pady=22)
        w_button(row, "Subir a mi cuenta", self.skin_upload, "blue").pack(side="left")
        w_button(row, "Ver mi skin actual", self.skin_view_current).pack(side="left", padx=8)
        w_button(row, "Borrar de la biblioteca", self.skin_delete_saved, "danger").pack(
            side="left", padx=8)

        self.skin_status = w_label(ctl, "", 12, color=MUTED, wraplength=400, justify="left")
        self.skin_status.pack(anchor="w")

        w_label(ctl, "Con cuenta no premium, Minecraft no descarga skins de Mojang:\n"
                     "solo se ven si el servidor las gestiona.", 12, color=MUTED,
                justify="left").pack(anchor="w", pady=(16, 0))

    def skin_delete_saved(self):
        if not self.skin_path:
            self.skin_status.configure(text="No hay ninguna skin seleccionada.")
            return
        if not messagebox.askyesno(APP_NAME,
                                    f"¿Borrar «{self.skin_path.name}» de la biblioteca?"):
            return
        self.skin_path.unlink(missing_ok=True)
        self.skin_path = None
        self.skin_preview.configure(image=None, text="Sin skin\nseleccionada")
        self.skin_refresh_saved()
        self.skin_status.configure(text="Skin eliminada de la biblioteca.")

    def _build_skin_online_tab(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)

        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 6))
        w_label(bar, "Usuario", 11, True, MUTED).pack(side="left", padx=(0, 8))
        self.online_user = w_entry(bar, 280,
                                    placeholder_text="Notch, Dream, Technoblade...")
        self.online_user.pack(side="left")
        self.online_user.bind("<Return>", lambda e: self.online_search_user())
        w_button(bar, "Buscar", self.online_search_user, "main").pack(side="left", padx=8)
        w_button(bar, "Cargar populares", self.online_load_popular, width=170).pack(
            side="left", padx=4)

        self.online_status = w_label(parent, "", 12, color=MUTED, anchor="w")
        self.online_status.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))

        self.online_grid = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        self.online_grid.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 20))

    def _clear_online_grid(self):
        for w in self.online_grid.winfo_children():
            w.destroy()
        reset_scroll(self.online_grid)
        self.after(20, lambda: reset_scroll(self.online_grid))
        self._online_thumbs = []
        self._online_row = 0
        self._online_col = 0

    def online_search_user(self):
        name = self.online_user.get().strip()
        if not name:
            return
        self._clear_online_grid()
        self.online_status.configure(text=f"Buscando la skin de {name}...")
        self._add_online_card(name)
        self.online_status.configure(text="Haz clic en «Descargar» para guardarla.")

    def online_load_popular(self):
        self._clear_online_grid()
        self.online_status.configure(text=f"Cargando {len(POPULAR_SKINS)} skins populares...")

        def work():
            for user in POPULAR_SKINS:
                try:
                    self.ui(self._add_online_card, user)
                    time.sleep(0.03)
                except Exception:
                    pass
            self.ui(self.online_status.configure,
                    text=f"{len(POPULAR_SKINS)} skins cargadas. Haz clic para descargar.")

        threading.Thread(target=work, daemon=True).start()

    def _add_online_card(self, username):
        card = ctk.CTkFrame(self.online_grid, fg_color=RAISED, corner_radius=10,
                            width=140, height=180)
        card.grid(row=self._online_row, column=self._online_col, padx=6, pady=6,
                  sticky="nsew")
        card.grid_propagate(False)

        placeholder = ctk.CTkLabel(card, text="⌛", font=(FONT, 30),
                                    text_color=MUTED, fg_color=PANEL,
                                    corner_radius=8, width=100, height=90)
        placeholder.pack(padx=8, pady=(8, 4))

        w_label(card, username, 12, True).pack()

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(pady=(4, 6))

        def load_thumb():
            try:
                img = fetch_skin_head_render(username, 72)
                ctkimg = ctk.CTkImage(light_image=img, dark_image=img, size=(72, 72))
                self._online_thumbs.append(ctkimg)
                self.ui(placeholder.configure, image=ctkimg, text="")
            except Exception:
                self.ui(placeholder.configure, text="✕")

        threading.Thread(target=load_thumb, daemon=True).start()

        w_button(btn_row, "Descargar",
                 lambda u=username: self.online_download_skin(u), "moss",
                 width=100, height=26).pack()

        self._online_col += 1
        if self._online_col >= self._online_cols:
            self._online_col = 0
            self._online_row += 1

    def online_download_skin(self, username):
        self.online_status.configure(text=f"Descargando skin de {username}...")

        def work():
            try:
                data = fetch_skin_bytes(username)
                SKINS_DIR.mkdir(parents=True, exist_ok=True)
                dest = SKINS_DIR / f"{username}.png"
                dest.write_bytes(data)
                img = Image.open(dest)
                if img.size not in ((64, 64), (64, 32)):
                    dest.unlink(missing_ok=True)
                    raise ValueError(f"La skin de {username} no tiene un tamaño válido "
                                     f"({img.size[0]}x{img.size[1]}).")
                self.ui(self._skin_load, dest)
                self.ui(self.skin_refresh_saved)
                self.ui(self.online_status.configure,
                        text=f"Skin de {username} guardada en la biblioteca.")
                self.ui(self.toast, f"Skin de {username} descargada", "success")
            except Exception as exc:
                self.ui(self.online_status.configure,
                        text=f"No se pudo descargar: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def _build_capes_tab(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)

        info = ctk.CTkFrame(parent, fg_color="transparent")
        info.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 6))
        w_label(info, "Tus capas de Minecraft", 16, True).pack(anchor="w")
        w_label(info, "Solo funciona con una cuenta Premium (Microsoft) iniciada.\n"
                      "Puedes tener varias capas y elegir cuál mostrar; también puedes "
                      "ocultar todas.", 12, color=MUTED, justify="left").pack(
            anchor="w", pady=(4, 0))

        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=20, pady=(10, 8))
        w_button(bar, "Actualizar capas", self.capes_refresh, "main").pack(side="left")
        w_button(bar, "Ocultar capa", self.capes_hide, "danger").pack(side="left", padx=8)
        self.capes_status = w_label(bar, "", 12, color=MUTED)
        self.capes_status.pack(side="left", padx=16)

        self.capes_list = ctk.CTkScrollableFrame(parent, fg_color=CARD,
                                                  border_width=1, border_color=BORDER,
                                                  corner_radius=14)
        self.capes_list.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 20))

    def _fresh_token(self):
        """Renueva el token de Microsoft y lo devuelve. Lanza si no hay sesión."""
        if self.cfg["mode"] != "microsoft" or not self.cfg["ms_refresh"]:
            raise RuntimeError("Necesitas iniciar sesión en modo Premium.")
        data = complete_refresh(self.cfg["ms_client_id"], None, self.cfg["ms_redirect"],
                                self.cfg["ms_refresh"])
        self.cfg["ms_refresh"] = data["refresh_token"]
        self.cfg["ms_name"] = data.get("name", self.cfg["ms_name"])
        self.cfg["ms_uuid"] = data.get("id", self.cfg["ms_uuid"])
        self.save()
        return data["access_token"]

    def capes_refresh(self):
        self.capes_status.configure(text="Cargando capas...")
        for w in self.capes_list.winfo_children():
            w.destroy()

        def work():
            try:
                token = self._fresh_token()
                capes, own_id = mojang_get_capes(token)
                self.ui(self._show_capes, capes, own_id, token)
            except Exception as exc:
                self.ui(self.capes_status.configure,
                        text=f"No se pudieron cargar: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def _show_capes(self, capes, own_id, token):
        for w in self.capes_list.winfo_children():
            w.destroy()
        reset_scroll(self.capes_list)
        self.after(20, lambda: reset_scroll(self.capes_list))
        self._cape_images = []

        if not capes:
            w_label(self.capes_list,
                    "No tienes capas disponibles en esta cuenta.\n"
                    "Las capas se consiguen por eventos, migración de cuenta, "
                    "OptiFine, etc.", 13, color=MUTED, justify="left").pack(
                anchor="w", padx=14, pady=16)
            self.capes_status.configure(text="0 capas disponibles")
            return

        self.capes_status.configure(
            text=f"{len(capes)} capas disponibles"
                 + (" · capa actualmente visible" if own_id else " · ninguna visible"))

        for cape in capes:
            cid = cape.get("id")
            alias = cape.get("alias") or self._cape_alias_from_id(cid)
            is_active = (cid == own_id)

            row = ctk.CTkFrame(self.capes_list, fg_color=RAISED, corner_radius=10,
                                border_width=2 if is_active else 1,
                                border_color=ACCENT if is_active else BORDER)
            row.pack(fill="x", pady=4, padx=6)

            prev = ctk.CTkLabel(row, text="⌛", font=(FONT, 22), text_color=MUTED,
                                 fg_color=PANEL, corner_radius=8, width=90, height=120)
            prev.pack(side="left", padx=12, pady=10)

            url = cape.get("url", "")
            if url:
                def load_cape_img(u=url, lbl=prev):
                    try:
                        img = Image.open(io.BytesIO(http_get(u, 10))).convert("RGBA")
                        # La capa está en la esquina superior izquierda (10x16)
                        img = img.crop((0, 0, 10, 16))
                        img = img.resize((60, 96), Image.Resampling.NEAREST)
                        ctkimg = ctk.CTkImage(light_image=img, dark_image=img,
                                               size=(60, 96))
                        self._cape_images.append(ctkimg)
                        self.ui(lbl.configure, image=ctkimg, text="", width=60, height=96)
                    except Exception:
                        self.ui(lbl.configure, text="—")

                threading.Thread(target=load_cape_img, daemon=True).start()

            text = ctk.CTkFrame(row, fg_color="transparent")
            text.pack(side="left", fill="x", expand=True, padx=8, pady=12)
            top = ctk.CTkFrame(text, fg_color="transparent")
            top.pack(anchor="w")
            w_label(top, alias, 15, True).pack(side="left")

            badge_text, badge_color, badge_tcol = CAPE_BADGES.get(
                alias, (alias, MUTED, "#ffffff"))
            ctk.CTkLabel(top, text=badge_text, font=(FONT, 10, "bold"),
                         fg_color=badge_color, text_color=badge_tcol,
                         corner_radius=6, padx=8, pady=2).pack(side="left", padx=(10, 4))

            if is_active:
                ctk.CTkLabel(top, text="● En uso", font=(FONT, 10, "bold"),
                             fg_color=BLUE, text_color="#ffffff", corner_radius=6,
                             padx=8, pady=2).pack(side="left", padx=4)

            w_label(text, f"ID: {cid}", 11, color=MUTED).pack(anchor="w", pady=(4, 0))

            if is_active:
                w_button(row, "Quitar", lambda: self.capes_hide(), "danger",
                         width=90, height=36).pack(side="right", padx=16)
            else:
                w_button(row, "Equipar",
                         lambda t=token, c=cid: self.capes_equip(t, c), "main",
                         width=110, height=36).pack(side="right", padx=16)

    def _cape_alias_from_id(self, cid: str) -> str:
        """Cuando Mojang no devuelve alias, intenta deducirlo."""
        if not cid:
            return "Capa"
        cid_l = cid.lower()
        for k, v in CAPE_BADGES.items():
            if k.lower() in cid_l:
                return v[0]
        return cid[:16] + ("..." if len(cid) > 16 else "")

    def capes_equip(self, token, cape_id):
        self.capes_status.configure(text="Equipando capa...")

        def work():
            try:
                mojang_set_active_cape(token, cape_id)
                self.ui(self.capes_status.configure,
                        text="Capa equipada. Puede tardar un momento en verse.")
                self.ui(self.toast, "Capa equipada", "success")
                time.sleep(1.0)
                self.ui(self.capes_refresh)
            except Exception as exc:
                self.ui(self.capes_status.configure, text=f"Error al equipar: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def capes_hide(self):
        self.capes_status.configure(text="Ocultando capa...")

        def work():
            try:
                token = self._fresh_token()
                mojang_hide_active_cape(token)
                self.ui(self.capes_status.configure,
                        text="Capa ocultada. Puede tardar un momento en verse.")
                self.ui(self.toast, "Capa ocultada", "success")
                time.sleep(1.0)
                self.ui(self.capes_refresh)
            except Exception as exc:
                self.ui(self.capes_status.configure, text=f"Error al ocultar: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def skin_refresh_saved(self):
        SKINS_DIR.mkdir(parents=True, exist_ok=True)
        names = sorted(p.name for p in SKINS_DIR.glob("*.png"))
        if hasattr(self, "skin_menu"):
            self.skin_menu.configure(values=names or ["(vacía)"])
            self.skin_menu.set(self.skin_path.name if self.skin_path and
                               self.skin_path.name in names
                               else (names[0] if names else "(vacía)"))

    def _skin_load(self, path: Path):
        img = Image.open(path)
        if img.size not in ((64, 64), (64, 32)):
            raise ValueError("La skin debe medir 64x64 (o 64x32) píxeles.")
        self.skin_path = path
        self._skin_show(img)

    def _skin_show(self, img):
        front = render_skin_front(img)
        self.skin_img = ctk.CTkImage(light_image=front, dark_image=front, size=(128, 256))
        self.skin_preview.configure(image=self.skin_img, text="")

    def skin_choose(self):
        f = filedialog.askopenfilename(title="Elige una skin", filetypes=[("PNG", "*.png")])
        if not f:
            return
        try:
            SKINS_DIR.mkdir(parents=True, exist_ok=True)
            dest = SKINS_DIR / Path(f).name
            if Path(f).resolve() != dest.resolve():
                shutil.copy(f, dest)
            self._skin_load(dest)
            self.skin_refresh_saved()
            self.skin_status.configure(text=f"Cargada: {dest.name}")
        except Exception as exc:
            self.skin_status.configure(text=f"No se pudo cargar: {exc}")

    def skin_pick_saved(self, name):
        if name == "(vacía)":
            return
        try:
            self._skin_load(SKINS_DIR / name)
        except Exception as exc:
            self.skin_status.configure(text=f"No se pudo cargar: {exc}")

    def skin_view_current(self):
        name = self.current_name()
        self.skin_status.configure(text=f"Descargando la skin de {name}...")

        def work():
            try:
                img = Image.open(io.BytesIO(http_get(f"https://mc-heads.net/skin/{name}")))
                self.ui(self._skin_show, img)
                self.ui(self.skin_status.configure, text=f"Skin actual de {name}")
            except Exception:
                self.ui(self.skin_status.configure,
                        text="No se encontró una skin para ese nombre.")

        threading.Thread(target=work, daemon=True).start()

    def skin_upload(self):
        if self.cfg["mode"] != "microsoft" or not self.cfg["ms_refresh"]:
            self.skin_status.configure(text="Necesitas iniciar sesión en modo Premium.")
            return
        if not self.skin_path:
            self.skin_status.configure(text="Primero elige una skin.")
            return
        variant, path = self.skin_variant.get().lower(), self.skin_path
        self.skin_status.configure(text="Subiendo skin...")

        def work():
            try:
                token = self._fresh_token()
                upload_skin(token, path, variant)
                self.ui(self.skin_status.configure,
                        text="Skin actualizada. Puede tardar un momento en verse.")
                self.ui(self.toast, "Skin subida correctamente", "success")
            except Exception as exc:
                self.ui(self.skin_status.configure, text=f"Error: {exc}")

        threading.Thread(target=work, daemon=True).start()

    # ====================================================== PÁGINA CUENTA ===
    def _build_account(self):
        holder, page = self._page()
        self._title(page, "Cuenta", "Elige cómo quieres entrar al juego.")
        self.mode_seg = w_segmented(page, ["No premium", "Premium"], self._on_mode_change)
        self.mode_seg.grid(row=2, column=0, sticky="w", padx=40, pady=20)
        self.mode_seg.set("Premium" if self.cfg["mode"] == "microsoft" else "No premium")

        self.off_card = w_card(page)
        w_label(self.off_card, "Nombre de jugador", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(22, 6))
        self.user_entry = w_entry(self.off_card, 320)
        self.user_entry.pack(anchor="w", padx=24)
        self.user_entry.insert(0, self.cfg["username"])
        w_label(self.off_card, "3 a 16 caracteres: letras, números y guion bajo.\n"
                "Sirve para un jugador y servidores en modo offline.", 12, color=MUTED,
                justify="left").pack(anchor="w", padx=24, pady=(10, 0))
        w_button(self.off_card, "Guardar nombre", self.save_username, "main").pack(
            anchor="w", padx=24, pady=22)

        self.ms_card = w_card(page)
        w_label(self.ms_card, "Client ID de Azure", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(22, 6))
        self.client_entry = w_entry(self.ms_card, 460,
                                    placeholder_text="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx")
        self.client_entry.pack(anchor="w", padx=24)
        if self.cfg["ms_client_id"]:
            self.client_entry.insert(0, self.cfg["ms_client_id"])
        row = ctk.CTkFrame(self.ms_card, fg_color="transparent")
        row.pack(anchor="w", padx=24, pady=(20, 6))
        w_button(row, "Iniciar sesión con Microsoft", self.microsoft_login, "blue").pack(
            side="left")
        w_button(row, "Cerrar sesión", self.microsoft_logout).pack(side="left", padx=8)
        row = ctk.CTkFrame(self.ms_card, fg_color="transparent")
        row.pack(anchor="w", padx=24, pady=(0, 6))
        w_button(row, "¿Cómo consigo el Client ID?", self.show_client_id_help,
                 height=30).pack(side="left")
        w_button(row, "Pegar URL manualmente", self.microsoft_login_manual,
                 height=30).pack(side="left", padx=8)
        self.ms_status = w_label(self.ms_card, "", 12, color=MUTED, justify="left",
                                 wraplength=580)
        self.ms_status.pack(anchor="w", padx=24, pady=(8, 20))
        self._show_mode_card()
        return holder

    def _on_mode_change(self, value):
        self.cfg["mode"] = "microsoft" if value == "Premium" else "offline"
        self.save()
        self._show_mode_card()
        self.refresh_account_ui()

    def _show_mode_card(self):
        self.off_card.grid_forget()
        self.ms_card.grid_forget()
        card = self.ms_card if self.cfg["mode"] == "microsoft" else self.off_card
        card.grid(row=3, column=0, sticky="w", padx=40)

    def current_name(self) -> str:
        if self.cfg["mode"] == "microsoft" and self.cfg["ms_name"]:
            return self.cfg["ms_name"]
        return self.cfg["username"]

    def refresh_account_ui(self):
        premium = self.cfg["mode"] == "microsoft"
        name = self.current_name()
        if premium and not self.cfg["ms_refresh"]:
            self.name_lbl.configure(text="Sin sesión")
            self.badge_lbl.configure(text="Premium", fg_color=MOSS)
            self.ms_status.configure(text="No has iniciado sesión.")
            self.side_name.configure(text="Sin sesión")
            self.side_mode.configure(text="Premium")
        else:
            self.name_lbl.configure(text=name)
            badge_color = ACCENT if premium else "#8a6a4b"
            self.badge_lbl.configure(text="Premium" if premium else "No premium",
                                     fg_color=badge_color)
            if premium:
                self.ms_status.configure(text=f"Sesión iniciada como {name}")
            self.side_name.configure(text=name)
            self.side_mode.configure(text="Premium" if premium else "No premium")
        threading.Thread(target=self._load_avatar, args=(name,), daemon=True).start()

    def _load_avatar(self, name):
        try:
            img = Image.open(io.BytesIO(http_get(f"https://mc-heads.net/avatar/{name}/88", 6)))
            self.ui(self._set_avatar, img.convert("RGBA"))
        except Exception:
            pass

    def _set_avatar(self, img):
        self.avatar_img = ctk.CTkImage(light_image=img, dark_image=img, size=(88, 88))
        self.avatar_lbl.configure(image=self.avatar_img)
        side = ctk.CTkImage(light_image=img, dark_image=img, size=(40, 40))
        self._side_avatar_img = side
        self.side_avatar.configure(image=side)

    def save_username(self):
        name = self.user_entry.get().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
            messagebox.showerror(APP_NAME, "Usa de 3 a 16 letras, números o guion bajo.")
            return
        self.cfg["username"] = name
        self.save()
        self.refresh_account_ui()
        self.set_status(f"Nombre guardado: {name}")
        self.toast(f"Nombre guardado: {name}", "success")

    def show_client_id_help(self):
        messagebox.showinfo(
            "Client ID de Azure",
            "1. Entra en portal.azure.com > Registros de aplicaciones > Nuevo registro.\n"
            "2. Tipo de cuenta: «Cuentas personales de Microsoft».\n"
            "3. URI de redirección: plataforma «Cliente público», valor http://localhost\n"
            "4. Copia el «Id. de aplicación (cliente)» y pégalo aquí.\n\n"
            "Mojang exige además que las apps nuevas pidan acceso a su API (formulario "
            f"{AZURE_ACCESS_INFO}). Mientras tanto, el modo No premium funciona sin nada de esto.")
        webbrowser.open(AZURE_PORTAL)

    def _finish_login(self, client_id, redirect, url, state, verifier):
        try:
            code = parse_auth_code_url(url.strip(), state)
            data = complete_login(client_id, None, redirect, code, verifier)
            self.cfg.update(ms_name=data["name"], ms_uuid=data["id"],
                            ms_refresh=data["refresh_token"], ms_redirect=redirect)
            self.save()
            self.ui(self.refresh_account_ui)
            self.ui(self.toast, f"Sesión iniciada como {data['name']}", "success")
        except Exception as exc:
            self.ui(self.ms_status.configure, text=f"No se pudo iniciar sesión: {exc}")

    def microsoft_login(self):
        client_id = self.client_entry.get().strip()
        if not client_id:
            self.ms_status.configure(text="Falta el Client ID de Azure (botón de ayuda).")
            return
        self.cfg["ms_client_id"] = client_id
        self.save()

        holder = {"url": None}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                holder["url"] = f"http://localhost:{self.server.server_port}{self.path}"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write("<html><body style='font-family:sans-serif;text-align:center;"
                                 "margin-top:20vh'><h2>Listo, ya puedes volver a Astro."
                                 "</h2></body></html>".encode())

            def log_message(self, *args):
                pass

        try:
            server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        except OSError as exc:
            self.ms_status.configure(text=f"No se pudo abrir el puerto local: {exc}")
            return
        redirect = f"http://localhost:{server.server_port}"
        login_url, state, verifier = get_secure_login_data(client_id, redirect)
        webbrowser.open(login_url)
        self.ms_status.configure(text="Esperando a que inicies sesión en el navegador...")

        def work():
            server.timeout = 1
            deadline = time.time() + 240
            while holder["url"] is None and time.time() < deadline:
                server.handle_request()
            server.server_close()
            if holder["url"] is None:
                self.ui(self.ms_status.configure, text="Tiempo agotado. Inténtalo de nuevo.")
                return
            self.ui(self.ms_status.configure, text="Verificando cuenta...")
            self._finish_login(client_id, redirect, holder["url"], state, verifier)

        threading.Thread(target=work, daemon=True).start()

    def microsoft_login_manual(self):
        client_id = self.client_entry.get().strip()
        if not client_id:
            self.ms_status.configure(text="Falta el Client ID de Azure (botón de ayuda).")
            return
        self.cfg["ms_client_id"] = client_id
        self.save()
        login_url, state, verifier = get_secure_login_data(client_id, DEFAULT_REDIRECT)
        webbrowser.open(login_url)
        url = ctk.CTkInputDialog(
            title="Iniciar sesión con Microsoft",
            text="Inicia sesión en el navegador. Al terminar verás una página en blanco\n"
                 "o de error: copia la URL completa de la barra y pégala aquí.").get_input()
        if not url:
            return
        self.ms_status.configure(text="Verificando cuenta...")
        threading.Thread(target=self._finish_login, daemon=True,
                         args=(client_id, DEFAULT_REDIRECT, url, state, verifier)).start()

    def microsoft_logout(self):
        self.cfg.update(ms_name="", ms_uuid="", ms_refresh="")
        self.save()
        self.refresh_account_ui()
        self.toast("Sesión cerrada", "info")

    # ===================================================== PÁGINA AJUSTES ===
    def _build_settings(self):
        holder, page = self._page(scroll=True)
        self._title(page, "Ajustes", "", pad=24)
        card = w_card(page)
        card.grid(row=2, column=0, sticky="ew", padx=24, pady=(12, 0))

        w_label(card, "Tema", 11, True, MUTED).pack(anchor="w", padx=24, pady=(22, 6))
        self.theme_seg = w_segmented(card, ["Oscuro", "Claro"], self._on_theme)
        self.theme_seg.pack(anchor="w", padx=24)
        self.theme_seg.set("Claro" if self.cfg["theme"] == "light" else "Oscuro")

        w_label(card, "Ruta de Java (vacío = automático)", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(18, 6))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(anchor="w", padx=24)
        placeholder_java = (
            r"C:\Program Files\Eclipse Adoptium\jdk-21...\bin\javaw.exe" if _IS_WINDOWS
            else ("/Library/Java/JavaVirtualMachines/.../Contents/Home/bin/java" if _IS_MACOS
                  else "/usr/lib/jvm/java-21-openjdk-amd64/bin/java")
        )
        self.java_entry = w_entry(row, 440, placeholder_text=placeholder_java)
        self.java_entry.pack(side="left")
        if self.cfg["java_path"]:
            self.java_entry.insert(0, self.cfg["java_path"])
        w_button(row, "Probar Java", self.java_test, width=120).pack(side="left", padx=8)

        w_label(card, "Carpeta de datos del launcher", 11, True, MUTED).pack(
            anchor="w", padx=24, pady=(18, 6))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(anchor="w", padx=24)
        self.root_entry = w_entry(row, 440)
        self.root_entry.pack(side="left")
        self.root_entry.insert(0, self.cfg["root_dir"])
        w_button(row, "Abrir", self.open_root_dir, width=120).pack(side="left", padx=8)

        self.snap_sw = w_switch(card, "Mostrar snapshots y versiones antiguas")
        self.snap_sw.pack(anchor="w", padx=24, pady=(22, 6))
        if self.cfg["show_snapshots"]:
            self.snap_sw.select()
        self.close_sw = w_switch(card, "Cerrar el launcher al iniciar el juego")
        self.close_sw.pack(anchor="w", padx=24, pady=6)
        if self.cfg["close_on_launch"]:
            self.close_sw.select()
        w_button(card, "Guardar ajustes", self.save_settings, "main", width=180).pack(
            anchor="w", padx=24, pady=24)

        card = w_card(page)
        card.grid(row=3, column=0, sticky="ew", padx=24, pady=16)
        w_label(card, "Estadísticas", 15, True).pack(anchor="w", padx=24, pady=(20, 4))
        total_pt = self.cfg.get("total_playtime_s", 0)
        total_ln = self.cfg.get("total_launches", 0)
        w_label(card, f"Tiempo total jugado: {fmt_time(total_pt)}\n"
                      f"Lanzamientos totales: {total_ln}\n"
                      f"Perfiles: {len(self.cfg['profiles'])}\n"
                      f"Servidores guardados: {len(self.cfg['servers'])}",
                13, color=MUTED, justify="left").pack(anchor="w", padx=24, pady=(0, 10))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(anchor="w", padx=24, pady=(0, 20))
        w_button(row, "Resetear estadísticas", self.reset_stats, "danger", width=180).pack(
            side="left")
        w_button(row, "Exportar config", self.export_config, width=160).pack(side="left",
                                                                             padx=8)

        card = w_card(page)
        card.grid(row=4, column=0, sticky="ew", padx=24, pady=(0, 18))
        w_label(card, "Acerca de y Soporte", 15, True).pack(anchor="w", padx=24, pady=(20, 4))
        w_label(card, f"{APP_NAME} {APP_VERSION}  ·  Windows, Linux y macOS\n"
                      f"Configuración: {CONFIG_FILE}\n"
                      f"Errores: {ERROR_LOG}\n"
                      f"Comunidad y ayuda: {DISCORD_URL}",
                12, color=MUTED, justify="left").pack(
            anchor="w", padx=24, pady=(0, 12))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(anchor="w", padx=24, pady=(0, 20))
        w_button(row, "💬 Unirse a Discord (Soporte Oficial)", lambda: webbrowser.open(DISCORD_URL),
                 "blue", width=250).pack(side="left")
        return holder

    def reset_stats(self):
        if messagebox.askyesno(APP_NAME, "¿Resetear las estadísticas globales?"):
            self.cfg["total_playtime_s"] = 0
            self.cfg["total_launches"] = 0
            self.save()
            self.toast("Estadísticas reseteadas", "success")

    def export_config(self):
        f = filedialog.asksaveasfilename(defaultextension=".json",
                                         initialfile="astrolauncher-config.json",
                                         filetypes=[("JSON", "*.json")])
        if f:
            Path(f).write_text(json.dumps(self.cfg, indent=2))
            self.toast("Configuración exportada", "success")

    def _on_theme(self, value):
        self.cfg["theme"] = "light" if value == "Claro" else "dark"
        ctk.set_appearance_mode(self.cfg["theme"])
        self.save()

    def java_test(self):
        path = self.java_entry.get().strip()

        def work():
            try:
                info = java_info(path)
                self.ui(messagebox.showinfo, "Java", info)
            except FileNotFoundError:
                if _IS_WINDOWS:
                    hint = ("No se encontró Java en tu sistema o en la ruta indicada.\n"
                            "Descarga e instala Java 17 o 21 desde https://adoptium.net o https://www.oracle.com/java/")
                elif _IS_MACOS:
                    hint = ("No se encontró Java en tu sistema o en la ruta indicada.\n"
                            "Instala con: brew install openjdk o descárgalo de https://adoptium.net")
                else:
                    hint = ("No se encontró Java. Instala con:\n"
                            "  sudo apt install default-jre (o el gestor de paquetes de tu distro)")
                self.ui(messagebox.showerror, "Java", hint)
            except Exception as exc:
                self.ui(messagebox.showerror, "Java", str(exc))

        threading.Thread(target=work, daemon=True).start()

    def open_root_dir(self):
        self.root.mkdir(parents=True, exist_ok=True)
        open_path(self.root)

    def save_settings(self):
        self.cfg.update(
            java_path=self.java_entry.get().strip(),
            root_dir=self.root_entry.get().strip() or DEFAULT_CONFIG["root_dir"],
            show_snapshots=bool(self.snap_sw.get()),
            close_on_launch=bool(self.close_sw.get()),
        )
        self.save()
        self.refresh_versions()
        self.set_status("Ajustes guardados")
        self.toast("Ajustes guardados", "success")
        self.show("play")

    # ============================================================ VERSIONES =
    def refresh_versions(self):
        def work():
            meta = []
            try:
                for v in mll.utils.get_version_list():
                    t = v.get("type", "release")
                    if t == "release":
                        meta.append({"id": v["id"], "type": t,
                                     "releaseTime": v.get("releaseTime", "")})
                    elif self.cfg["show_snapshots"] and t in ("snapshot", "old_beta", "old_alpha"):
                        meta.append({"id": v["id"], "type": t,
                                     "releaseTime": v.get("releaseTime", "")})
            except Exception:
                self.ui(self.log, "Sin conexión: se muestran solo las versiones instaladas.")

            installed_ids = set()
            try:
                for v in mll.utils.get_installed_versions(str(self.root)):
                    vid = v["id"]
                    installed_ids.add(vid)
                    if vid.startswith("fabric-loader") or "forge" in vid.lower():
                        continue
                    if not any(m["id"] == vid for m in meta):
                        meta.append({"id": vid, "type": "release", "releaseTime": ""})
            except Exception:
                pass

            cur = self.prof["version"]
            if cur and not any(m["id"] == cur for m in meta):
                meta.append({"id": cur, "type": "release", "releaseTime": ""})

            if not meta:
                meta = [{"id": "1.21.1", "type": "release", "releaseTime": ""}]

            self.ui(self._apply_versions, meta, installed_ids)

        threading.Thread(target=work, daemon=True).start()

    def _apply_versions(self, meta, installed_ids):
        self._version_meta = meta
        self._installed_ids = installed_ids
        for p in self.cfg["profiles"].values():
            if not p["version"]:
                for m in meta:
                    if m["type"] == "release":
                        p["version"] = m["id"]
                        break
        self.save()
        self._update_version_btn()
        self.sync_profile_ui()

    # ============================================================== JUGAR ===
    def on_play(self):
        self.start_task("play")

    def start_task(self, mode, server=None):
        if self.busy:
            return
        if mode == "play" and self.cfg["mode"] == "microsoft" and not self.cfg["ms_refresh"]:
            self.show("account")
            self.ms_status.configure(text="Inicia sesión para jugar en modo premium.")
            return
        self.busy = True
        self.play_btn.configure(state="disabled", text="Preparando...")
        self.set_progress(0)
        pname, profile = self.cfg["selected_profile"], dict(self.prof)
        threading.Thread(target=self._task, args=(mode, pname, profile, server),
                         daemon=True).start()

    def stop_game(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.set_status("Cerrando el juego...")

    def _callbacks(self):
        state = {"max": 1}
        return {
            "setStatus": lambda t: self.ui(self.set_status, t),
            "setProgress": lambda v: self.ui(self.set_progress, v / state["max"]),
            "setMax": lambda m: state.__setitem__("max", max(m, 1)),
        }

    def _ensure_installed(self, profile, root, cb, force=False) -> str:
        version, loader, lv = profile["version"], profile["loader"], profile["loader_version"]

        def installed_ids():
            return {v["id"] for v in mll.utils.get_installed_versions(root)}

        if loader == "Vanilla" or force:
            if force or version not in installed_ids():
                mll.install.install_minecraft_version(version, root, callback=cb)
            if loader == "Vanilla":
                return version

        if loader == "Fabric":
            def find():
                for vid in installed_ids():
                    if vid.startswith("fabric-loader-") and vid.endswith("-" + version):
                        return vid
            target = f"fabric-loader-{lv}-{version}" if lv else find()
            if target and target in installed_ids():
                return target
            if not mll.fabric.is_minecraft_version_supported(version):
                raise RuntimeError(f"Fabric no soporta la versión {version}")
            mll.fabric.install_fabric(version, root, loader_version=lv or None, callback=cb)
            return target or find()

        forge_ver = lv or mll.forge.find_forge_version(version)
        if not forge_ver:
            raise RuntimeError(f"No hay Forge para la versión {version}")
        if not mll.forge.supports_automatic_install(forge_ver):
            raise RuntimeError("Esta versión de Forge no permite instalación automática")
        vid = mll.forge.forge_to_installed_version(forge_ver)
        if vid not in installed_ids():
            mll.forge.install_forge_version(forge_ver, root, callback=cb)
        return vid

    def _task(self, mode, pname, profile, server):
        cfg = self.cfg
        root = str(self.root)
        inst = self.inst_dir(pname)
        cb = self._callbacks()
        try:
            inst.mkdir(parents=True, exist_ok=True)
            if profile["loader"] != "Vanilla":
                (inst / "mods").mkdir(exist_ok=True)

            if mode == "play":
                if cfg["mode"] == "microsoft":
                    self.ui(self.set_status, "Renovando sesión de Microsoft...")
                    data = complete_refresh(cfg["ms_client_id"], None, cfg["ms_redirect"],
                                            cfg["ms_refresh"])
                    cfg.update(ms_name=data["name"], ms_uuid=data["id"],
                               ms_refresh=data["refresh_token"])
                    self.save()
                    name, uid, token = data["name"], data["id"], data["access_token"]
                else:
                    name = cfg["username"]
                    uid, token = offline_uuid(name), "0"

            launch_id = self._ensure_installed(profile, root, cb, force=(mode == "repair"))

            if mode != "play":
                self.ui(self.set_status, f"Listo: {launch_id} instalado y verificado")
                self.ui(self.log, f"> {launch_id}: archivos verificados")
                self.ui(self.toast, f"{launch_id} listo", "success")
                self.ui(self.refresh_versions_page)
                self.ui(self.refresh_versions)
                return

            jvm = [f"-Xmx{int(profile['ram_gb'])}G", f"-Xms{min(int(profile['ram_gb']), 2)}G"]
            jvm += JVM_PRESETS.get(profile["jvm_preset"], [])
            if profile["jvm_args"]:
                jvm += shlex.split(profile["jvm_args"])
            options = {"username": name, "uuid": uid, "token": token, "jvmArguments": jvm,
                       "gameDirectory": str(inst), "launcherName": "AstroLauncher",
                       "launcherVersion": APP_VERSION}
            if cfg["java_path"]:
                options["executablePath"] = cfg["java_path"]
            cmd = mll.command.get_minecraft_command(launch_id, root, options)

            if profile["width"] and profile["height"]:
                cmd += ["--width", str(profile["width"]), "--height", str(profile["height"])]
            if profile["fullscreen"]:
                cmd.append("--fullscreen")
            if server:
                host, port = server
                if uses_quickplay(profile["version"]):
                    cmd += ["--quickPlayMultiplayer", f"{host}:{port}"]
                else:
                    cmd += ["--server", host, "--port", str(port)]
            if profile["game_args"]:
                cmd += shlex.split(profile["game_args"])

            self.ui(self.set_status, f"Jugando: {launch_id} ({pname})")
            self.ui(self.set_progress, 1)
            self.ui(self.play_btn.configure, text="JUGANDO...")
            self.ui(self.log, f"> {launch_id} como {name} en el perfil «{pname}»"
                    + (f" -> {server[0]}:{server[1]}" if server else ""))

            if cfg["close_on_launch"]:
                popen_kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
                if _IS_WINDOWS:
                    popen_kwargs["creationflags"] = (
                        subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000008  # DETACHED_PROCESS
                    )
                else:
                    popen_kwargs["start_new_session"] = True
                subprocess.Popen(cmd, cwd=str(inst), **popen_kwargs)
                self.ui(self.destroy)
                return

            started = time.time()
            self.proc = subprocess.Popen(
                cmd, cwd=str(inst), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, encoding="utf-8", errors="replace"
            )
            self.ui(self.stop_btn.configure, state="normal")
            for line in self.proc.stdout:
                self.ui(self.log, line.rstrip())
            code = self.proc.wait()
            elapsed = time.time() - started

            cfg["total_launches"] = cfg.get("total_launches", 0) + 1
            cfg["total_playtime_s"] = cfg.get("total_playtime_s", 0) + int(elapsed)
            if pname in cfg["profiles"]:
                cfg["profiles"][pname]["playtime_s"] += int(elapsed)
                cfg["profiles"][pname]["last_played"] = datetime.datetime.now().strftime(
                    "%d/%m/%Y %H:%M")
            self.save()
            self.ui(self.sync_profile_ui)
            self.ui(self.refresh_versions_page)

            if code != 0:
                self.ui(self.log, f"El juego terminó con código {code}. "
                                  "Revisa «Último log» para ver la causa.")
                self.ui(self.set_status, f"El juego se cerró con error (código {code})")
                self.ui(self.toast, f"El juego se cerró con error (código {code})", "error")
            else:
                self.ui(self.log, "El juego se cerró correctamente.")
                self.ui(self.set_status, "Listo para jugar")
                self.ui(self.toast, "El juego se cerró correctamente", "success")
        except Exception as exc:
            self.ui(self.log, f"Error: {exc}")
            self.ui(self.set_status, f"Error: {exc}")
            self.ui(self.toast, f"Error: {exc}", "error")
        finally:
            self.busy = False
            self.proc = None
            self.ui(self.play_btn.configure, state="normal", text="JUGAR")
            self.ui(self.stop_btn.configure, state="disabled")
            self.ui(self.set_progress, 0)


if __name__ == "__main__":
    try:
        Launcher().mainloop()
    except Exception as exc:
        try:
            from tkinter import messagebox
            messagebox.showerror("AstroLauncher", f"Error inesperado al iniciar:\n{exc}\n\nSoporte en Discord: {DISCORD_URL}")
        except Exception:
            print(f"Error al iniciar AstroLauncher: {exc}")
