#!/usr/bin/env python3
"""
AstroLauncher 4.3.1 — Liquid Glass Edition
Launcher de Minecraft multiplataforma (Windows, macOS y Linux).
Diseño inspirado en Apple Liquid Glass, con icono oficial astrolc.png.
"""
import os
import platform as _platform
import subprocess
import sys
from pathlib import Path

_IS_WINDOWS = _platform.system() == "Windows"
_IS_MACOS = _platform.system() == "Darwin"
_IS_LINUX = not (_IS_WINDOWS or _IS_MACOS)

if _IS_WINDOWS:
    _venv_base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    VENV_DIR = _venv_base / "AstroLauncher" / "venv"
elif _IS_MACOS:
    VENV_DIR = Path.home() / "Library" / "Application Support" / "astrolauncher" / "venv"
else:
    VENV_DIR = Path.home() / ".local" / "share" / "astrolauncher" / "venv"

REQUIREMENTS = ["customtkinter>=5.2.0", "pillow>=10.0.0", "minecraft-launcher-lib>=6.0"]


def _venv_python() -> Path:
    if _IS_WINDOWS:
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def _bootstrap():
    if getattr(sys, "frozen", False):
        return
    try:
        import tkinter  # noqa: F401
    except ImportError:
        if _IS_WINDOWS:
            sys.exit("Falta tkinter. Reinstala Python desde python.org marcando 'tcl/tk and IDLE'.")
        elif _IS_MACOS:
            sys.exit("Falta tkinter. Ejecuta: brew install python-tk")
        else:
            sys.exit("Falta tkinter. Ejecuta: sudo apt install python3-tk python3-venv")

    try:
        import customtkinter  # noqa: F401
        import minecraft_launcher_lib  # noqa: F401
        import PIL  # noqa: F401
        return
    except ImportError:
        pass

    if Path(sys.prefix).resolve() == VENV_DIR.resolve():
        sys.exit("No se pudieron cargar las dependencias desde el entorno virtual.")

    py = _venv_python()
    # Mostrar iniciador Liquid Glass en Tkinter estándar durante la primera instalación
    _install_with_glass_ui(py)

    if _IS_WINDOWS:
        raise SystemExit(subprocess.call([str(py), os.path.abspath(__file__), *sys.argv[1:]]))
    else:
        os.execv(str(py), [str(py), os.path.abspath(__file__), *sys.argv[1:]])


def _install_with_glass_ui(py: Path):
    import threading as _th
    import tkinter as _tk
    from tkinter import ttk as _ttk

    err_holder = {"err": None}
    done_flag = {"done": False}
    status_txt = {"msg": "Preparando entorno Liquid Glass..."}

    def worker():
        try:
            if not py.exists():
                status_txt["msg"] = "Creando entorno virtual de AstroLauncher..."
                import venv
                VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
                venv.create(VENV_DIR, with_pip=True)
            status_txt["msg"] = "Descargando componentes (CustomTkinter, Pillow, Minecraft Lib)..."
            subprocess.check_call(
                [str(py), "-m", "pip", "install", "--upgrade", "pip", *REQUIREMENTS]
            )
        except Exception as exc:
            err_holder["err"] = exc
        finally:
            done_flag["done"] = True

    t = _th.Thread(target=worker, daemon=True)
    t.start()

    try:
        root = _tk.Tk()
        root.title("AstroLauncher · Iniciador")
        root.overrideredirect(True)
        w, h = 480, 220
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
        root.configure(bg="#0b1329")
        try:
            root.attributes("-alpha", 0.96)
            root.attributes("-topmost", True)
        except Exception:
            pass

        outer = _tk.Frame(root, bg="#142244", highlightbackground="#5680c9", highlightthickness=2)
        outer.pack(fill="both", expand=True, padx=2, pady=2)

        _tk.Label(
            outer, text="ASTROLAUNCHER", fg="#f4f8ff", bg="#142244",
            font=("Segoe UI" if _IS_WINDOWS else "Helvetica", 18, "bold")
        ).pack(pady=(32, 4))
        _tk.Label(
            outer, text="LIQUID GLASS EDITION  ·  CONFIGURACIÓN INICIAL",
            fg="#38bdf8", bg="#142244",
            font=("Segoe UI" if _IS_WINDOWS else "Helvetica", 9, "bold")
        ).pack(pady=(0, 18))

        lbl = _tk.Label(
            outer, text=status_txt["msg"], fg="#9bb0d8", bg="#142244",
            font=("Segoe UI" if _IS_WINDOWS else "Helvetica", 10)
        )
        lbl.pack(pady=(0, 14))

        style = _ttk.Style(root)
        style.theme_use("default")
        style.configure(
            "Glass.Horizontal.TProgressbar",
            troughcolor="#0b1329", background="#38bdf8", bordercolor="#2a3f73", thickness=10
        )
        bar = _ttk.Progressbar(
            outer, style="Glass.Horizontal.TProgressbar", mode="indeterminate", length=380
        )
        bar.pack(pady=(0, 20))
        bar.start(12)

        def poll():
            lbl.configure(text=status_txt["msg"])
            if done_flag["done"]:
                bar.stop()
                root.destroy()
            else:
                root.after(100, poll)

        root.after(100, poll)
        root.mainloop()
    except Exception:
        t.join()

    if err_holder["err"] is not None:
        sys.exit(
            f"No se pudo preparar el entorno ({err_holder['err']}).\n"
            "Instala manualmente con: pip install customtkinter pillow minecraft-launcher-lib"
        )


_bootstrap()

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
import tkinter as tk
import traceback
import urllib.error
import urllib.request
import uuid
import webbrowser
import zipfile
from tkinter import filedialog, messagebox
from urllib.parse import quote

import customtkinter as ctk
import minecraft_launcher_lib as mll
from minecraft_launcher_lib.microsoft_account import (
    complete_login, complete_refresh, get_secure_login_data, parse_auth_code_url,
)
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageTk

# Identificador de proceso en Windows para mostrar el icono propio en la barra de tareas
if _IS_WINDOWS:
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "AstroLauncher.LiquidGlass.Minecraft.4"
        )
    except Exception:
        pass

# --------------------------------------------------------------------------- #
#  Paleta Apple Liquid Glass (Cristal refractivo, bordes especulares y luz)
# --------------------------------------------------------------------------- #
BG           = ("#e8f0fe", "#070c1a")   # Fondo base profundo
OVERLAY      = ("#f4f8ff", "#0e172e")   # Panel de cristal principal
OVERLAY_2    = ("#e2ecfc", "#172546")   # Cápsulas / botones / inputs cristal
GLASS_CARD   = ("#ffffff", "#121e3a")   # Tarjetas flotantes Liquid Glass
GLASS_HOVER  = ("#d2e2fb", "#223563")   # Hover iluminado
RAIL         = ("#eaf2ff", "#091022")   # Dock lateral y barra inferior
BORDER       = ("#b5c9e8", "#2d4475")   # Borde especular sutil
BORDER_GLOW  = ("#7dd3fc", "#4d73b8")   # Borde especular brillante
TEXT         = ("#0b132b", "#f4f8ff")   # Texto principal
MUTED        = ("#4a5d80", "#9cb2da")   # Texto secundario cristal
DIM          = ("#7a8fb5", "#6177a3")   # Texto tenue

ACCENT       = "#38bdf8"                # Azul Cian Liquid Glass (Apple)
ACCENT_HOV   = "#7dd3fc"
ACCENT_TXT   = "#041628"
BLUE         = "#6366f1"                # Índigo cósmico
BLUE_HOV     = "#818cf8"
DISCORD_CLR  = "#5865F2"                # Color oficial Discord
DISCORD_HOV  = "#7280ff"
DANGER       = "#f43f5e"
DANGER_HOV   = "#fb7185"
MOSS         = "#10b981"
MOSS_HOV     = "#34d399"
AMBER        = "#f59e0b"
AMBER_HOV    = "#fbbf24"
PURPLE       = "#a855f7"
PURPLE_HOV   = "#c084fc"

SEG_OFF      = ("#dce7f9", "#152242")
SEG_OFF_HOV  = ("#cadbf6", "#1f315c")
SEG_ON       = ACCENT
SEG_ON_HOV   = ACCENT_HOV

PANEL        = OVERLAY
CARD         = GLASS_CARD
RAISED       = OVERLAY_2

FONT = "Segoe UI" if _IS_WINDOWS else ("SF Pro Display" if _IS_MACOS else "Ubuntu")
MONO_FONT = "Consolas" if _IS_WINDOWS else ("Menlo" if _IS_MACOS else "DejaVu Sans Mono")

APP_NAME = "AstroLauncher"
APP_VERSION = "4.3.1"
DISCORD_URL = "https://discord.gg/wPdVN2rhKy"
GITHUB_RELEASES_API = "https://api.github.com/repos/AstroSoftwareMoon/AstroLauncher-Minecraft/releases/latest"
GITHUB_NEWS_API = "https://api.github.com/repos/AstroSoftwareMoon/AstroLauncher-Minecraft/releases?per_page=10"
GITHUB_RELEASES_URL = "https://github.com/AstroSoftwareMoon/AstroLauncher-Minecraft/releases"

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

LAUNCHER_DIR = Path(os.path.abspath(__file__)).resolve().parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", LAUNCHER_DIR)).resolve()


def _resource_path(filename: str) -> Path:
    for base in (BUNDLE_DIR, LAUNCHER_DIR, Path.cwd(), CONFIG_DIR):
        try:
            candidate = base / filename
            if candidate.is_file():
                return candidate
        except Exception:
            pass
    return LAUNCHER_DIR / filename


LOGO_PNG_PATH = _resource_path("astrolc.png")
LOGO_ICO_PATH = _resource_path("astrolc.ico")


def _ensure_ico_file() -> Path:
    """Garantiza que exista astrolc.ico generado desde astrolc.png para Windows."""
    if LOGO_ICO_PATH.is_file():
        return LOGO_ICO_PATH
    if not LOGO_PNG_PATH.is_file():
        return LOGO_ICO_PATH
    for target in (LAUNCHER_DIR / "astrolc.ico", CONFIG_DIR / "astrolc.ico"):
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            img = Image.open(LOGO_PNG_PATH).convert("RGBA")
            img.save(
                target,
                format="ICO",
                sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
            )
            return target
        except Exception:
            continue
    return LOGO_ICO_PATH


_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_BG_NAMES = (
    "fondo.jpg", "fondo.png", "fondo.jpeg", "fondo.webp",
    "background.jpg", "background.png", "background.jpeg", "background.webp",
    "bg.jpg", "bg.png", "bg.jpeg", "bg.webp",
    "wallpaper.jpg", "wallpaper.png", "wallpaper.jpeg", "wallpaper.webp",
)
DEFAULT_REDIRECT = "http://localhost"
MODRINTH = "https://api.modrinth.com/v2"
MOJANG_MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
USER_AGENT = f"AstroLauncher/{APP_VERSION} ({_platform.system()})"
AZURE_PORTAL = "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade"
AZURE_ACCESS_INFO = "https://aka.ms/AppRegInfo"

RAIL_W = 74
BOTTOM_H = 68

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

FALLBACK_VERSIONS = [
    {"id": "1.21.4", "type": "release", "releaseTime": "2024-12-03T10:00:00"},
    {"id": "1.21.3", "type": "release", "releaseTime": "2024-10-23T10:00:00"},
    {"id": "1.21.1", "type": "release", "releaseTime": "2024-08-08T10:00:00"},
    {"id": "1.21", "type": "release", "releaseTime": "2024-06-13T10:00:00"},
    {"id": "1.20.6", "type": "release", "releaseTime": "2024-04-29T10:00:00"},
    {"id": "1.20.4", "type": "release", "releaseTime": "2023-12-07T10:00:00"},
    {"id": "1.20.2", "type": "release", "releaseTime": "2023-09-21T10:00:00"},
    {"id": "1.20.1", "type": "release", "releaseTime": "2023-06-12T10:00:00"},
    {"id": "1.19.4", "type": "release", "releaseTime": "2023-03-14T10:00:00"},
    {"id": "1.19.2", "type": "release", "releaseTime": "2022-08-05T10:00:00"},
    {"id": "1.18.2", "type": "release", "releaseTime": "2022-02-28T10:00:00"},
    {"id": "1.17.1", "type": "release", "releaseTime": "2021-07-06T10:00:00"},
    {"id": "1.16.5", "type": "release", "releaseTime": "2021-01-15T10:00:00"},
    {"id": "1.12.2", "type": "release", "releaseTime": "2017-09-18T10:00:00"},
    {"id": "1.8.9", "type": "release", "releaseTime": "2015-12-09T10:00:00"},
    {"id": "1.7.10", "type": "release", "releaseTime": "2014-05-14T10:00:00"},
]

JVM_PRESETS = {
    "Ninguno": [],
    "Rendimiento (G1)": [
        "-XX:+UseG1GC", "-XX:MaxGCPauseMillis=50", "-XX:+UnlockExperimentalVMOptions",
        "-XX:G1NewSizePercent=20", "-XX:G1ReservePercent=20", "-XX:+DisableExplicitGC",
    ],
    "Aikar (servidores / modpacks)": [
        "-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200",
        "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC", "-XX:+AlwaysPreTouch",
        "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40", "-XX:G1HeapRegionSize=8M",
        "-XX:G1ReservePercent=20", "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
        "-XX:InitiatingHeapOccupancyPercent=15", "-XX:G1MixedGCLiveThresholdPercent=90",
        "-XX:G1RSetUpdatingPauseTimePercent=5", "-XX:SurvivorRatio=32",
        "-XX:+PerfDisableSharedMem", "-XX:MaxTenuringThreshold=1",
    ],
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
    "last_notified_update": "",
}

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
#  Acceso directo en el Escritorio y Menú (Windows, macOS, Linux)
# --------------------------------------------------------------------------- #
def create_desktop_shortcut() -> tuple[bool, str]:
    """Crea un acceso directo en el Escritorio (y menú en Linux) con el icono astrolc."""
    ico_path = _ensure_ico_file()
    png_path = LOGO_PNG_PATH
    target_script = os.path.abspath(__file__)
    frozen = getattr(sys, "frozen", False)
    exe_path = sys.executable

    desktop_candidates = [
        Path.home() / "Desktop",
        Path.home() / "Escritorio",
    ]
    desktop_dir = next((d for d in desktop_candidates if d.is_dir()), desktop_candidates[0])

    try:
        if _IS_WINDOWS:
            ps_cmd = (
                "$WshShell = New-Object -ComObject WScript.Shell; "
                "$desk = $WshShell.SpecialFolders('Desktop'); "
                "$lnk = $WshShell.CreateShortcut((Join-Path $desk 'AstroLauncher.lnk')); "
            )
            if frozen:
                ps_cmd += f"$lnk.TargetPath = '{exe_path}'; "
            else:
                pyw = Path(exe_path).with_name("pythonw.exe")
                runner = str(pyw if pyw.is_file() else Path(exe_path))
                ps_cmd += (
                    f"$lnk.TargetPath = '{runner}'; "
                    f"$lnk.Arguments = '\"{target_script}\"'; "
                )
            ps_cmd += f"$lnk.WorkingDirectory = '{LAUNCHER_DIR}'; "
            if ico_path.is_file():
                ps_cmd += f"$lnk.IconLocation = '{ico_path},0'; "
            ps_cmd += "$lnk.Description = 'AstroLauncher - Minecraft Launcher'; $lnk.Save()"
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                check=True, capture_output=True, text=True, timeout=15
            )
            return True, "Acceso directo creado en el Escritorio (AstroLauncher.lnk)"

        elif _IS_MACOS:
            desktop_dir.mkdir(parents=True, exist_ok=True)
            cmd_file = desktop_dir / "AstroLauncher.command"
            exec_line = f'"{exe_path}"' if frozen else f'python3 "{target_script}"'
            cmd_file.write_text(
                f"#!/bin/bash\ncd \"{LAUNCHER_DIR}\"\n{exec_line} &\n", encoding="utf-8"
            )
            os.chmod(cmd_file, 0o755)
            return True, f"Acceso directo creado en {cmd_file}"

        else:
            icon_str = str(png_path if png_path.is_file() else ico_path)
            exec_line = f'"{exe_path}"' if frozen else f'python3 "{target_script}"'
            entry_text = (
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=AstroLauncher\n"
                "Comment=Minecraft Launcher Liquid Glass\n"
                f"Exec={exec_line}\n"
                f"Path={LAUNCHER_DIR}\n"
                f"Icon={icon_str}\n"
                "Terminal=false\n"
                "StartupWMClass=AstroLauncher\n"
                "Categories=Game;\n"
            )
            apps = Path.home() / ".local" / "share" / "applications"
            apps.mkdir(parents=True, exist_ok=True)
            app_file = apps / "astrolauncher.desktop"
            app_file.write_text(entry_text, encoding="utf-8")
            os.chmod(app_file, 0o755)
            if desktop_dir.is_dir():
                desk_file = desktop_dir / "AstroLauncher.desktop"
                desk_file.write_text(entry_text, encoding="utf-8")
                os.chmod(desk_file, 0o755)
            return True, "Acceso directo creado en el Escritorio y menú de aplicaciones."
    except Exception as exc:
        return False, f"No se pudo crear el acceso directo: {exc}"


if "--install" in sys.argv:
    ok, msg = create_desktop_shortcut()
    print(msg)
    sys.exit(0 if ok else 1)


# --------------------------------------------------------------------------- #
#  Utilidades Multiplataforma
# --------------------------------------------------------------------------- #
def open_path(path) -> None:
    p = str(path)
    try:
        if _IS_WINDOWS:
            os.startfile(p)
        elif _IS_MACOS:
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
    except Exception as exc:
        print(f"[AstroLauncher] No se pudo abrir {p}: {exc}")


def reset_scroll(scrollable_frame) -> None:
    try:
        if hasattr(scrollable_frame, "_parent_canvas"):
            scrollable_frame._parent_canvas.yview_moveto(0.0)
    except Exception:
        pass


def _merge_default_servers(cfg: dict) -> dict:
    if int(cfg.get("servers_version", 0)) >= SERVERS_VERSION:
        return cfg
    servers = cfg.get("servers") or []
    existing = {s.get("address", "").lower() for s in servers}
    for srv in DEFAULT_SERVERS:
        addr = srv["address"].lower()
        if addr not in existing:
            servers.append(dict(srv))
            existing.add(addr)
    cfg["servers"] = servers
    cfg["servers_version"] = SERVERS_VERSION
    return cfg


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    exists = False
    # Migrar config de ~/.config/astrolauncher si estamos en Windows/macOS y existe allí
    legacy_cfg = Path.home() / ".config" / "astrolauncher" / "config.json"
    for candidate in (CONFIG_FILE, legacy_cfg):
        if candidate.is_file():
            try:
                cfg.update(json.loads(candidate.read_text(encoding="utf-8")))
                exists = True
                break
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
    if exists:
        try:
            save_config(cfg)
        except Exception:
            pass
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    if not _IS_WINDOWS:
        try:
            os.chmod(CONFIG_FILE, 0o600)
        except Exception:
            pass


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
                return max(2, int(stat.ullTotalPhys / (1024 ** 3)))
            return 8
        elif _IS_MACOS:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
            return max(2, int(out) // (1024 ** 3))
        else:
            return max(2, int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 ** 3)))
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
    return "0 B"


def fmt_count(n) -> str:
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _release_timestamp(date_value) -> float:
    """Convierte cualquier fecha (datetime o ISO string) a timestamp numérico seguro para ordenar."""
    if not date_value:
        return 0.0
    if isinstance(date_value, (int, float)):
        return float(date_value)
    if isinstance(date_value, datetime.datetime):
        try:
            return float(date_value.timestamp())
        except Exception:
            return 0.0
    s = str(date_value).strip()
    if not s:
        return 0.0
    try:
        dt = datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
        return float(dt.replace(tzinfo=datetime.timezone.utc).timestamp())
    except Exception:
        try:
            dt = datetime.datetime.strptime(s[:10], "%Y-%m-%d")
            return float(dt.replace(tzinfo=datetime.timezone.utc).timestamp())
        except Exception:
            return 0.0


def fmt_version_date(date_value) -> str:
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
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
    )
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
    return bool(re.match(r"\d\dw\d\d", mc_version or "")) or bool(re.match(r"^2\d\.", mc_version or ""))


def parse_address(address: str, default_port: int = 25565):
    address = address.strip()
    if address.count(":") == 1:
        host, port = address.rsplit(":", 1)
        if port.isdigit():
            return host, int(port)
    return address, default_port


# --------------------------------------------------------------------------- #
#  Motor Visual Apple Liquid Glass (PIL Blur, Especularidad y Refracción)
# --------------------------------------------------------------------------- #
def _load_logo_pil(size: tuple[int, int] = (96, 96), rounded: int = 22) -> Image.Image | None:
    if not LOGO_PNG_PATH.is_file():
        return None
    try:
        img = Image.open(LOGO_PNG_PATH).convert("RGBA")
        img = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS)
        if rounded > 0:
            mask = Image.new("L", size, 0)
            draw = ImageDraw.Draw(mask)
            draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=rounded, fill=255)
            out = Image.new("RGBA", size, (0, 0, 0, 0))
            out.paste(img, (0, 0), mask)
            # Borde especular de cristal sobre el icono
            rim = Image.new("RGBA", size, (0, 0, 0, 0))
            rdraw = ImageDraw.Draw(rim)
            rdraw.rounded_rectangle(
                (0, 0, size[0] - 1, size[1] - 1),
                radius=rounded, outline=(160, 220, 255, 130), width=2,
            )
            out = Image.alpha_composite(out, rim)
            return out
        return img
    except Exception:
        return None


def _make_liquid_glass_gradient(w: int, h: int) -> Image.Image:
    """Degradado cósmico Liquid Glass inspirado en Apple y astrolc.png."""
    img = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(8 + 18 * (t ** 1.3))
        g = int(14 + 28 * t)
        b = int(34 + 58 * t)
        img.putpixel((0, y), (r, g, b))
    img = img.resize((w, h), Image.Resampling.BICUBIC)
    return img


def _find_background_file() -> Path | None:
    for d in (LAUNCHER_DIR, BUNDLE_DIR, Path.cwd(), CONFIG_DIR):
        try:
            if not d.is_dir():
                continue
            for name in _BG_NAMES:
                p = d / name
                if p.is_file():
                    return p
        except Exception:
            pass
    if LOGO_PNG_PATH.is_file():
        return LOGO_PNG_PATH
    return None


def _draw_frosted_glass_box(
    base_rgb: Image.Image,
    box: tuple[int, int, int, int],
    radius: int = 22,
    blur_radius: int = 20,
    tint: tuple[int, int, int, int] = (18, 30, 62, 165),
    rim_color: tuple[int, int, int, int] = (145, 205, 255, 115),
) -> Image.Image:
    """Dibuja un panel Liquid Glass real (desenfoque gaussiano + refracción + borde especular)."""
    x1, y1, x2, y2 = box
    w, h = base_rgb.size
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    if x2 <= x1 + 4 or y2 <= y1 + 4:
        return base_rgb

    crop = base_rgb.crop((x1, y1, x2, y2)).filter(ImageFilter.GaussianBlur(blur_radius))
    crop = ImageEnhance.Brightness(crop).enhance(1.08)
    crop_rgba = crop.convert("RGBA")

    overlay = Image.new("RGBA", crop_rgba.size, tint)
    # Brillo diagonal superior estilo Apple Liquid Glass
    grad = Image.new("RGBA", crop_rgba.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    bw, bh = crop_rgba.size
    for row in range(min(bh // 2, 60)):
        alpha = int(38 * (1.0 - row / max(1, min(bh // 2, 60))))
        gdraw.line([(0, row), (bw, row)], fill=(210, 235, 255, alpha))

    glass_patch = Image.alpha_composite(crop_rgba, overlay)
    glass_patch = Image.alpha_composite(glass_patch, grad)

    mask = Image.new("L", (bw, bh), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle((0, 0, bw - 1, bh - 1), radius=radius, fill=255)

    out = base_rgb.convert("RGBA")
    out.paste(glass_patch, (x1, y1), mask)

    rim = Image.new("RGBA", out.size, (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(rim)
    rdraw.rounded_rectangle((x1, y1, x2 - 1, y2 - 1), radius=radius, outline=rim_color, width=2)
    out = Image.alpha_composite(out, rim)
    return out.convert("RGB")


def _prepare_background(w: int, h: int) -> tuple[Image.Image, Path | None]:
    path = _find_background_file()
    if path is not None:
        try:
            img = Image.open(path).convert("RGBA")
            base = Image.new("RGB", img.size, (7, 12, 26))
            base.paste(img, mask=img.split()[-1])
            fitted = ImageOps.fit(base, (w, h), method=Image.Resampling.LANCZOS)
            # Si es el logo astrolc.png, aplicamos un sutil velo atmosférico Liquid Glass
            if path.name.lower() == "astrolc.png":
                ambient = fitted.filter(ImageFilter.GaussianBlur(24))
                ambient = ImageEnhance.Brightness(ambient).enhance(0.55)
                center_h = int(min(w, h) * 0.72)
                logo_center = ImageOps.fit(base, (center_h, center_h), method=Image.Resampling.LANCZOS)
                ambient.paste(
                    logo_center,
                    ((w - center_h) // 2 - 30, max(16, (h - center_h) // 2 - 24)),
                )
                fitted = Image.blend(fitted.filter(ImageFilter.GaussianBlur(10)), ambient, 0.65)
                fitted = ImageEnhance.Brightness(fitted).enhance(0.82)
            # Añadir halo Liquid Glass en las zonas de paneles flotantes
            fitted = _draw_frosted_glass_box(
                fitted, (24, 24, 670, 218), radius=24, blur_radius=22,
                tint=(14, 24, 50, 175), rim_color=(125, 211, 252, 110),
            )
            return fitted, path
        except Exception as exc:
            print(f"[AstroLauncher] No se pudo abrir {path}: {exc}")
    return _make_liquid_glass_gradient(w, h), None


# ---------------------------------------------------------------- Modrinth --
def _modrinth_search(query: str, kind: str, version: str, loader: str = None,
                     sort_index: str = "relevance", limit: int = 20,
                     use_version: bool = True) -> list:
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
            raise RuntimeError("Este modpack usa un loader no soportado.")
        inst.mkdir(parents=True, exist_ok=True)
        base = inst.resolve()
        files = [f for f in index.get("files", [])
                 if (f.get("env") or {}).get("client") != "unsupported"]
        for i, f in enumerate(files, 1):
            dest = (inst / f["path"]).resolve()
            if base not in dest.parents:
                raise RuntimeError(f"Ruta no válida: {f['path']}")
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
        hs = (b"\x00" + _varint(765) + _varint(len(host.encode())) + host.encode()
              + struct.pack(">H", port) + _varint(1))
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
            e.get("text", "") if isinstance(e, dict) else str(e) for e in desc.get("extra", [])
        )
    else:
        text = str(desc)
    text = re.sub(r"§.", "", text).replace("\n", " ").strip()
    players = j.get("players", {})
    return {"motd": text, "online": players.get("online", 0), "max": players.get("max", 0),
            "version": j.get("version", {}).get("name", "?"), "ms": ms}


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


def mojang_get_profile(token: str) -> dict:
    data = http_get("https://api.minecraftservices.com/minecraft/profile",
                    timeout=15, headers={"Authorization": f"Bearer {token}"})
    return json.loads(data)


def mojang_get_capes(token: str):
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
                 "Content-Type": "application/json", "User-Agent": USER_AGENT})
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
        if exc.code not in (204, 200):
            raise RuntimeError(f"Mojang respondió {exc.code}")




# --------------------------------------------------------------------------- #
#  Motor de Skins (Cabeza 2D Completa + Inyección de Skin dentro del Juego)
# --------------------------------------------------------------------------- #
def fetch_skin_bytes(username: str, timeout: int = 8) -> bytes:
    urls = [
        f"https://mc-heads.net/skin/{quote(username)}",
        f"https://minotar.net/skin/{quote(username)}",
    ]
    last_err = None
    for url in urls:
        try:
            data = http_get(url, timeout=timeout)
            if data and len(data) > 100:
                return data
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"No se pudo descargar la skin de {username}: {last_err}")


def _make_default_steve_skin() -> Image.Image:
    """Genera una textura 64x64 válida por defecto si no hay conexión."""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Cabeza (8,8)-(16,16)
    draw.rectangle((8, 8, 15, 15), fill=(185, 138, 108, 255))
    draw.rectangle((8, 8, 15, 10), fill=(74, 50, 34, 255))
    draw.point([(9, 12), (14, 12)], fill=(255, 255, 255, 255))
    draw.point([(10, 12), (13, 12)], fill=(68, 58, 132, 255))
    draw.rectangle((11, 14, 12, 14), fill=(115, 72, 56, 255))
    # Torso y extremidades básicas
    draw.rectangle((20, 20, 27, 31), fill=(0, 155, 175, 255))
    draw.rectangle((44, 20, 47, 31), fill=(185, 138, 108, 255))
    draw.rectangle((36, 52, 39, 63), fill=(185, 138, 108, 255))
    draw.rectangle((4, 20, 7, 31), fill=(60, 68, 150, 255))
    draw.rectangle((20, 52, 23, 63), fill=(60, 68, 150, 255))
    return img


def convert_skin_to_64x64(img: Image.Image) -> Image.Image:
    """Convierte skins clásicas 64x32 al formato moderno 64x64 sin perder capas."""
    img = img.convert("RGBA")
    if img.width == 64 and img.height == 64:
        return img
    if img.width == 64 and img.height == 32:
        out = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        out.paste(img, (0, 0))
        # Copiar pierna derecha a izquierda y brazo derecho a izquierdo
        rleg = img.crop((0, 16, 16, 32))
        rarm = img.crop((40, 16, 56, 32))
        out.paste(rleg, (16, 48))
        out.paste(rarm, (32, 48))
        return out
    return img.resize((64, 64), Image.Resampling.NEAREST)


def extract_skin_head_badge(
    skin_or_head: Image.Image, out_size: int = 48, theme: str = "dark"
) -> Image.Image:
    """
    Extrae la cabeza 8x8 COMPLETA + capa de pelo/casco (hat) desde la textura de skin
    y la dibuja con borde cian anti-aliasing sobre el color exacto del panel (0 esquinas negras).
    """
    raw = skin_or_head.convert("RGBA")
    w, h = raw.size
    if (w == 64 and h in (32, 64)) or (w >= 64 and w in (h, h * 2)):
        scale_f = w // 64
        face = raw.crop((8 * scale_f, 8 * scale_f, 16 * scale_f, 16 * scale_f))
        hat = raw.crop((40 * scale_f, 8 * scale_f, 48 * scale_f, 16 * scale_f))
        head_8 = Image.new("RGBA", face.size, (0, 0, 0, 0))
        head_8.alpha_composite(face)
        head_8.alpha_composite(hat)
    else:
        head_8 = raw

    bg_rgb = (234, 242, 255, 255) if str(theme).lower() == "light" else (9, 16, 34, 255)
    inner_rgb = (218, 232, 252, 255) if str(theme).lower() == "light" else (18, 30, 58, 255)
    rim_rgb = (56, 189, 248, 255)

    # Super-sampling 2x para que el borde redondeado no tenga dientes de sierra ni esquinas negras
    ss = 2
    big = out_size * ss
    canvas = Image.new("RGBA", (big, big), bg_rgb)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        (2, 2, big - 3, big - 3), radius=10 * ss, fill=inner_rgb, outline=rim_rgb, width=2 * ss
    )
    badge = canvas.resize((out_size, out_size), Image.Resampling.LANCZOS)

    # La cabeza 8x8 es cuadrada: la colocamos íntegra en el interior sin recortar ni un solo píxel
    head_px = out_size - 10
    head_scaled = head_8.resize((head_px, head_px), Image.Resampling.NEAREST)
    offset = (out_size - head_px) // 2
    badge.alpha_composite(head_scaled, (offset, offset))
    return badge


def ensure_user_skin_file(username: str, skin_path_str: str = "") -> Path:
    """Garantiza que exista un archivo PNG con la skin del usuario o la descarga automáticamente."""
    SKINS_DIR.mkdir(parents=True, exist_ok=True)
    if skin_path_str:
        p = Path(skin_path_str)
        if p.is_file():
            return p
    user_clean = safe_name(username or "Steve")
    cached = SKINS_DIR / f"{user_clean}.png"
    if cached.is_file():
        return cached
    try:
        raw = fetch_skin_bytes(username or "Steve", timeout=8)
        cached.write_bytes(raw)
        return cached
    except Exception:
        fallback = SKINS_DIR / "_default_steve.png"
        if not fallback.is_file():
            _make_default_steve_skin().save(fallback, format="PNG")
        return fallback


def _java_uuid_hash(u: uuid.UUID) -> int:
    msb = (u.int >> 64) & 0xFFFFFFFFFFFFFFFF
    lsb = u.int & 0xFFFFFFFFFFFFFFFF
    hilo = msb ^ lsb
    hi = (hilo >> 32) & 0xFFFFFFFF
    lo = hilo & 0xFFFFFFFF
    h = hi ^ lo
    if h >= 0x80000000:
        h -= 0x100000000
    return h


def offline_uuid_for_variant(name: str, variant: str = "classic") -> str:
    """
    Genera un UUID offline determinista cuyo hash en Java selecciona el modelo de brazos
    correcto en Minecraft (classic = 4px wide / Steve, slim = 3px / Alex).
    """
    want_slim = str(variant).lower() == "slim"
    for salt in range(128):
        seed = f"OfflinePlayer:{name}" if salt == 0 else f"OfflinePlayer:{name}:{salt}"
        digest = bytearray(hashlib.md5(seed.encode("utf-8")).digest())
        digest[6] = (digest[6] & 0x0F) | 0x30
        digest[8] = (digest[8] & 0x3F) | 0x80
        u = uuid.UUID(bytes=bytes(digest))
        h = _java_uuid_hash(u)
        is_slim_legacy = (h & 1) == 1
        is_slim_modern = (h % 18) < 9
        if is_slim_legacy == want_slim and is_slim_modern == want_slim:
            return str(u)
    return offline_uuid(name)


def _pack_format_for_version(mc_ver: str) -> int:
    v = str(mc_ver or "")
    if v.startswith("1.21.4") or v.startswith("1.21.5") or v.startswith("25w") or v.startswith("26."):
        return 46
    if v.startswith("1.21.2") or v.startswith("1.21.3"):
        return 42
    if v.startswith("1.21"):
        return 34
    if v.startswith("1.20.5") or v.startswith("1.20.6"):
        return 32
    if v.startswith("1.20.3") or v.startswith("1.20.4"):
        return 22
    if v.startswith("1.20.2"):
        return 18
    if v.startswith("1.20"):
        return 15
    if v.startswith("1.19.4"):
        return 13
    if v.startswith("1.19.3"):
        return 12
    if v.startswith("1.19"):
        return 9
    if v.startswith("1.18"):
        return 8
    if v.startswith("1.17"):
        return 7
    if v.startswith("1.16.2") or v.startswith("1.16.3") or v.startswith("1.16.4") or v.startswith("1.16.5"):
        return 6
    if v.startswith("1.15") or v.startswith("1.16"):
        return 5
    if v.startswith("1.13") or v.startswith("1.14"):
        return 4
    if v.startswith("1.11") or v.startswith("1.12"):
        return 3
    if v.startswith("1.9") or v.startswith("1.10"):
        return 2
    return 1


def inject_skin_for_game(cfg: dict, mc_ver: str, game_dir: Path) -> None:
    """
    Inyecta automáticamente la skin seleccionada o del jugador offline como ResourcePack
    activo ('AstroSkinPack') en la instancia y lo habilita en options.txt para que la skin
    se vea dentro del juego en cualquier versión de Minecraft (1.7.10 a 1.21.4+).
    """
    user = (cfg.get("username") or "Steve").strip() or "Steve"
    skin_file = ensure_user_skin_file(user, cfg.get("skin_path", ""))
    raw_img = Image.open(skin_file).convert("RGBA")
    skin_64 = convert_skin_to_64x64(raw_img)
    skin_32 = raw_img.crop((0, 0, 64, 32)) if raw_img.width == 64 else skin_64.crop((0, 0, 64, 32))

    pack_dir = game_dir / "resourcepacks" / "AstroSkinPack"
    entity_dir = pack_dir / "assets" / "minecraft" / "textures" / "entity"
    wide_dir = entity_dir / "player" / "wide"
    slim_dir = entity_dir / "player" / "slim"
    wide_dir.mkdir(parents=True, exist_ok=True)
    slim_dir.mkdir(parents=True, exist_ok=True)

    pf = _pack_format_for_version(mc_ver)
    mcmeta = {
        "pack": {
            "pack_format": pf,
            "supported_formats": {"min_inclusive": 1, "max_inclusive": 99},
            "description": f"Skin de {user} (AstroLauncher)",
        }
    }
    (pack_dir / "pack.mcmeta").write_text(json.dumps(mcmeta, indent=2), encoding="utf-8")

    try:
        extract_skin_head_badge(skin_64, out_size=64).save(pack_dir / "pack.png", format="PNG")
    except Exception:
        pass

    # En 1.7.10 o anterior steve.png era 64x32; en 1.8+ es 64x64
    is_17_or_older = str(mc_ver).startswith(("1.7", "1.6", "1.5", "1.4", "1.3", "1.2", "1.1", "1.0", "b1.", "a1."))
    legacy_target = skin_32 if is_17_or_older else skin_64
    legacy_target.save(entity_dir / "steve.png", format="PNG")
    skin_64.save(entity_dir / "alex.png", format="PNG")

    # En 1.19.3+ (1.20.x, 1.21.x) Minecraft elige entre 9 skins por defecto en wide/ y slim/
    default_names = ("steve", "alex", "ari", "efe", "kai", "makena", "noor", "sunny", "zuri")
    buf = io.BytesIO()
    skin_64.save(buf, format="PNG")
    png_bytes = buf.getvalue()
    for dname in default_names:
        (wide_dir / f"{dname}.png").write_bytes(png_bytes)
        (slim_dir / f"{dname}.png").write_bytes(png_bytes)

    # Activar automáticamente AstroSkinPack en options.txt de la instancia
    opts_file = game_dir / "options.txt"
    pack_entry = '"AstroSkinPack"' if pf <= 3 else '"file/AstroSkinPack"'
    lines = []
    if opts_file.is_file():
        try:
            lines = opts_file.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            lines = []

    found_rp = False
    found_inc = False
    new_lines = []
    for line in lines:
        if line.startswith("resourcePacks:"):
            found_rp = True
            val = line.split(":", 1)[1].strip()
            try:
                arr = json.loads(val)
                if not isinstance(arr, list):
                    arr = ["vanilla"]
            except Exception:
                arr = ["vanilla"]
            if "vanilla" not in arr:
                arr.insert(0, "vanilla")
            clean_entry = pack_entry.strip('"')
            if clean_entry not in arr and "AstroSkinPack" not in arr and "file/AstroSkinPack" not in arr:
                arr.append(clean_entry)
            new_lines.append("resourcePacks:" + json.dumps(arr))
        elif line.startswith("incompatibleResourcePacks:"):
            found_inc = True
            val = line.split(":", 1)[1].strip()
            try:
                arr = json.loads(val)
                if not isinstance(arr, list):
                    arr = []
            except Exception:
                arr = []
            clean_entry = pack_entry.strip('"')
            if clean_entry not in arr:
                arr.append(clean_entry)
            new_lines.append("incompatibleResourcePacks:" + json.dumps(arr))
        else:
            new_lines.append(line)

    if not found_rp:
        new_lines.append(f'resourcePacks:["vanilla",{pack_entry}]')
    if not found_inc:
        new_lines.append(f"incompatibleResourcePacks:[{pack_entry}]")
    opts_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def java_info(java_path: str = "") -> str:
    out = subprocess.run([java_path or "java", "-version"], capture_output=True, text=True,
                         timeout=15)
    return (out.stderr or out.stdout).strip()


# --------------------------------------------------------------------------- #
#  Configuración, Paleta y Helpers sin Esquinas Negras (Zero Black Corners)
# --------------------------------------------------------------------------- #
SIDEBAR_BG = RAIL
MONO = MONO_FONT
DISCORD_INVITE_URL = DISCORD_URL
DEFAULT_BG = _resource_path("fondo.jpg") if _resource_path("fondo.jpg").is_file() else LOGO_PNG_PATH
DEFAULT_MC_DIR = Path.home() / ".astrolauncher"
APP_DIR = CONFIG_DIR
MS_CLIENT_ID = os.environ.get("ASTRO_MS_CLIENT_ID", "")
MS_REDIRECT = DEFAULT_REDIRECT
DEFAULT_GC_ARGS = JVM_PRESETS["Rendimiento (G1)"]
MODRINTH_SORTS = {
    "Relevancia": "relevance",
    "Descargas": "downloads",
    "Actualizados": "updated",
    "Nuevos": "newest",
}

FALLBACK_VERSION_META = [
    v if isinstance(v, dict) else {"id": str(v), "type": "release", "releaseTime": ""}
    for v in FALLBACK_VERSIONS
]
FALLBACK_VERSIONS = [v["id"] for v in FALLBACK_VERSION_META]

for _k, _v in list(CONTENT_TYPES.items()):
    _v.setdefault("folder", _v.get("dir"))
CONTENT_TYPES.setdefault(
    "Data Packs", {"folder": None, "dir": None, "ext": ".zip", "mr": "datapack", "loader": False}
)

open_folder = open_path
fmt_playtime = fmt_time


def safe_name(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(s)).strip("_") or "perfil"


def apply_palette(theme: str = "dark") -> None:
    ctk.set_appearance_mode("Light" if str(theme).lower() == "light" else "Dark")


def load_cfg() -> dict:
    cfg = load_config()
    cfg.setdefault("active_profile", cfg.get("selected_profile", "Principal"))
    if cfg["active_profile"] not in cfg["profiles"]:
        cfg["active_profile"] = next(iter(cfg["profiles"]))
    cfg.setdefault("minecraft_dir", cfg.get("root_dir", str(DEFAULT_MC_DIR)))
    cfg.setdefault("ms_account", None)
    cfg.setdefault("close_action", "keep")
    cfg.setdefault("bg_blur", 0.5)
    cfg.setdefault("bg_dim", 0.88)
    if cfg.get("bg_blur") == 2.0 and cfg.get("bg_dim") == 0.72:
        cfg["bg_blur"] = 0.5
        cfg["bg_dim"] = 0.88
    bg_cur = str(cfg.get("background_image", "")).strip()
    if not bg_cur or not Path(bg_cur).is_file() or Path(bg_cur).name.lower() in ("astrolc.png", "fondo.jpg"):
        cfg["background_image"] = str(DEFAULT_BG)
    for p in cfg["profiles"].values():
        if not p.get("version"):
            p["version"] = FALLBACK_VERSIONS[0]
        p.setdefault("playtime_seconds", int(p.get("playtime_s", 0)))
        if not p.get("width"):
            p["width"] = 1280
        if not p.get("height"):
            p["height"] = 720
    return cfg


def save_cfg(cfg: dict) -> None:
    cfg["selected_profile"] = cfg.get("active_profile", "Principal")
    cfg["root_dir"] = cfg.get("minecraft_dir", str(DEFAULT_MC_DIR))
    save_config(cfg)


def active_profile(cfg: dict) -> dict:
    name = cfg.get("active_profile", "Principal")
    if name not in cfg["profiles"]:
        name = next(iter(cfg["profiles"]))
        cfg["active_profile"] = name
    return cfg["profiles"][name]


def profile_dir(cfg: dict, name: str = None) -> Path:
    pname = name or cfg.get("active_profile", "Principal")
    mc = Path(cfg.get("minecraft_dir") or DEFAULT_MC_DIR)
    d = mc / "instances" / safe_name(pname)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _resolve_fg(widget):
    """
    Obtiene el color sólido real del contenedor padre para asignarlo a bg_color,
    evitando que CustomTkinter pinte esquinas negras (#070c1a) en widgets redondeados.
    """
    w = widget
    while w is not None:
        try:
            fg = w.cget("fg_color")
            if fg and fg != "transparent":
                return fg
        except Exception:
            pass
        w = getattr(w, "master", None)
    return SIDEBAR_BG


def w_box(parent, **kw):
    """Contenedor interno sin esquinas negras (hereda fg_color sólido del padre y corner_radius=0)."""
    fg = kw.pop("fg_color", None)
    if fg is None or fg == "transparent":
        fg = _resolve_fg(parent)
    kw.setdefault("corner_radius", 0)
    kw.setdefault("border_width", 0)
    kw.setdefault("bg_color", _resolve_fg(parent))
    return ctk.CTkFrame(parent, fg_color=fg, **kw)


def w_label(parent, text, size=13, bold=False, color=TEXT, **kw):
    kw.pop("border_width", None)
    kw.pop("border_color", None)
    if kw.get("fg_color") in (None, "transparent"):
        kw["fg_color"] = _resolve_fg(parent)
    kw.setdefault("bg_color", _resolve_fg(parent))
    return ctk.CTkLabel(parent, text=text, text_color=color,
                        font=(FONT, size, "bold" if bold else "normal"), **kw)


def w_button(parent, text, command, kind="ghost", **kw):
    styles = {
        "main":    (ACCENT, ACCENT_HOV, ACCENT_TXT, 0, BORDER_GLOW),
        "ghost":   (OVERLAY_2, GLASS_HOVER, TEXT, 1, BORDER),
        "blue":    (BLUE, BLUE_HOV, "#ffffff", 0, BLUE_HOV),
        "discord": (DISCORD_CLR, DISCORD_HOV, "#ffffff", 0, DISCORD_HOV),
        "danger":  (DANGER, DANGER_HOV, "#ffffff", 0, DANGER_HOV),
        "moss":    (MOSS, MOSS_HOV, "#04240f", 0, MOSS_HOV),
        "amber":   (AMBER, AMBER_HOV, "#221800", 0, AMBER_HOV),
        "purple":  (PURPLE, PURPLE_HOV, "#ffffff", 0, PURPLE_HOV),
    }
    fg, hv, tc, bw, bc = styles.get(kind, styles["ghost"])
    kw.setdefault("height", 38)
    kw.setdefault("corner_radius", 12)
    kw.setdefault("border_width", bw)
    kw.setdefault("bg_color", _resolve_fg(parent))
    if bw:
        kw.setdefault("border_color", bc)
    return ctk.CTkButton(
        parent, text=text, command=command, fg_color=fg, hover_color=hv,
        text_color=tc, font=(FONT, 13, "bold" if kind in ("main", "discord") else "normal"),
        **kw
    )


def w_entry(parent, width=420, **kw):
    kw.setdefault("bg_color", _resolve_fg(parent))
    return ctk.CTkEntry(
        parent, width=width, height=38, font=(FONT, 13),
        fg_color=OVERLAY_2, border_color=BORDER, border_width=1,
        text_color=TEXT, corner_radius=12, **kw
    )


def w_card(parent, **kw):
    kw.setdefault("fg_color", GLASS_CARD)
    kw.setdefault("bg_color", _resolve_fg(parent))
    kw.setdefault("corner_radius", 16)
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", BORDER)
    return ctk.CTkFrame(parent, **kw)


def w_segmented(parent, values, command, text_color=None):
    return ctk.CTkSegmentedButton(
        parent, values=values, command=command, font=(FONT, 12, "bold"), height=36,
        corner_radius=12, bg_color=_resolve_fg(parent),
        fg_color=SEG_OFF,
        selected_color=SEG_ON, selected_hover_color=SEG_ON_HOV,
        unselected_color=SEG_OFF, unselected_hover_color=SEG_OFF_HOV,
        text_color=text_color or TEXT,
    )


def w_menu(parent, values, command, width=190):
    return ctk.CTkOptionMenu(
        parent, values=values, command=command, width=width, height=36, font=(FONT, 13),
        corner_radius=12, bg_color=_resolve_fg(parent),
        fg_color=OVERLAY_2, button_color=OVERLAY_2, button_hover_color=GLASS_HOVER,
        text_color=TEXT,
        dropdown_fg_color=OVERLAY, dropdown_text_color=TEXT,
        dropdown_hover_color=OVERLAY_2, dropdown_font=(FONT, 12),
    )


def w_switch(parent, text, **kw):
    kw.setdefault("bg_color", _resolve_fg(parent))
    return ctk.CTkSwitch(
        parent, text=text, font=(FONT, 13), text_color=TEXT,
        progress_color=kw.pop("progress_color", ACCENT),
        button_color=kw.pop("button_color", "#ffffff"), **kw
    )


def w_scroll(parent, **kw) -> ctk.CTkScrollableFrame:
    kw.setdefault("fg_color", GLASS_CARD)
    kw.setdefault("bg_color", _resolve_fg(parent))
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", BORDER)
    kw.setdefault("corner_radius", 16)
    sf = ctk.CTkScrollableFrame(parent, **kw)
    enable_fast_scroll(sf)
    return sf


# --------------------------------------------------------------------------- #
#  Rueda del Ratón Ultra-Rápida en todos los Selectores y Listas
# --------------------------------------------------------------------------- #
_FAST_SCROLL_FRAMES: list[ctk.CTkScrollableFrame] = []
_SCROLL_HOOK_INSTALLED = False


def enable_fast_scroll(sf: ctk.CTkScrollableFrame, step_px: int = 115) -> None:
    """Multiplica la velocidad de desplazamiento con la ruedita del ratón."""
    global _SCROLL_HOOK_INSTALLED
    try:
        canvas = sf._parent_canvas
        canvas.configure(yscrollincrement=1)
        sf._fast_step_px = step_px
        if sf not in _FAST_SCROLL_FRAMES:
            _FAST_SCROLL_FRAMES.append(sf)
        on_scroll_cb = getattr(sf, "_on_fast_scroll_bottom", None)

        def _do_scroll(units: int):
            try:
                if not canvas.winfo_exists():
                    return
                # Evitar hacer scroll si el contenido cabe entero sin barra
                top, bot = canvas.yview()
                if top <= 0.0 and bot >= 1.0:
                    return
                canvas.yview_scroll(units * getattr(sf, "_fast_step_px", 115), "units")
                cb = getattr(sf, "_on_fast_scroll_bottom", None)
                if cb and canvas.yview()[1] >= 0.80:
                    cb()
            except Exception:
                pass

        sf._do_fast_scroll = _do_scroll

        if not _SCROLL_HOOK_INSTALLED:
            _SCROLL_HOOK_INSTALLED = True
            root = sf.winfo_toplevel()

            def _find_target_sf(widget):
                w = widget
                while w is not None:
                    for candidate in _FAST_SCROLL_FRAMES:
                        if w is candidate or w is getattr(candidate, "_parent_canvas", None):
                            return candidate
                    w = getattr(w, "master", None)
                return None

            def _global_wheel(event):
                target = _find_target_sf(event.widget)
                if target is None:
                    return
                if getattr(event, "num", None) == 4:
                    direction = -1
                elif getattr(event, "num", None) == 5:
                    direction = 1
                else:
                    delta = getattr(event, "delta", 0)
                    if delta == 0:
                        return
                    direction = -1 if delta > 0 else 1
                target._do_fast_scroll(direction)
                return "break"

            root.bind_all("<MouseWheel>", _global_wheel, add=False)
            root.bind_all("<Button-4>", _global_wheel, add=False)
            root.bind_all("<Button-5>", _global_wheel, add=False)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
#  Notificaciones Flotantes (Toast Liquid Glass sin esquinas negras)
# --------------------------------------------------------------------------- #
class Toast(ctk.CTkToplevel):
    def __init__(self, master, message, kind="info", duration=2600):
        super().__init__(master)
        self.overrideredirect(True)
        try:
            self.attributes("-topmost", True)
            self.attributes("-alpha", 0.96)
        except Exception:
            pass
        colors = {
            "info": ("#0e172e", ACCENT, "✦"),
            "success": ("#0e172e", MOSS, "✓"),
            "error": ("#0e172e", DANGER, "✕"),
            "warning": ("#0e172e", AMBER, "⚠"),
        }
        bg, accent, icon = colors.get(kind, colors["info"])
        self.configure(fg_color=bg)
        frame = ctk.CTkFrame(
            self, fg_color=bg, bg_color=bg, border_width=2, border_color=accent, corner_radius=0
        )
        frame.pack(fill="both", expand=True)
        ctk.CTkLabel(frame, text=icon, font=(FONT, 18, "bold"), fg_color=bg,
                     text_color=accent).pack(side="left", padx=(18, 8), pady=12)
        ctk.CTkLabel(frame, text=message, font=(FONT, 13), fg_color=bg, text_color="#f4f8ff",
                     wraplength=340, justify="left").pack(side="left", padx=(0, 20), pady=12)
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"+{sw - w - 40}+{sh - h - 100}")
        self.after(duration, self.destroy)


def _draw_panel_glass_on_image(
    base_rgb: Image.Image,
    box: tuple[int, int, int, int],
    radius: int = 20,
    theme: str = "dark",
    glow: bool = True,
) -> Image.Image:
    """
    Dibuja un panel redondeado anti-aliasing directamente sobre fondo.jpg con el mismo
    color interior que el CTkFrame (corner_radius=0), eliminando el 100% de esquinas negras.
    """
    x1, y1, x2, y2 = box
    w, h = base_rgb.size
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    bw, bh = x2 - x1, y2 - y1
    if bw <= 8 or bh <= 8:
        return base_rgb

    is_light = str(theme).lower() == "light"
    fill_rgba = (234, 242, 255, 255) if is_light else (9, 16, 34, 255)
    rim_rgba = (56, 189, 248, 220) if glow else ((181, 201, 232, 200) if is_light else (45, 68, 117, 220))

    # Renderizado 2x supersampled en la región del panel para bordes curvos perfectos
    ss = 2
    patch = base_rgb.crop((x1, y1, x2, y2)).convert("RGBA").resize((bw * ss, bh * ss), Image.Resampling.BILINEAR)
    overlay = Image.new("RGBA", (bw * ss, bh * ss), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.rounded_rectangle(
        (2, 2, bw * ss - 3, bh * ss - 3),
        radius=radius * ss,
        fill=fill_rgba,
        outline=rim_rgba,
        width=2 * ss,
    )
    merged = Image.alpha_composite(patch, overlay).resize((bw, bh), Image.Resampling.LANCZOS)
    out = base_rgb.copy()
    out.paste(merged.convert("RGB"), (x1, y1))
    return out


# --------------------------------------------------------------------------- #
#  Ventana Principal (Apple Liquid Glass Edition · Sin Esquinas Negras)
# --------------------------------------------------------------------------- #
class Launcher(ctk.CTk):
    TYPE_COLORS = {
        "release": (ACCENT, "Release", ACCENT_TXT),
        "snapshot": (AMBER, "Snapshot", "#221800"),
        "old_beta": (PURPLE, "Beta", "#ffffff"),
        "old_alpha": (DANGER, "Alpha", "#ffffff"),
    }
    VER_PAGE_SIZE = 60

    def __init__(self):
        super().__init__()
        self.cfg = load_cfg()
        apply_palette(self.cfg.get("theme", "dark"))

        self.title(f"{APP_NAME} · Liquid Glass")
        self.geometry("1240x780")
        self.minsize(1060, 680)
        self.configure(fg_color=BG)

        # Icono de ventana y barra de tareas (astrolc.png / astrolc.ico)
        self._tk_icon_imgs = []
        self._apply_window_icon(self)
        self.after(200, lambda: self._apply_window_icon(self))
        self.after(600, lambda: self._apply_window_icon(self))

        self.versions = list(FALLBACK_VERSIONS)
        self._version_meta = list(FALLBACK_VERSION_META)
        self._installed_ids = set()
        self.fabric_versions = []
        self.Busy = False
        self._icon_refs = []
        self._skin_photo = None
        self._avatar_photo = None
        self._rail_logo_ctk = None
        self._console_open = False
        self._ver_panel_open = False
        self._prof_panel_open = False
        self._folder_panel_open = False
        self._ver_target_callback = None
        self._ver_filter = "Release" if not self.cfg.get("show_snapshots") else "Todas"
        self._ver_search_text = ""
        self._ver_filtered_cache = []
        self._ver_shown_count = 0
        self._ver_more_btn = None
        self._ver_search_job = None
        self._news_loading = False
        self._updates_checking = False

        self._bg_src = None
        self._bg_base_fitted = None
        self._bg_ctk = None
        self._bg_size = (0, 0)
        self._resize_job = None

        self._bg_label = ctk.CTkLabel(self, text="", fg_color=BG)
        self._bg_label.place(x=0, y=0, relwidth=1, relheight=1)
        self._load_bg()
        self._draw_bg(1240, 780)
        self.bind("<Configure>", self._on_resize)

        self._build_right_rail()
        self._build_top_avatar()

        self.pages = {}
        self.current_page = None
        self._build_play()
        self._build_installed_versions()
        self._build_news()
        self._build_profiles()
        self._build_mods()
        self._build_worlds()
        self._build_servers()
        self._build_account()
        self._build_skins()
        self._build_logs()
        self._build_settings()
        self._build_inline_popups()

        self.bind("<F5>", lambda e: self._refresh_current_page())
        self.bind("<Control-p>", lambda e: self.play())
        self.bind("<Escape>", lambda e: self._on_escape())

        self.show_page("play")
        self.refresh_versions()
        self._load_avatar_image()
        self.after(60, self._redraw_bg_panels)
        self.after(220, self._redraw_bg_panels)
        self.after(1800, lambda: self.check_for_updates(manual=False))

    def _on_escape(self):
        if self._ver_panel_open or self._prof_panel_open or self._folder_panel_open:
            self._close_inline_popups()
        else:
            self.show_page("play")

    def _apply_window_icon(self, win=None):
        target = win or self
        try:
            ico_path = _ensure_ico_file()
            if sys.platform == "win32" and ico_path and ico_path.is_file():
                try:
                    target.iconbitmap(default=str(ico_path))
                    target.iconbitmap(str(ico_path))
                except Exception:
                    pass
            if LOGO_PNG_PATH.is_file():
                raw = Image.open(LOGO_PNG_PATH).convert("RGBA")
                photos = []
                for sz in (256, 128, 64, 48, 32, 16):
                    im = raw.resize((sz, sz), Image.Resampling.LANCZOS)
                    photos.append(ImageTk.PhotoImage(im))
                if target is self:
                    self._tk_icon_imgs = photos
                target.wm_iconphoto(True, *photos)
        except Exception:
            pass

    # --- Fondo fondo.jpg + Paneles Liquid Glass sin esquinas negras ---
    def _load_bg(self):
        bg_path = str(self.cfg.get("background_image", "")).strip()
        candidates = []
        if bg_path and Path(bg_path).name.lower() not in ("fondo.jpg", "astrolc.png"):
            candidates.append(Path(bg_path))
        candidates += [_resource_path("fondo.jpg"), DEFAULT_BG]
        if bg_path:
            candidates.append(Path(bg_path))
        for p in candidates:
            if p and p.is_file():
                try:
                    self._bg_src = Image.open(p).convert("RGB")
                    self._bg_base_fitted = None
                    return
                except Exception:
                    pass
        found = _find_background_file()
        if found and found.is_file():
            try:
                self._bg_src = Image.open(found).convert("RGB")
                self._bg_base_fitted = None
                return
            except Exception:
                pass
        self._bg_src = _make_liquid_glass_gradient(1400, 900)
        self._bg_base_fitted = None

    def _on_resize(self, event):
        if event.widget is not self:
            return
        w, h = event.width, event.height
        if (w, h) == self._bg_size or w < 200 or h < 200:
            return
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(50, lambda: self._draw_bg(w, h))

    def _draw_bg(self, w, h):
        self._bg_size = (w, h)
        if not self._bg_src:
            return
        try:
            blur_v = float(self.cfg.get("bg_blur", 0.5))
            dim_v = float(self.cfg.get("bg_dim", 0.88))
            fitted = ImageOps.fit(self._bg_src, (w, h), method=Image.Resampling.LANCZOS)
            if blur_v > 0:
                fitted = fitted.filter(ImageFilter.GaussianBlur(blur_v))
            fitted = ImageEnhance.Brightness(fitted).enhance(max(0.25, min(1.0, dim_v)))
            self._bg_base_fitted = fitted
            self._render_panels_onto_bg()
        except Exception:
            pass

    def _redraw_bg_panels(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 200 or h < 200:
            w, h = 1240, 780
        if self._bg_base_fitted is None or self._bg_base_fitted.size != (w, h):
            self._draw_bg(w, h)
        else:
            self._render_panels_onto_bg()

    def _render_panels_onto_bg(self):
        if self._bg_base_fitted is None:
            return
        try:
            self.update_idletasks()
            img = self._bg_base_fitted.copy()
            w, h = img.size
            theme = self.cfg.get("theme", "dark")
            pad = 10

            # Lista de paneles flotantes visibles sobre fondo.jpg
            panels = []
            if hasattr(self, "avatar_box"):
                panels.append((self.avatar_box, True))
            if hasattr(self, "rail"):
                panels.append((self.rail, False))
            if self.current_page == "play":
                if hasattr(self, "quick_card"):
                    panels.append((self.quick_card, True))
                if hasattr(self, "bottom_bar"):
                    panels.append((self.bottom_bar, True))
                if self._console_open and hasattr(self, "console_card"):
                    panels.append((self.console_card, False))
            elif self.current_page and self.current_page in self.pages:
                panels.append((self.pages[self.current_page], True))

            for widget, glow in panels:
                try:
                    if not widget.winfo_ismapped():
                        continue
                    wx = widget.winfo_rootx() - self.winfo_rootx()
                    wy = widget.winfo_rooty() - self.winfo_rooty()
                    ww = widget.winfo_width()
                    wh = widget.winfo_height()
                    if ww > 10 and wh > 10:
                        img = _draw_panel_glass_on_image(
                            img, (wx - pad, wy - pad, wx + ww + pad, wy + wh + pad),
                            radius=20, theme=theme, glow=glow,
                        )
                except Exception:
                    pass

            try:
                scaling = float(self._get_window_scaling())
            except Exception:
                scaling = 1.0
            logical_w = max(1, int(round(w / scaling)))
            logical_h = max(1, int(round(h / scaling)))
            self._bg_ctk = ctk.CTkImage(light_image=img, dark_image=img, size=(logical_w, logical_h))
            self._bg_label.configure(image=self._bg_ctk)
        except Exception:
            pass

    def _refresh_current_page(self):
        if self.current_page:
            self.show_page(self.current_page)

    def _open_discord(self):
        try:
            webbrowser.open(DISCORD_INVITE_URL)
            self.toast("Abriendo invitación de Discord...", "info")
        except Exception as exc:
            self.toast(f"No se pudo abrir el navegador: {exc}", "error")

    # --- Dock derecho Liquid Glass (sin esquinas negras) ---
    def _build_right_rail(self):
        self.rail = ctk.CTkFrame(
            self, width=74, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0
        )
        self.rail.place(relx=1.0, rely=0.5, x=-24, anchor="e", relheight=0.92)
        self.rail.pack_propagate(False)

        logo_wrap = w_box(self.rail)
        logo_wrap.pack(pady=(8, 6))
        logo_pil = _load_logo_pil((44, 44), rounded=10)
        if logo_pil is not None:
            self._rail_logo_ctk = ctk.CTkImage(light_image=logo_pil, dark_image=logo_pil, size=(44, 44))
            logo_btn = ctk.CTkButton(
                logo_wrap, text="", image=self._rail_logo_ctk, width=50, height=50,
                corner_radius=12, fg_color=OVERLAY_2, hover_color=GLASS_HOVER,
                bg_color=SIDEBAR_BG, border_width=1, border_color=BORDER_GLOW,
                command=lambda: self.show_page("play"),
            )
            logo_btn.pack()
        else:
            w_label(logo_wrap, "✦", 22, True, ACCENT).pack()

        ctk.CTkFrame(self.rail, height=1, width=48, fg_color=BORDER, bg_color=SIDEBAR_BG).pack(pady=(2, 6))

        self.nav_btns = {}
        items = [
            ("play",     "▶",  "Jugar"),
            ("versions", "📥", "Versiones"),
            ("news",     "📰", "Noticias"),
            ("profiles", "📦", "Perfiles"),
            ("mods",     "🧩", "Catálogo"),
            ("worlds",   "🌍", "Mundos"),
            ("servers",  "🖧",  "Servers"),
            ("skins",    "🎨", "Skins"),
            ("account",  "👤", "Cuenta"),
            ("logs",     "📜", "Logs"),
            ("settings", "⚙",  "Ajustes"),
        ]
        for key, icon, tip in items:
            btn = ctk.CTkButton(
                self.rail, text=icon, width=50, height=36, corner_radius=12,
                fg_color=SIDEBAR_BG, hover_color=OVERLAY_2, bg_color=SIDEBAR_BG,
                text_color=TEXT, font=(FONT, 18),
                command=lambda k=key: self.show_page(k),
            )
            btn.pack(pady=2, padx=10)
            self.nav_btns[key] = btn

        discord_dock_btn = ctk.CTkButton(
            self.rail, text="💬", width=50, height=42, corner_radius=12,
            fg_color=DISCORD_CLR, hover_color=DISCORD_HOV, bg_color=SIDEBAR_BG,
            text_color="#ffffff", font=(FONT, 18),
            command=self._open_discord,
        )
        discord_dock_btn.pack(side="bottom", pady=(4, 8), padx=10)

    # --- Cápsula de Avatar Superior (Cabeza 8x8 entera y 0 esquinas negras) ---
    def _build_top_avatar(self):
        self.avatar_box = ctk.CTkFrame(
            self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0
        )
        self.avatar_box.place(x=34, y=28)

        inner = w_box(self.avatar_box)
        inner.pack(padx=8, pady=4)

        default_head = extract_skin_head_badge(
            _make_default_steve_skin(), out_size=48, theme=self.cfg.get("theme", "dark")
        )
        self._avatar_photo = ctk.CTkImage(light_image=default_head, dark_image=default_head, size=(48, 48))

        self.avatar_img_lbl = ctk.CTkLabel(
            inner, text="", image=self._avatar_photo, width=48, height=48,
            fg_color=SIDEBAR_BG, bg_color=SIDEBAR_BG, corner_radius=0,
        )
        self.avatar_img_lbl.pack(side="left", padx=(2, 10), pady=2)
        self.avatar_img_lbl.bind("<Button-1>", lambda e: self.show_page("account"))

        info = w_box(inner)
        info.pack(side="left", padx=(0, 8))
        self.avatar_name_lbl = w_label(info, "", 15, True)
        self.avatar_name_lbl.pack(anchor="w")
        self.avatar_mode_lbl = w_label(info, "", 11, color=ACCENT)
        self.avatar_mode_lbl.pack(anchor="w")
        for w in (info, self.avatar_name_lbl, self.avatar_mode_lbl):
            w.bind("<Button-1>", lambda e: self.show_page("account"))

        self._sync_avatar_label()

    def _sync_avatar_label(self):
        ms = self.cfg.get("ms_account")
        if ms and ms.get("name"):
            self.avatar_name_lbl.configure(text=ms["name"])
            self.avatar_mode_lbl.configure(text="✓ Cuenta Premium", text_color=MOSS)
        else:
            self.avatar_name_lbl.configure(text=self.cfg.get("username", "Steve"))
            self.avatar_mode_lbl.configure(text="● Modo Offline", text_color=ACCENT)

    def _load_avatar_image(self, force_download: bool = False):
        ms = self.cfg.get("ms_account")
        name = (ms or {}).get("name") or self.cfg.get("username", "Steve")

        def work():
            try:
                if force_download:
                    raw = fetch_skin_bytes(name, timeout=8)
                    SKINS_DIR.mkdir(parents=True, exist_ok=True)
                    dest = SKINS_DIR / f"{safe_name(name)}.png"
                    dest.write_bytes(raw)
                    self.cfg["skin_path"] = str(dest)
                    save_cfg(self.cfg)
                    skin_img = Image.open(io.BytesIO(raw)).convert("RGBA")
                else:
                    skin_file = ensure_user_skin_file(name, self.cfg.get("skin_path", ""))
                    skin_img = Image.open(skin_file).convert("RGBA")
                badge = extract_skin_head_badge(
                    skin_img, out_size=48, theme=self.cfg.get("theme", "dark")
                )
                self.after(0, lambda: self._set_avatar_photo(badge))
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _set_avatar_photo(self, pil_img: Image.Image):
        self._avatar_photo = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(48, 48))
        self.avatar_img_lbl.configure(image=self._avatar_photo, text="")

    def show_page(self, name):
        self._close_inline_popups(redraw=False)
        for k, f in self.pages.items():
            f.place_forget()
        for k, b in self.nav_btns.items():
            active = k == name
            b.configure(
                fg_color=ACCENT if active else SIDEBAR_BG,
                text_color=ACCENT_TXT if active else TEXT,
            )
        self._bg_label.lower()
        if name == "play":
            self.quick_card.place(relx=0.46, rely=0.43, anchor="center")
            self.bottom_bar.place(relx=0.0, rely=1.0, x=34, y=-24, anchor="sw", relwidth=0.86)
            self.quick_card.lift()
            self.bottom_bar.lift()
            if self._console_open:
                self.console_card.place(relx=0.0, rely=1.0, x=34, y=-120, anchor="sw", relwidth=0.86)
                self.console_card.lift()
            self._refresh_quick_bar()
        else:
            self.quick_card.place_forget()
            self.bottom_bar.place_forget()
            self.console_card.place_forget()
            self.pages[name].place(x=34, y=104, relwidth=0.86, relheight=0.83)
            self.pages[name].lift()
        self.current_page = name
        self.avatar_box.lift()
        self.rail.lift()
        hook = getattr(self, f"_enter_{name}", None)
        if hook:
            hook()
        self.after(20, self._redraw_bg_panels)

    def _build_installed_versions(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["versions"] = p
        head = w_box(p)
        head.pack(fill="x", padx=24, pady=(18, 8))
        w_label(head, "Versiones instaladas", 24, True).pack(side="left")
        w_button(head, "🔄 Actualizar", self._enter_versions, "ghost").pack(side="right")
        w_label(
            p, "Administra las versiones descargadas. Borrar una versión no elimina mundos ni perfiles.",
            12, color=MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 10))
        self.installed_count_lbl = w_label(p, "Cargando...", 12, color=MUTED)
        self.installed_count_lbl.pack(anchor="w", padx=24, pady=(0, 8))
        self.installed_versions_list = w_scroll(
            p, fg_color=SIDEBAR_BG, border_width=0
        )
        self.installed_versions_list.pack(fill="both", expand=True, padx=18, pady=(0, 18))

    def _enter_versions(self):
        self.installed_count_lbl.configure(text="Actualizando versiones instaladas...")

        def work():
            installed = self._fetch_installed_ids_sync()
            self.after(0, lambda: self._show_installed_versions(installed))

        threading.Thread(target=work, daemon=True).start()

    def _show_installed_versions(self, installed):
        self._installed_ids = set(installed)
        for child in self.installed_versions_list.winfo_children():
            child.destroy()
        if not installed:
            self.installed_count_lbl.configure(text="No hay versiones instaladas.")
            w_label(
                self.installed_versions_list,
                "Descarga una versión desde Jugar para que aparezca aquí.",
                13, color=MUTED,
            ).pack(anchor="w", padx=12, pady=12)
            return

        self.installed_count_lbl.configure(text=f"{len(installed)} versiones instaladas")
        for version in sorted(installed, reverse=True):
            row = w_card(self.installed_versions_list)
            row.pack(fill="x", padx=8, pady=4)
            w_label(row, version, 14, True).pack(side="left", padx=16, pady=12)
            using_profiles = [
                name for name, profile in self.cfg["profiles"].items()
                if profile.get("version") == version
            ]
            if using_profiles:
                w_label(
                    row, f"En uso: {', '.join(using_profiles)}", 11, color=AMBER
                ).pack(side="left", padx=8)
            w_button(
                row, "🗑 Borrar", lambda v=version: self._delete_installed_version(v),
                "danger", width=110,
            ).pack(side="right", padx=12, pady=8)

    def _delete_installed_version(self, version):
        if self.Busy:
            self.toast("Espera a que termine la instalación o el inicio del juego.", "warning")
            return
        if not re.fullmatch(r"[A-Za-z0-9._-]+", version):
            messagebox.showerror(APP_NAME, "El identificador de versión no es válido.")
            return

        using_profiles = [
            name for name, profile in self.cfg["profiles"].items()
            if profile.get("version") == version
        ]
        warning = ""
        if using_profiles:
            warning = (
                "\n\nEsta versión está seleccionada en: "
                + ", ".join(using_profiles)
                + ". Tendrás que descargarla de nuevo para jugar con esos perfiles."
            )
        if not messagebox.askyesno(
            APP_NAME,
            f"¿Borrar los archivos de la versión «{version}»?{warning}",
        ):
            return

        versions_root = (Path(self.cfg["minecraft_dir"]) / "versions").resolve()
        version_dir = (versions_root / version).resolve()
        if version_dir.parent != versions_root:
            messagebox.showerror(APP_NAME, "La ruta de la versión no es segura.")
            return
        try:
            if version_dir.exists():
                shutil.rmtree(version_dir)
        except OSError as exc:
            self.log(f"No se pudo borrar la versión {version}: {exc}")
            messagebox.showerror(APP_NAME, f"No se pudo borrar «{version}»:\n{exc}")
            return

        self._installed_ids.discard(version)
        self.toast(f"Versión {version} borrada.", "success")
        self._enter_versions()
        self.refresh_versions()

    def _build_news(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["news"] = p
        head = w_box(p)
        head.pack(fill="x", padx=24, pady=(18, 8))
        w_label(head, "Noticias de AstroLauncher", 24, True).pack(side="left")
        w_button(head, "🔄 Actualizar", self.refresh_news, "ghost").pack(side="right")
        self.news_status_lbl = w_label(
            p, "Anuncios publicados en GitHub Releases", 12, color=MUTED
        )
        self.news_status_lbl.pack(anchor="w", padx=24, pady=(0, 8))
        self.news_list = w_scroll(p, fg_color=SIDEBAR_BG, border_width=0)
        self.news_list.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        w_label(
            self.news_list, "Abre esta sección para cargar las noticias más recientes.",
            13, color=MUTED,
        ).pack(anchor="w", padx=12, pady=12)

    def _enter_news(self):
        self.refresh_news()

    def refresh_news(self):
        if self._news_loading:
            return
        self._news_loading = True
        self.news_status_lbl.configure(text="Consultando GitHub Releases...")

        def work():
            try:
                releases = http_json(GITHUB_NEWS_API, timeout=12)
                if not isinstance(releases, list):
                    raise ValueError("GitHub devolvió una respuesta de noticias no válida.")
                news = []
                for release in releases:
                    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
                        continue
                    url = str(release.get("html_url") or "")
                    if not url.startswith(GITHUB_RELEASES_URL + "/tag/"):
                        continue
                    news.append({
                        "name": str(release.get("name") or release.get("tag_name") or "AstroLauncher"),
                        "tag": str(release.get("tag_name") or ""),
                        "body": str(release.get("body") or "Esta publicación no incluye una descripción."),
                        "date": str(release.get("published_at") or "")[:10],
                        "url": url,
                    })
                self.after(0, lambda: self._show_news(news, None))
            except Exception as exc:
                self.after(0, lambda: self._show_news([], str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _show_news(self, news, error):
        self._news_loading = False
        for child in self.news_list.winfo_children():
            child.destroy()
        if error:
            self.news_status_lbl.configure(text="No se pudieron cargar las noticias.")
            w_label(
                self.news_list,
                "No se pudo conectar a GitHub Releases. Comprueba la conexión y que el "
                "repositorio AstroSoftwareMoon/AstroLauncher-Minecraft sea público.",
                13, color=AMBER, justify="left",
            ).pack(anchor="w", padx=12, pady=12)
            self.log(f"Error al cargar las noticias de GitHub: {error}")
            return
        if not news:
            self.news_status_lbl.configure(text="No hay publicaciones disponibles.")
            w_label(self.news_list, "Todavía no hay noticias publicadas.",
                    13, color=MUTED).pack(anchor="w", padx=12, pady=12)
            return

        self.news_status_lbl.configure(text=f"{len(news)} publicaciones recientes")
        for release in news:
            card = w_card(self.news_list)
            card.pack(fill="x", padx=8, pady=5)
            header = w_box(card)
            header.pack(fill="x", padx=16, pady=(14, 6))
            w_label(header, f"🚀 {release['name']}", 17, True).pack(side="left")
            w_label(header, f"{release['tag']}  ·  {release['date']}",
                    11, color=MUTED).pack(side="right")
            body = ctk.CTkTextbox(
                card, height=150, fg_color=OVERLAY, text_color=TEXT,
                border_width=0, wrap="word", font=(FONT, 13),
            )
            body.pack(fill="x", padx=16, pady=(0, 8))
            body.insert("1.0", release["body"][:12000])
            body.configure(state="disabled")
            w_button(
                card, "Ver anuncio en GitHub",
                lambda url=release["url"]: webbrowser.open(url),
                "blue", width=190,
            ).pack(anchor="w", padx=16, pady=(0, 14))

    def check_for_updates(self, manual=True):
        if self._updates_checking:
            if manual:
                self.toast("Ya se están comprobando las actualizaciones.", "info")
            return
        self._updates_checking = True

        def work():
            release = None
            error = None
            try:
                release = http_json(GITHUB_RELEASES_API, timeout=8)
                tag = str(release.get("tag_name") or "")
                if not re.fullmatch(r"v?\d+(?:\.\d+){1,3}", tag):
                    raise ValueError(f"Etiqueta de versión no válida: {tag!r}")
                url = str(release.get("html_url") or "")
                if not url.startswith(GITHUB_RELEASES_URL + "/tag/"):
                    raise ValueError("GitHub devolvió una URL de release no válida.")
            except Exception as exc:
                error = str(exc)
            self.after(0, lambda: self._finish_update_check(release, manual, error))

        threading.Thread(target=work, daemon=True).start()

    def _finish_update_check(self, release, manual, error):
        self._updates_checking = False
        if error:
            self.log(f"No se pudo comprobar si hay actualizaciones: {error}")
            if manual:
                self.toast(
                    "No se pudo comprobar la versión. Comprueba la conexión y que GitHub sea público.",
                    "warning",
                )
            return

        latest = release["tag_name"].lstrip("vV")
        current_parts = tuple(int(part) for part in APP_VERSION.split("."))
        latest_parts = tuple(int(part) for part in latest.split("."))
        width = max(len(current_parts), len(latest_parts))
        current_parts += (0,) * (width - len(current_parts))
        latest_parts += (0,) * (width - len(latest_parts))
        if latest_parts <= current_parts:
            if manual:
                self.toast(f"AstroLauncher {APP_VERSION} ya está actualizado.", "success")
            return

        if self.cfg.get("last_notified_update") == latest:
            return

        self.cfg["last_notified_update"] = latest
        try:
            save_cfg(self.cfg)
        except Exception as exc:
            self.log(f"No se pudo guardar la última versión notificada: {exc}")
            self.toast(
                "No se pudo guardar el estado del aviso; podría mostrarse de nuevo al abrir.",
                "warning",
            )

        if messagebox.askyesno(
            APP_NAME,
            f"Hay una nueva versión ({release['tag_name']}).\n"
            f"Tu versión actual es {APP_VERSION}.\n\n¿Quieres abrir la página de descarga?",
        ):
            webbrowser.open(release["html_url"])

    # ======================================================================= #
    #  PÁGINA: JUGAR (Liquid Glass Hero + Selector Integrado sin Ventana Nueva)
    # ======================================================================= #
    def _build_play(self):
        # IMPORTANTE: No colocar ningún CTkFrame de pantalla completa encima de self._bg_label,
        # para que fondo.jpg y los bordes Liquid Glass se vean directamente detrás de los paneles.
        self.quick_card = ctk.CTkFrame(
            self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0
        )
        self.quick_card.place(relx=0.46, rely=0.43, anchor="center")

        q_inner = w_box(self.quick_card)
        q_inner.pack(padx=24, pady=18)

        hero_top = w_box(q_inner)
        hero_top.pack(fill="x", pady=(0, 14))
        hero_logo = _load_logo_pil((50, 50), rounded=12)
        if hero_logo is not None:
            self._hero_logo_ctk = ctk.CTkImage(light_image=hero_logo, dark_image=hero_logo, size=(50, 50))
            ctk.CTkLabel(
                hero_top, text="", image=self._hero_logo_ctk, fg_color=SIDEBAR_BG, bg_color=SIDEBAR_BG
            ).pack(side="left", padx=(0, 12))
        hero_titles = w_box(hero_top)
        hero_titles.pack(side="left")
        w_label(hero_titles, APP_NAME, 22, True).pack(anchor="w")
        w_label(hero_titles, "CONFIGURACIÓN RÁPIDA  ·  LIQUID GLASS", 10, True, ACCENT).pack(anchor="w")

        w_button(
            hero_top, "💬 Discord", self._open_discord, "discord",
            width=115, height=34, corner_radius=12,
        ).pack(side="right", padx=(12, 0))

        # Fila 1: Selector de Perfil integrado
        row1 = w_box(q_inner)
        row1.pack(fill="x", pady=5)
        w_label(row1, "Perfil:", 13, color=MUTED, width=90, anchor="w").pack(side="left")
        self.quick_profile_btn = ctk.CTkButton(
            row1, text="📦  Principal   ▾", width=295, height=38, corner_radius=12,
            fg_color=OVERLAY_2, hover_color=GLASS_HOVER, bg_color=SIDEBAR_BG,
            border_width=1, border_color=BORDER,
            text_color=TEXT, font=(FONT, 13, "bold"), anchor="w",
            command=self._toggle_inline_profile_picker,
        )
        self.quick_profile_btn.pack(side="left", padx=(6, 0))

        # Fila 2: Único Selector de Versión integrado (sin ventana nueva ni chiquitillo)
        row2 = w_box(q_inner)
        row2.pack(fill="x", pady=5)
        w_label(row2, "Versión:", 13, color=MUTED, width=90, anchor="w").pack(side="left")
        self.quick_version_btn = ctk.CTkButton(
            row2, text="Cargando...  ▾", width=295, height=38, corner_radius=12,
            fg_color=OVERLAY_2, hover_color=GLASS_HOVER, bg_color=SIDEBAR_BG,
            border_width=1, border_color=BORDER_GLOW,
            text_color=TEXT, font=(FONT, 13, "bold"), anchor="w",
            command=lambda: self._toggle_inline_version_picker(target="quick"),
        )
        self.quick_version_btn.pack(side="left", padx=(6, 0))

        # Fila 3: Loader
        row3 = w_box(q_inner)
        row3.pack(fill="x", pady=5)
        w_label(row3, "Loader:", 13, color=MUTED, width=90, anchor="w").pack(side="left")
        self.quick_loader_seg = w_segmented(
            row3, ["Vanilla", "Fabric", "Forge", "OptiFine"], self._on_quick_loader
        )
        self.quick_loader_seg.pack(side="left", padx=(6, 0))

        # Fila 4: Acciones rápidas
        row4 = w_box(q_inner)
        row4.pack(fill="x", pady=(14, 0))
        self.dl_ver_btn = w_button(
            row4, "⬇ Descargar versión", self._download_only, "ghost",
            width=182, height=36,
        )
        self.dl_ver_btn.pack(side="left", padx=(0, 8))
        self.repair_ver_btn = w_button(
            row4, "🔧 Reparar", self._repair_version, "ghost",
            width=105, height=36,
        )
        self.repair_ver_btn.pack(side="left", padx=(0, 8))
        w_button(
            row4, "🔎 Versiones", lambda: self._toggle_inline_version_picker(target="quick"), "blue",
            width=110, height=36,
        ).pack(side="left")

        # --- Consola desplegable ---
        self.console_card = ctk.CTkFrame(
            self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0, height=175
        )
        ch = w_box(self.console_card)
        ch.pack(fill="x", padx=14, pady=(8, 4))
        w_label(ch, "CONSOLA EN VIVO", 10, True, ACCENT).pack(side="left")
        ctk.CTkButton(
            ch, text="✕", width=26, height=24, corner_radius=8,
            fg_color=SIDEBAR_BG, hover_color=OVERLAY_2, bg_color=SIDEBAR_BG, text_color=MUTED,
            command=self._toggle_console,
        ).pack(side="right")
        ctk.CTkButton(
            ch, text="Limpiar", width=64, height=24, corner_radius=8,
            fg_color=OVERLAY_2, hover_color=BORDER, bg_color=SIDEBAR_BG, text_color=MUTED,
            font=(FONT, 11), command=lambda: self.console.delete("1.0", "end"),
        ).pack(side="right", padx=6)
        self.console = ctk.CTkTextbox(
            self.console_card, fg_color=OVERLAY, bg_color=SIDEBAR_BG, text_color=TEXT,
            font=(MONO, 11), corner_radius=10, height=115,
        )
        self.console.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        # --- Barra Inferior Liquid Glass ---
        self.bottom_bar = ctk.CTkFrame(
            self, height=82, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0
        )
        self.bottom_bar.place(relx=0.0, rely=1.0, x=34, y=-24, anchor="sw", relwidth=0.86)
        self.bottom_bar.pack_propagate(False)

        left_box = w_box(self.bottom_bar)
        left_box.pack(side="left", padx=(14, 12), pady=10)

        self.play_btn = ctk.CTkButton(
            left_box, text="▶   JUGAR", command=self.play,
            height=56, width=225, corner_radius=14,
            fg_color=ACCENT, hover_color=ACCENT_HOV, bg_color=SIDEBAR_BG,
            text_color=ACCENT_TXT, font=(FONT, 19, "bold"),
        )
        self.play_btn.pack(side="left")

        right_box = w_box(self.bottom_bar)
        right_box.pack(side="right", padx=(8, 14), pady=10)

        w_button(
            right_box, "💬 DISCORD", self._open_discord,
            "discord", width=116, height=42, corner_radius=12,
        ).pack(side="left", padx=4)

        w_button(
            right_box, "📁 CARPETAS", self._toggle_inline_folder_menu,
            "ghost", width=122, height=42, corner_radius=12,
        ).pack(side="left", padx=4)

        self.console_toggle_btn = ctk.CTkButton(
            right_box, text="▸_ Consola", width=106, height=42, corner_radius=12,
            fg_color=OVERLAY_2, hover_color=GLASS_HOVER, bg_color=SIDEBAR_BG, text_color=MUTED,
            font=(FONT, 12, "bold"), command=self._toggle_console,
        )
        self.console_toggle_btn.pack(side="left", padx=(4, 0))

        mid_box = w_box(self.bottom_bar)
        mid_box.pack(side="left", fill="both", expand=True, padx=10, pady=10)

        info_row = w_box(mid_box)
        info_row.pack(fill="x")

        self.account_badge = ctk.CTkButton(
            info_row, text="", height=28, corner_radius=10,
            fg_color=OVERLAY_2, hover_color=GLASS_HOVER, bg_color=SIDEBAR_BG,
            text_color=TEXT, font=(FONT, 12, "bold"),
            command=lambda: self.show_page("account"),
        )
        self.account_badge.pack(side="left", padx=(0, 8))

        self.version_badge = ctk.CTkButton(
            info_row, text="", height=28, corner_radius=10,
            fg_color=OVERLAY_2, hover_color=GLASS_HOVER, bg_color=SIDEBAR_BG,
            border_width=1, border_color=BORDER_GLOW,
            text_color=ACCENT, font=(FONT, 12, "bold"),
            command=lambda: self._toggle_inline_version_picker(target="quick"),
        )
        self.version_badge.pack(side="left", padx=(0, 10))

        self.status_lbl = w_label(info_row, "Listo para jugar.", 12, color=MUTED)
        self.status_lbl.pack(side="left")

        self.progress = ctk.CTkProgressBar(
            mid_box, height=8, corner_radius=4,
            fg_color=OVERLAY_2, bg_color=SIDEBAR_BG, progress_color=ACCENT,
        )
        self.progress.pack(fill="x", pady=(10, 0))
        self.progress.set(0)

        self._refresh_quick_bar()

    # ======================================================================= #
    #  SELECTORES INTEGRADOS EN LA MISMA VENTANA (Sin Ventanas Nuevas)
    # ======================================================================= #
    def _build_inline_popups(self):
        # 1. Panel Integrado de Versiones (con las 918+ versiones y scroll rápido)
        self.ver_inline_panel = ctk.CTkFrame(
            self, width=720, height=490, fg_color=SIDEBAR_BG,
            corner_radius=0, border_width=2, border_color=ACCENT,
        )
        self.ver_inline_panel.pack_propagate(False)

        vhead = w_box(self.ver_inline_panel)
        vhead.pack(fill="x", padx=20, pady=(14, 8))
        hcol = w_box(vhead)
        hcol.pack(side="left")
        w_label(hcol, "Seleccionar versión de Minecraft", 19, True).pack(anchor="w")
        self.ver_count_lbl = w_label(hcol, "", 11, color=MUTED)
        self.ver_count_lbl.pack(anchor="w")

        ctk.CTkButton(
            vhead, text="✕ Cerrar", width=86, height=34, corner_radius=10,
            fg_color=OVERLAY_2, hover_color=DANGER, bg_color=SIDEBAR_BG, text_color=TEXT,
            font=(FONT, 12, "bold"), command=self._close_inline_popups,
        ).pack(side="right")

        vbar = w_box(self.ver_inline_panel)
        vbar.pack(fill="x", padx=20, pady=(0, 8))
        self.ver_search_entry = w_entry(
            vbar, width=280,
            placeholder_text="🔍 Buscar versión (1.21.4, 1.20.1, 1.16.5, 1.8.9...)",
        )
        self.ver_search_entry.pack(side="left", padx=(0, 10))
        self.ver_search_entry.bind("<KeyRelease>", self._on_inline_ver_search)

        self.ver_filter_seg = w_segmented(
            vbar, ["Release", "Todas", "Snapshot", "Antiguas", "Instaladas"],
            self._on_inline_ver_filter,
        )
        self.ver_filter_seg.pack(side="left")
        self.ver_filter_seg.set(self._ver_filter)

        self.ver_inline_list = w_scroll(self.ver_inline_panel)
        self.ver_inline_list._on_fast_scroll_bottom = self._render_next_ver_page
        self.ver_inline_list.pack(fill="both", expand=True, padx=20, pady=(2, 16))

        # 2. Panel Integrado de Perfiles
        self.prof_inline_panel = ctk.CTkFrame(
            self, width=420, height=320, fg_color=SIDEBAR_BG,
            corner_radius=0, border_width=2, border_color=ACCENT,
        )
        self.prof_inline_panel.pack_propagate(False)
        phead = w_box(self.prof_inline_panel)
        phead.pack(fill="x", padx=18, pady=(14, 8))
        w_label(phead, "Cambiar perfil activo", 17, True).pack(side="left")
        ctk.CTkButton(
            phead, text="✕", width=32, height=30, corner_radius=8,
            fg_color=OVERLAY_2, hover_color=DANGER, bg_color=SIDEBAR_BG, text_color=TEXT,
            command=self._close_inline_popups,
        ).pack(side="right")
        self.prof_inline_list = w_scroll(self.prof_inline_panel)
        self.prof_inline_list.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        # 3. Panel Integrado de Carpetas
        self.folder_inline_panel = ctk.CTkFrame(
            self, width=380, height=340, fg_color=SIDEBAR_BG,
            corner_radius=0, border_width=2, border_color=ACCENT,
        )
        self.folder_inline_panel.pack_propagate(False)
        fhead = w_box(self.folder_inline_panel)
        fhead.pack(fill="x", padx=18, pady=(14, 8))
        w_label(fhead, "Abrir carpeta", 17, True).pack(side="left")
        ctk.CTkButton(
            fhead, text="✕", width=32, height=30, corner_radius=8,
            fg_color=OVERLAY_2, hover_color=DANGER, bg_color=SIDEBAR_BG, text_color=TEXT,
            command=self._close_inline_popups,
        ).pack(side="right")
        self.folder_inline_box = w_box(self.folder_inline_panel)
        self.folder_inline_box.pack(fill="both", expand=True, padx=18, pady=(0, 14))

    def _close_inline_popups(self, redraw: bool = True):
        self._ver_panel_open = False
        self._prof_panel_open = False
        self._folder_panel_open = False
        for pnl in ("ver_inline_panel", "prof_inline_panel", "folder_inline_panel"):
            w = getattr(self, pnl, None)
            if w is not None:
                w.place_forget()

    def _toggle_inline_version_picker(self, target: str = "quick"):
        if self._ver_panel_open:
            self._close_inline_popups()
            return
        self._close_inline_popups(redraw=False)
        self._ver_panel_open = True
        self._ver_target_callback = target
        self.ver_inline_panel.place(relx=0.46, rely=0.45, anchor="center")
        self.ver_inline_panel.lift()
        self.rail.lift()
        self._refresh_inline_ver_list()
        if len(self._version_meta) <= 20:
            self.refresh_versions()

    def _on_inline_ver_search(self, event=None):
        if self._ver_search_job is not None:
            try:
                self.after_cancel(self._ver_search_job)
            except Exception:
                pass
        self._ver_search_job = self.after(90, self._apply_inline_ver_search)

    def _apply_inline_ver_search(self):
        self._ver_search_job = None
        self._ver_search_text = self.ver_search_entry.get().strip().lower()
        self._refresh_inline_ver_list()

    def _on_inline_ver_filter(self, value: str):
        self._ver_filter = value
        self._refresh_inline_ver_list()

    def _refresh_inline_ver_list(self):
        for w in self.ver_inline_list.winfo_children():
            w.destroy()
        reset_scroll(self.ver_inline_list)
        self._ver_more_btn = None
        self._ver_shown_count = 0

        filtered = []
        for idx, v in enumerate(self._version_meta):
            vid = str(v.get("id", ""))
            vtype = v.get("type", "release")
            if self._ver_filter == "Release" and vtype != "release":
                continue
            if self._ver_filter == "Snapshot" and vtype != "snapshot":
                continue
            if self._ver_filter == "Antiguas" and vtype not in ("old_beta", "old_alpha"):
                continue
            if self._ver_filter == "Instaladas" and vid not in self._installed_ids:
                continue
            if self._ver_search_text and self._ver_search_text not in vid.lower():
                continue
            filtered.append((idx, v))

        type_rank = {"release": 0, "snapshot": 1, "old_beta": 2, "old_alpha": 3}
        filtered.sort(
            key=lambda item: (
                type_rank.get(item[1].get("type", "release"), 9),
                -_release_timestamp(item[1].get("releaseTime")),
                item[0],
            )
        )
        self._ver_filtered_cache = [v for _, v in filtered]
        self.ver_count_lbl.configure(
            text=f"{len(self._ver_filtered_cache)} versiones disponibles · Usa la ruedita para bajar rápido"
        )
        if not self._ver_filtered_cache:
            w_label(
                self.ver_inline_list,
                "No hay versiones con este filtro. Prueba en la pestaña «Todas» o «Release».",
                12, color=MUTED,
            ).pack(anchor="w", padx=14, pady=16)
            return
        self._render_next_ver_page()

    def _render_next_ver_page(self):
        if self._ver_shown_count >= len(self._ver_filtered_cache):
            return
        if self._ver_more_btn is not None:
            try:
                self._ver_more_btn.destroy()
            except Exception:
                pass
            self._ver_more_btn = None

        cur = (
            getattr(self, "_prof_selected_version", "")
            if self._ver_target_callback == "profile"
            else active_profile(self.cfg).get("version", "")
        )
        batch = self._ver_filtered_cache[
            self._ver_shown_count : self._ver_shown_count + self.VER_PAGE_SIZE
        ]
        for v in batch:
            self._add_inline_ver_row(v, cur)
        self._ver_shown_count += len(batch)

        rem = len(self._ver_filtered_cache) - self._ver_shown_count
        if rem > 0:
            self._ver_more_btn = w_button(
                self.ver_inline_list,
                f"Mostrar más versiones ({rem} restantes)...",
                self._render_next_ver_page,
                "ghost", height=34,
            )
            self._ver_more_btn.pack(fill="x", padx=8, pady=8)

    def _add_inline_ver_row(self, v: dict, current_ver: str):
        vid = v["id"]
        vtype = v.get("type", "release")
        installed = vid in self._installed_ids
        is_current = vid == current_ver
        row_bg = OVERLAY_2 if is_current else OVERLAY

        row = ctk.CTkFrame(
            self.ver_inline_list, fg_color=row_bg, bg_color=GLASS_CARD,
            corner_radius=12,
            border_width=2 if is_current else 1,
            border_color=ACCENT if is_current else BORDER,
        )
        row.pack(fill="x", pady=3, padx=4)

        left = w_box(row, fg_color=row_bg)
        left.pack(side="left", fill="x", expand=True, padx=14, pady=8)
        w_label(left, vid, 15, True).pack(side="left")

        color, label, tcol = self.TYPE_COLORS.get(vtype, (MUTED, vtype, "#ffffff"))
        ctk.CTkLabel(
            left, text=label, font=(FONT, 10, "bold"), fg_color=color, bg_color=row_bg,
            text_color=tcol, corner_radius=6, padx=7, pady=1,
        ).pack(side="left", padx=(10, 4))

        if installed:
            ctk.CTkLabel(
                left, text="✓ Instalada", font=(FONT, 10, "bold"),
                fg_color=MOSS, bg_color=row_bg, text_color="#04240f", corner_radius=6,
                padx=7, pady=1,
            ).pack(side="left", padx=4)

        date_str = fmt_version_date(v.get("releaseTime", ""))
        if date_str:
            w_label(left, f"·  {date_str}", 11, color=MUTED).pack(side="left", padx=(8, 0))

        btn_box = w_box(row, fg_color=row_bg)
        btn_box.pack(side="right", padx=10, pady=6)
        if not installed:
            w_button(
                btn_box, "⬇ Descargar",
                lambda i=vid: self._select_inline_version(i, download=True),
                "ghost", width=98, height=30,
            ).pack(side="left", padx=(0, 6))
        w_button(
            btn_box, "✓ En uso" if is_current else "Elegir",
            lambda i=vid: self._select_inline_version(i, download=False),
            "ghost" if is_current else "main",
            width=92, height=30,
        ).pack(side="left")

    def _select_inline_version(self, vid: str, download: bool = False):
        if self._ver_target_callback == "profile":
            self._prof_selected_version = vid
            self.prof_ver_btn.configure(text=f"🎮  {vid}   ▾")
            self._close_inline_popups()
            self.toast(f"Versión para el perfil: {vid}", "info")
            return
        active_profile(self.cfg)["version"] = vid
        save_cfg(self.cfg)
        self._close_inline_popups()
        self._refresh_quick_bar()
        if download:
            self._download_only()
        else:
            self.toast(f"Versión seleccionada: {vid}", "info")

    def _toggle_inline_profile_picker(self):
        if self._prof_panel_open:
            self._close_inline_popups()
            return
        self._close_inline_popups(redraw=False)
        self._prof_panel_open = True
        for w in self.prof_inline_list.winfo_children():
            w.destroy()
        active = self.cfg["active_profile"]
        for name, data in self.cfg["profiles"].items():
            sel = name == active
            ver = data.get("version") or "1.21.4"
            loader = data.get("loader", "Vanilla")
            w_button(
                self.prof_inline_list,
                f"{'✓ ' if sel else '📦 '} {name}   ·   {loader} {ver}",
                lambda n=name: self._select_inline_profile(n),
                "main" if sel else "ghost",
                height=38, anchor="w",
            ).pack(fill="x", padx=6, pady=3)
        self.prof_inline_panel.place(relx=0.46, rely=0.43, anchor="center")
        self.prof_inline_panel.lift()
        self.rail.lift()

    def _select_inline_profile(self, name: str):
        self.cfg["active_profile"] = name
        save_cfg(self.cfg)
        self._close_inline_popups()
        self._refresh_quick_bar()

    def _toggle_inline_folder_menu(self):
        if self._folder_panel_open:
            self._close_inline_popups()
            return
        self._close_inline_popups(redraw=False)
        self._folder_panel_open = True
        for w in self.folder_inline_box.winfo_children():
            w.destroy()
        mc = Path(self.cfg["minecraft_dir"])
        inst = profile_dir(self.cfg)
        folders = [
            ("📁 Instancia del perfil actual", inst),
            ("🧩 Carpeta de Mods",             inst / "mods"),
            ("✨ Carpeta de Shaders",          inst / "shaderpacks"),
            ("🎨 Carpeta de Resource Packs",   inst / "resourcepacks"),
            ("🌍 Carpeta de Mundos (saves)",   inst / "saves"),
            ("📸 Capturas de pantalla",        inst / "screenshots"),
            ("🏠 Raíz de .minecraft",          mc),
        ]
        for label, path in folders:
            w_button(
                self.folder_inline_box, label,
                lambda p=path: (self._close_inline_popups(), open_folder(p)),
                "ghost", height=34, anchor="w",
            ).pack(fill="x", pady=2)
        self.folder_inline_panel.place(relx=0.46, rely=0.46, anchor="center")
        self.folder_inline_panel.lift()
        self.rail.lift()

    def _refresh_quick_bar(self):
        pr = active_profile(self.cfg)
        v = pr.get("version") or (self.versions[0] if self.versions else "1.21.4")
        loader = pr.get("loader", "Vanilla")
        installed = v in self._installed_ids

        self.quick_profile_btn.configure(text=f"📦  {self.cfg['active_profile']}   ▾")
        tag = "✓" if installed else "⬇"
        self.quick_version_btn.configure(text=f"{tag}  {v}   (Elegir versión)   ▾")
        self.quick_loader_seg.set(loader)
        self._sync_quick_loader_state(v)

        if hasattr(self, "dl_ver_btn"):
            if installed:
                self.dl_ver_btn.configure(text="✓ Versión instalada")
            else:
                self.dl_ver_btn.configure(text=f"⬇ Descargar {v}")

        ms = self.cfg.get("ms_account")
        if ms and ms.get("name"):
            self.account_badge.configure(text=f"🟢 {ms['name']} (Premium)")
        else:
            self.account_badge.configure(text=f"👤 {self.cfg.get('username', 'Steve')} (Offline)")
        self.version_badge.configure(
            text=f"🎮 {self.cfg['active_profile']} · {v} ({loader}) ▾"
        )
        self._sync_avatar_label()

    def _on_quick_loader(self, loader):
        pr = active_profile(self.cfg)
        v = pr.get("version", "")
        if loader == "Fabric" and self.fabric_versions and v and v not in self.fabric_versions:
            self.toast(
                f"Fabric no soporta {v}. Se usará Vanilla salvo que elijas una versión compatible.",
                "warning",
            )
            self.quick_loader_seg.set("Vanilla")
            pr["loader"] = "Vanilla"
        else:
            pr["loader"] = loader
        save_cfg(self.cfg)
        self._refresh_quick_bar()

    def _sync_quick_loader_state(self, mc_ver: str):
        if self.fabric_versions and mc_ver and mc_ver not in self.fabric_versions:
            pr = active_profile(self.cfg)
            if pr.get("loader") == "Fabric":
                pr["loader"] = "Vanilla"
                save_cfg(self.cfg)
                self.quick_loader_seg.set("Vanilla")

    def _fetch_all_versions_sync(self) -> list:
        meta = []
        try:
            raw_list = mll.utils.get_version_list()
            for v in raw_list:
                rt = v.get("releaseTime", "")
                if isinstance(rt, datetime.datetime):
                    rt = rt.isoformat()
                meta.append({
                    "id": str(v.get("id", "")),
                    "type": str(v.get("type", "release")),
                    "releaseTime": str(rt or ""),
                })
        except Exception:
            pass
        if not meta:
            try:
                manifest = http_json(MOJANG_MANIFEST, timeout=12)
                for v in manifest.get("versions", []):
                    meta.append({
                        "id": str(v.get("id", "")),
                        "type": str(v.get("type", "release")),
                        "releaseTime": str(v.get("releaseTime", "")),
                    })
            except Exception:
                pass
        if not meta:
            meta = [{"id": v, "type": "release", "releaseTime": ""} for v in FALLBACK_VERSIONS]
        return meta

    def _fetch_installed_ids_sync(self) -> set:
        mc_dir = Path(self.cfg["minecraft_dir"])
        installed = set()
        try:
            installed = {v["id"] for v in mll.utils.get_installed_versions(str(mc_dir))}
        except Exception:
            pass
        vdir = mc_dir / "versions"
        if vdir.is_dir():
            for sub in vdir.iterdir():
                if sub.is_dir() and (sub / f"{sub.name}.json").is_file():
                    installed.add(sub.name)
        return installed

    def refresh_versions(self):
        def work():
            meta = self._fetch_all_versions_sync()
            installed = self._fetch_installed_ids_sync()
            known = {m["id"] for m in meta}
            for inst_id in sorted(installed):
                if inst_id not in known:
                    meta.insert(0, {"id": inst_id, "type": "release", "releaseTime": ""})

            if self.cfg.get("show_snapshots"):
                v_ids = [m["id"] for m in meta]
            else:
                v_ids = [m["id"] for m in meta if m.get("type") == "release" or m["id"] in installed]
            if not v_ids:
                v_ids = list(FALLBACK_VERSIONS)

            try:
                fab = [v["version"] for v in mll.fabric.get_all_minecraft_versions()
                       if v.get("stable")]
            except Exception:
                fab = []

            try:
                self.after(0, lambda: self._apply_versions(v_ids, fab, meta, installed))
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _apply_versions(self, v, fab, meta=None, installed=None):
        self.versions = v or list(FALLBACK_VERSIONS)
        self.fabric_versions = fab
        self._version_meta = meta or [{"id": x, "type": "release", "releaseTime": ""} for x in self.versions]
        self._installed_ids = installed or set()
        pr = active_profile(self.cfg)
        if not pr.get("version"):
            pr["version"] = self.versions[0]
            save_cfg(self.cfg)
        self._refresh_quick_bar()
        if self._ver_panel_open:
            self._refresh_inline_ver_list()

    def log(self, msg: str):
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.after(0, lambda: (
            self.console.insert("end", f"[{stamp}] {msg}\n"),
            self.console.see("end"),
        ))

    def _toggle_console(self):
        self._console_open = not self._console_open
        if self._console_open:
            self.console_card.place(relx=0.0, rely=1.0, x=34, y=-124, anchor="sw", relwidth=0.86)
            self.console_card.lift()
            self.rail.lift()
        else:
            self.console_card.place_forget()
        self.after(20, self._redraw_bg_panels)

    def toast(self, msg, kind="info"):
        self.after(0, lambda: Toast(self, msg, kind))

    def _set_status(self, text: str):
        self.after(0, lambda: self.status_lbl.configure(text=text))

    # --- Lanzamiento, Reparación y Descarga de Versiones ---
    def _repair_version(self):
        if self.Busy:
            return
        pr = active_profile(self.cfg)
        ver = pr.get("version") or (self.versions[0] if self.versions else "")
        if not ver:
            return
        mc_dir = Path(self.cfg["minecraft_dir"])
        shutil.rmtree(mc_dir / "versions" / ver, ignore_errors=True)
        self._installed_ids.discard(ver)
        self.toast(f"Reinstalando {ver}...", "info")
        self._download_only()

    def _download_only(self):
        if self.Busy:
            return
        pr = active_profile(self.cfg)
        ver = pr.get("version") or (self.versions[0] if self.versions else "")
        if not ver:
            self.toast("Elige una versión primero.", "warning")
            return
        self.Busy = True
        self.play_btn.configure(state="disabled", text="⏳ DESCARGANDO...")
        threading.Thread(
            target=self._launch_worker, args=(pr, ver, None, True), daemon=True
        ).start()

    def play(self, server: str = None):
        if self.Busy:
            return
        pr = active_profile(self.cfg)
        ver = pr.get("version") or (self.versions[0] if self.versions else "")
        if not ver:
            self.toast("Elige una versión primero.", "warning")
            return
        if not self.cfg.get("ms_account"):
            user = (self.cfg.get("username") or "Steve").strip() or "Steve"
            if not re.match(r"^[A-Za-z0-9_]{3,16}$", user):
                self.toast("Nombre inválido: usa 3-16 letras, números o _.", "warning")
                return
            self.cfg["username"] = user
            save_cfg(self.cfg)
        self.Busy = True
        self.play_btn.configure(state="disabled", text="⏳ PREPARANDO...")
        threading.Thread(
            target=self._launch_worker, args=(pr, ver, server, False), daemon=True
        ).start()

    def _launch_worker(self, pr: dict, ver: str, server: str, download_only: bool = False):
        mc_dir = Path(self.cfg["minecraft_dir"])
        inst_dir = profile_dir(self.cfg)
        inst_dir.mkdir(parents=True, exist_ok=True)
        total = [1]
        cb = {
            "setStatus": lambda t: (self._set_status(t), self.log(t)),
            "setMax":    lambda m: total.__setitem__(0, max(1, m)),
            "setProgress": lambda v: self.after(0, lambda: self.progress.set(min(1.0, v / total[0]))),
        }
        try:
            loader = pr.get("loader", "Vanilla")
            if loader == "Fabric":
                self._set_status(f"Instalando Fabric para {ver}...")
                mll.fabric.install_fabric(ver, str(mc_dir), callback=cb)
                installed = [x["id"] for x in mll.utils.get_installed_versions(str(mc_dir))
                             if "fabric-loader" in x["id"] and x["id"].endswith(ver)]
                launch_ver = installed[-1] if installed else ver
            elif loader == "Forge":
                fv = mll.forge.find_forge_version(ver)
                if not fv:
                    raise RuntimeError(f"No hay Forge disponible para {ver}.")
                self._set_status(f"Instalando Forge {fv}...")
                mll.forge.install_forge_version(fv, str(mc_dir), callback=cb)
                launch_ver = fv.replace("-", "-forge-", 1)
            elif loader == "OptiFine":
                installed = [x["id"] for x in mll.utils.get_installed_versions(str(mc_dir))
                             if "OptiFine" in x["id"] and x["id"].startswith(ver)]
                if not installed:
                    raise RuntimeError(
                        f"OptiFine para {ver} no está instalado aún.\n"
                        f"Descarga el instalador desde optifine.net, ejecútalo una vez "
                        f"y vuelve a pulsar Jugar."
                    )
                launch_ver = installed[-1]
            else:
                if not (mc_dir / "versions" / ver / f"{ver}.json").exists():
                    self._set_status(f"Descargando Minecraft {ver}...")
                    mll.install.install_minecraft_version(ver, str(mc_dir), callback=cb)
                launch_ver = ver

            self._installed_ids.add(ver)
            if download_only:
                self._set_status(f"¡Minecraft {ver} descargado y listo!")
                self.toast(f"Versión {ver} descargada correctamente.", "success")
                return

            self._run_game(pr, launch_ver, str(mc_dir), str(inst_dir), server, base_mc_ver=ver)
        except Exception as exc:
            self.log(f"ERROR: {exc}")
            self._set_status("Error durante la operación.")
            self.toast(str(exc), "error")
        finally:
            self.Busy = False
            self.after(0, lambda: (
                self.play_btn.configure(state="normal", text="▶   JUGAR"),
                self.progress.set(0),
                self._refresh_quick_bar(),
            ))

    def _run_game(self, pr, ver, mc_dir, game_dir, server=None, base_mc_ver: str = ""):
        ms = self.cfg.get("ms_account")
        if ms and ms.get("refresh_token") and MS_CLIENT_ID:
            try:
                self._set_status("Renovando sesión Microsoft...")
                ms = mll.microsoft_account.complete_refresh(
                    MS_CLIENT_ID, None, MS_REDIRECT, ms["refresh_token"]
                )
                self.cfg["ms_account"] = ms
                save_cfg(self.cfg)
            except Exception as exc:
                self.log(f"No se pudo renovar token MS: {exc}")
        if ms and ms.get("access_token"):
            user, uid, token = ms["name"], ms["id"], ms["access_token"]
        else:
            user = self.cfg["username"]
            variant = self.cfg.get("skin_variant", "classic")
            uid, token = offline_uuid_for_variant(user, variant), "0"

        # Inyectar automáticamente la skin del jugador como ResourcePack activo en el juego
        try:
            self._set_status(f"Aplicando skin de {user} para el juego...")
            inject_skin_for_game(self.cfg, base_mc_ver or ver, Path(game_dir))
        except Exception as exc:
            self.log(f"Aviso al preparar skin en el juego: {exc}")

        ram = int(pr.get("ram_gb", 4))
        extra = (pr.get("jvm_args") or "").split()
        opts = {
            "username": user, "uuid": uid, "token": token,
            "gameDirectory": game_dir,
            "jvmArguments": [f"-Xmx{ram}G", f"-Xms{max(1, ram // 2)}G"] + DEFAULT_GC_ARGS + extra,
            "launcherName": APP_NAME, "launcherVersion": APP_VERSION,
            "customResolution": True,
            "resolutionWidth": str(pr.get("width", 1280)),
            "resolutionHeight": str(pr.get("height", 720)),
        }
        if self.cfg.get("java_path"):
            opts["executablePath"] = self.cfg["java_path"]
        if server:
            host, _, port = server.partition(":")
            opts["server"] = host
            if port:
                opts["port"] = port

        cmd = mll.command.get_minecraft_command(ver, mc_dir, opts)
        if pr.get("fullscreen"):
            cmd.append("--fullscreen")

        self._set_status(f"Jugando Minecraft {ver} como {user}...")
        self.log("Ejecutando: " + " ".join(cmd[:6]) + " ...")

        action = self.cfg.get("close_action", "keep")
        if action == "minimize":
            self.after(0, self.iconify)
        elif action == "close":
            popen_kwargs = {}
            if _IS_WINDOWS:
                popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            subprocess.Popen(cmd, cwd=game_dir, **popen_kwargs)
            self.after(0, self.destroy)
            return

        t0 = time.time()
        popen_kwargs = {}
        if _IS_WINDOWS:
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc = subprocess.Popen(
            cmd, cwd=game_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", **popen_kwargs,
        )
        for line in proc.stdout:
            self.log(line.rstrip())
        proc.wait()
        elapsed = max(0, int(time.time() - t0))
        pr["playtime_seconds"] = int(pr.get("playtime_seconds", 0)) + elapsed
        save_cfg(self.cfg)
        if action == "minimize":
            self.after(0, self.deiconify)
        self._set_status(f"Sesión terminada ({fmt_playtime(elapsed)}).")

    # ======================================================================= #
    #  PÁGINA: PERFILES
    # ======================================================================= #
    def _build_profiles(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["profiles"] = p

        head = w_box(p)
        head.pack(fill="x", padx=24, pady=(18, 6))
        w_label(head, "Perfiles e Instancias", 24, True).pack(side="left")
        w_button(head, "📦 Importar .mrpack", self._import_mrpack, "purple").pack(side="right", padx=4)
        w_button(head, "📋 Duplicar", self._duplicate_profile, "ghost").pack(side="right", padx=4)
        w_button(head, "＋ Nuevo perfil", self._new_profile, "main").pack(side="right", padx=4)

        w_label(
            p, "Cada perfil tiene su propia versión, loader, RAM, mods y mundos independientes.",
            12, color=MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 10))

        body = w_box(p)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self.prof_list = w_scroll(body, width=280)
        self.prof_list.grid(row=0, column=0, sticky="ns", padx=(0, 14))

        ed = w_card(body)
        ed.grid(row=0, column=1, sticky="nsew")
        in_ = w_box(ed)
        in_.pack(fill="both", expand=True, padx=24, pady=18)

        top_row = w_box(in_)
        top_row.pack(fill="x", pady=(0, 10))
        self.prof_title = w_label(top_row, "", 20, True, ACCENT)
        self.prof_title.pack(side="left")
        self.prof_playtime = w_label(top_row, "", 12, color=MUTED)
        self.prof_playtime.pack(side="right")

        r1 = w_box(in_)
        r1.pack(fill="x", pady=6)
        c1 = w_box(r1)
        c1.pack(side="left", padx=(0, 24))
        w_label(c1, "Versión de Minecraft", 12, color=MUTED).pack(anchor="w")
        self.prof_ver_btn = ctk.CTkButton(
            c1, text="Elegir versión ▾", width=210, height=38, corner_radius=12,
            fg_color=OVERLAY_2, hover_color=GLASS_HOVER, bg_color=_resolve_fg(c1),
            border_width=1, border_color=BORDER_GLOW,
            text_color=TEXT, font=(FONT, 13, "bold"),
            command=lambda: self._toggle_inline_version_picker(target="profile"),
        )
        self.prof_ver_btn.pack(pady=4)

        c2 = w_box(r1)
        c2.pack(side="left")
        w_label(c2, "Mod Loader", 12, color=MUTED).pack(anchor="w")
        self.prof_loader = w_segmented(
            c2, ["Vanilla", "Fabric", "Forge", "OptiFine"], lambda v: None
        )
        self.prof_loader.pack(pady=4)

        w_label(in_, "Memoria RAM asignada", 12, color=MUTED).pack(anchor="w", pady=(10, 0))
        rr = w_box(in_)
        rr.pack(fill="x", pady=4)
        self.prof_ram = ctk.CTkSlider(
            rr, from_=2, to=16, number_of_steps=14, width=320, bg_color=_resolve_fg(rr),
            progress_color=ACCENT, button_color=ACCENT, button_hover_color=ACCENT_HOV,
            command=lambda v: self.prof_ram_lbl.configure(text=f"{int(round(v))} GB"),
        )
        self.prof_ram.pack(side="left")
        self.prof_ram_lbl = w_label(rr, "4 GB", 14, True, ACCENT)
        self.prof_ram_lbl.pack(side="left", padx=14)

        w_label(in_, "Resolución de ventana", 12, color=MUTED).pack(anchor="w", pady=(10, 0))
        res = w_box(in_)
        res.pack(anchor="w", pady=4)
        self.prof_w = w_entry(res, 95)
        self.prof_w.pack(side="left")
        w_label(res, " × ", 14, color=MUTED).pack(side="left")
        self.prof_h = w_entry(res, 95)
        self.prof_h.pack(side="left")
        self.prof_fs = w_switch(res, "Pantalla completa")
        self.prof_fs.pack(side="left", padx=18)

        w_label(in_, "Argumentos JVM adicionales (opcional)", 12, color=MUTED).pack(
            anchor="w", pady=(10, 2)
        )
        self.prof_jvm = w_entry(in_, 500, placeholder_text="-XX:+UseG1GC ...")
        self.prof_jvm.pack(anchor="w", fill="x")

        act = w_box(in_)
        act.pack(anchor="w", pady=(18, 0))
        w_button(act, "💾 Guardar cambios", self._save_profile, "main").pack(side="left", padx=(0, 8))
        w_button(act, "📁 Abrir carpeta", lambda: open_folder(profile_dir(self.cfg)), "ghost").pack(
            side="left", padx=4
        )
        w_button(act, "📤 Exportar ZIP", self._export_profile, "blue").pack(side="left", padx=4)
        w_button(act, "🗑 Eliminar", self._delete_profile, "danger").pack(side="left", padx=4)

    def _enter_profiles(self):
        for w in self.prof_list.winfo_children():
            w.destroy()
        reset_scroll(self.prof_list)
        active = self.cfg["active_profile"]
        for name, data in self.cfg["profiles"].items():
            sel = name == active
            pt = fmt_playtime(data.get("playtime_seconds", 0))
            ver = data.get("version") or "—"
            sub = f"{data.get('loader', 'Vanilla')} · {ver} · ⏱ {pt}"
            b = ctk.CTkButton(
                self.prof_list, text=f"{name}\n{sub}", anchor="w", height=56, corner_radius=12,
                fg_color=ACCENT if sel else OVERLAY, bg_color=GLASS_CARD,
                hover_color=ACCENT_HOV if sel else GLASS_HOVER,
                text_color=ACCENT_TXT if sel else TEXT,
                font=(FONT, 12, "bold" if sel else "normal"),
                command=lambda n=name: self._select_profile(n),
            )
            b.pack(fill="x", pady=4, padx=4)

        pr = active_profile(self.cfg)
        self.prof_title.configure(text=f"Perfil: {active}")
        self.prof_playtime.configure(text=f"⏱ Tiempo jugado: {fmt_playtime(pr.get('playtime_seconds', 0))}")
        v = pr.get("version") or (self.versions[0] if self.versions else "1.21.4")
        self._prof_selected_version = v
        self.prof_ver_btn.configure(text=f"🎮  {v}   ▾")
        self.prof_loader.set(pr.get("loader", "Vanilla"))
        ram = int(pr.get("ram_gb", 4))
        self.prof_ram.set(ram)
        self.prof_ram_lbl.configure(text=f"{ram} GB")
        self.prof_w.delete(0, "end")
        self.prof_w.insert(0, str(pr.get("width", 1280)))
        self.prof_h.delete(0, "end")
        self.prof_h.insert(0, str(pr.get("height", 720)))
        (self.prof_fs.select if pr.get("fullscreen") else self.prof_fs.deselect)()
        self.prof_jvm.delete(0, "end")
        self.prof_jvm.insert(0, pr.get("jvm_args", ""))

    def _select_profile(self, name):
        self.cfg["active_profile"] = name
        save_cfg(self.cfg)
        self._enter_profiles()

    def _new_profile(self):
        dlg = ctk.CTkInputDialog(text="Nombre del nuevo perfil:", title="Nuevo perfil")
        name = (dlg.get_input() or "").strip()
        if not name or name in self.cfg["profiles"]:
            return
        self.cfg["profiles"][name] = {
            **DEFAULT_PROFILE,
            "version": self.versions[0] if self.versions else "1.21.4",
        }
        self.cfg["active_profile"] = name
        save_cfg(self.cfg)
        self._enter_profiles()
        self.toast(f"Perfil «{name}» creado.", "success")

    def _duplicate_profile(self):
        src_name = self.cfg["active_profile"]
        dlg = ctk.CTkInputDialog(
            text=f"Nombre para la copia de «{src_name}»:", title="Duplicar perfil"
        )
        new_name = (dlg.get_input() or "").strip()
        if not new_name or new_name in self.cfg["profiles"]:
            return
        self.cfg["profiles"][new_name] = copy.deepcopy(active_profile(self.cfg))
        self.cfg["profiles"][new_name]["playtime_seconds"] = 0
        src_dir = profile_dir(self.cfg, src_name)
        dst_dir = profile_dir(self.cfg, new_name)
        try:
            for sub in ("mods", "config", "resourcepacks", "shaderpacks"):
                s = src_dir / sub
                if s.exists():
                    shutil.copytree(s, dst_dir / sub, dirs_exist_ok=True)
        except Exception as exc:
            self.toast(f"Copiado parcial: {exc}", "warning")
        self.cfg["active_profile"] = new_name
        save_cfg(self.cfg)
        self._enter_profiles()
        self.toast(f"Perfil duplicado como «{new_name}».", "success")

    def _save_profile(self):
        pr = active_profile(self.cfg)
        pr["version"] = getattr(self, "_prof_selected_version", pr.get("version", ""))
        pr["loader"] = self.prof_loader.get()
        pr["ram_gb"] = int(round(self.prof_ram.get()))
        try:
            pr["width"] = max(640, int(self.prof_w.get()))
            pr["height"] = max(480, int(self.prof_h.get()))
        except ValueError:
            pass
        pr["fullscreen"] = bool(self.prof_fs.get())
        pr["jvm_args"] = self.prof_jvm.get().strip()
        save_cfg(self.cfg)
        self._enter_profiles()
        self.toast("Perfil guardado.", "success")

    def _delete_profile(self):
        if len(self.cfg["profiles"]) <= 1:
            self.toast("Debe existir al menos un perfil.", "warning")
            return
        name = self.cfg["active_profile"]
        if not messagebox.askyesno("Eliminar perfil", f"¿Eliminar el perfil «{name}»?"):
            return
        del self.cfg["profiles"][name]
        self.cfg["active_profile"] = next(iter(self.cfg["profiles"]))
        save_cfg(self.cfg)
        self._enter_profiles()
        self.toast(f"Perfil «{name}» eliminado.", "info")

    def _export_profile(self):
        name = self.cfg["active_profile"]
        dest = filedialog.asksaveasfilename(
            title="Exportar perfil", defaultextension=".zip",
            initialfile=f"{name}.zip", filetypes=[("Archivo ZIP", "*.zip")],
        )
        if not dest:
            return
        src = profile_dir(self.cfg)
        threading.Thread(
            target=lambda: (
                zip_dir(src, Path(dest), exclude=("logs", "crash-reports", ".cache")),
                self.toast(f"Exportado en {dest}", "success"),
            ),
            daemon=True,
        ).start()

    def _import_mrpack(self):
        path = filedialog.askopenfilename(
            title="Selecciona un modpack de Modrinth",
            filetypes=[("Modrinth Modpack", "*.mrpack"), ("Todos", "*.*")],
        )
        if not path:
            return
        self.toast("Instalando modpack .mrpack en segundo plano...", "info")

        def work():
            try:
                tmp_name = Path(path).stem
                base = tmp_name
                i = 2
                while tmp_name in self.cfg["profiles"]:
                    tmp_name = f"{base} ({i})"
                    i += 1
                inst = Path(self.cfg["minecraft_dir"]) / "instances" / safe_name(tmp_name)
                info = install_mrpack(Path(path), inst, progress=self.log)
                self.cfg["profiles"][tmp_name] = {
                    **DEFAULT_PROFILE,
                    "version": info["version"], "loader": info["loader"], "ram_gb": 6,
                }
                self.cfg["active_profile"] = tmp_name
                save_cfg(self.cfg)
                self.after(0, lambda: (
                    self._enter_profiles(),
                    self.toast(
                        f"Modpack «{tmp_name}» instalado ({info['loader']} {info['version']}).",
                        "success",
                    ),
                ))
            except Exception as exc:
                self.after(0, lambda: self.toast(str(exc), "error"))

        threading.Thread(target=work, daemon=True).start()

    # ======================================================================= #
    #  PÁGINA: CATÁLOGO (Mods, Shaders, Resource Packs, Data Packs)
    # ======================================================================= #
    def _build_mods(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["mods"] = p
        self.cat_kind = "Mods"
        self.cat_sort = "Relevancia"

        head = w_box(p)
        head.pack(fill="x", padx=24, pady=(18, 4))
        w_label(head, "Catálogo · Modrinth", 24, True).pack(side="left")
        self.cat_ctx = w_label(head, "", 12, color=ACCENT)
        self.cat_ctx.pack(side="right")

        bar = w_box(p)
        bar.pack(fill="x", padx=24, pady=6)
        self.cat_seg = w_segmented(bar, list(CONTENT_TYPES), self._switch_cat)
        self.cat_seg.pack(side="left")
        self.cat_seg.set("Mods")
        w_button(bar, "📁 Abrir carpeta", self._open_cat_folder, "ghost").pack(side="right", padx=4)
        self.upd_btn = w_button(bar, "🔄 Actualizar todo", self._update_all_mods, "blue")
        self.upd_btn.pack(side="right", padx=4)

        sb = w_box(p)
        sb.pack(fill="x", padx=24, pady=4)
        self.mod_q = w_entry(sb, 430, placeholder_text="Buscar (ej. Sodium, Iris, Complementary, JEI)...")
        self.mod_q.pack(side="left", padx=(0, 8))
        self.mod_q.bind("<Return>", lambda e: self.search_mods())
        w_button(sb, "🔎 Buscar", self.search_mods, "main").pack(side="left", padx=(0, 8))
        w_button(sb, "⭐ Populares", lambda: self.search_mods(popular=True), "ghost").pack(
            side="left", padx=(0, 8)
        )
        self.sort_seg = w_segmented(sb, list(MODRINTH_SORTS.keys()), self._on_sort_change)
        self.sort_seg.set("Relevancia")
        self.sort_seg.pack(side="left")

        body = w_box(p)
        body.pack(fill="both", expand=True, padx=24, pady=(6, 18))
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        body.grid_rowconfigure(0, weight=1)

        self.mod_results = w_scroll(body)
        self.mod_results.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        right = w_box(body)
        right.grid(row=0, column=1, sticky="nsew")
        self.inst_title = w_label(right, "Instalados en este perfil", 13, True, MUTED)
        self.inst_title.pack(anchor="w", pady=(0, 4))
        self.mod_installed = w_scroll(right)
        self.mod_installed.pack(fill="both", expand=True)

    def _on_sort_change(self, val):
        self.cat_sort = val
        self.search_mods()

    def _switch_cat(self, kind):
        self.cat_kind = kind
        self._enter_mods()

    def _cat_dir(self) -> Path:
        spec = CONTENT_TYPES[self.cat_kind]
        if spec["folder"] is None:
            saves = profile_dir(self.cfg) / "saves"
            saves.mkdir(parents=True, exist_ok=True)
            worlds = [d for d in saves.iterdir() if d.is_dir()]
            if worlds:
                d = worlds[0] / "datapacks"
                d.mkdir(parents=True, exist_ok=True)
                return d
            d = profile_dir(self.cfg) / "datapacks"
            d.mkdir(parents=True, exist_ok=True)
            return d
        d = profile_dir(self.cfg) / spec["folder"]
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _open_cat_folder(self):
        open_folder(self._cat_dir())

    def _enter_mods(self):
        pr = active_profile(self.cfg)
        ver = pr.get("version") or "cualquiera"
        self.cat_ctx.configure(
            text=f"{self.cfg['active_profile']} · {pr['loader']} {ver} · {self.cat_kind}"
        )
        self._refresh_installed()
        self.search_mods(popular=True)

    def _refresh_installed(self):
        for w in self.mod_installed.winfo_children():
            w.destroy()
        reset_scroll(self.mod_installed)
        d = self._cat_dir()
        ext = CONTENT_TYPES[self.cat_kind]["ext"]
        files = sorted(list(d.glob(f"*{ext}")) + list(d.glob(f"*{ext}.disabled")))
        self.inst_title.configure(text=f"Instalados ({len(files)})")
        if not files:
            w_label(
                self.mod_installed, f"No hay {self.cat_kind.lower()} instalados.", 12, color=MUTED
            ).pack(pady=16)
            return
        for f in files:
            enabled = not f.name.endswith(".disabled")
            base_name = f.name[:-9] if not enabled else f.name
            row = ctk.CTkFrame(
                self.mod_installed, fg_color=OVERLAY, bg_color=GLASS_CARD, corner_radius=10
            )
            row.pack(fill="x", pady=3, padx=4)
            sw = ctk.CTkSwitch(
                row, text="", width=36, progress_color=MOSS, bg_color=OVERLAY,
                command=lambda p=f: self._toggle_mod_file(p),
            )
            (sw.select if enabled else sw.deselect)()
            sw.pack(side="left", padx=(8, 4), pady=6)
            w_label(
                row, base_name[:30], 12, color=TEXT if enabled else MUTED
            ).pack(side="left", padx=4, pady=6)
            w_button(
                row, "✕",
                lambda p=f: (p.unlink(missing_ok=True), self._refresh_installed()),
                "danger", width=30, height=26,
            ).pack(side="right", padx=6, pady=4)

    def _toggle_mod_file(self, path: Path):
        if not path.exists():
            self._refresh_installed()
            return
        target = (
            path.with_name(path.name[:-9])
            if path.name.endswith(".disabled")
            else path.with_name(path.name + ".disabled")
        )
        try:
            path.rename(target)
        except Exception as exc:
            self.toast(str(exc), "error")
        self._refresh_installed()

    def search_mods(self, popular=False):
        q = "" if popular else self.mod_q.get().strip()
        pr = active_profile(self.cfg)
        ver = pr.get("version") or (self.versions[0] if self.versions else "1.21.4")
        spec = CONTENT_TYPES[self.cat_kind]
        loader = None
        if spec["loader"]:
            loader = "fabric" if pr["loader"] == "Fabric" else (
                "forge" if pr["loader"] == "Forge" else None
            )
        sort_idx = "downloads" if popular else MODRINTH_SORTS.get(self.cat_sort, "relevance")

        for w in self.mod_results.winfo_children():
            w.destroy()
        reset_scroll(self.mod_results)
        self._icon_refs.clear()
        w_label(self.mod_results, "Buscando en Modrinth...", 13, color=MUTED).pack(pady=20)

        def work():
            hits = []
            err = None
            try:
                hits = _modrinth_search(
                    q, self.cat_kind, ver, loader, sort_index=sort_idx, limit=25, use_version=True
                )
                if not hits:
                    hits = _modrinth_search(
                        q, self.cat_kind, ver, None, sort_index=sort_idx, limit=25, use_version=False
                    )
                if not hits and popular:
                    hits = _featured_mods(self.cat_kind, ver, loader)
            except Exception as exc:
                err = str(exc)
            self.after(0, lambda: self._render_hits(hits, ver, loader, err))

        threading.Thread(target=work, daemon=True).start()

    def _render_hits(self, hits, ver, loader, err=None):
        for w in self.mod_results.winfo_children():
            w.destroy()
        reset_scroll(self.mod_results)
        if err:
            w_label(
                self.mod_results, f"No se pudo conectar con Modrinth:\n{err}", 12, color=DANGER
            ).pack(pady=16)
            return
        if not hits:
            w_label(self.mod_results, "Sin resultados.", 13, color=MUTED).pack(pady=20)
            return
        for h in hits:
            card = ctk.CTkFrame(
                self.mod_results, fg_color=OVERLAY, bg_color=GLASS_CARD, corner_radius=12,
                border_width=1, border_color=BORDER,
            )
            card.pack(fill="x", pady=4, padx=4)

            icon_lbl = ctk.CTkLabel(
                card, text="🧩", width=48, height=48, fg_color=OVERLAY_2, bg_color=OVERLAY,
                corner_radius=10, font=(FONT, 20),
            )
            icon_lbl.pack(side="left", padx=12, pady=10)
            if h.get("icon_url"):
                self._load_icon_async(h["icon_url"], icon_lbl)

            info = w_box(card, fg_color=OVERLAY)
            info.pack(side="left", fill="both", expand=True, padx=4, pady=8)
            top = w_box(info, fg_color=OVERLAY)
            top.pack(fill="x")
            w_label(top, h.get("title", "?"), 14, True).pack(side="left")
            dl = h.get("downloads", 0)
            dl_txt = f"{dl / 1_000_000:.1f}M" if dl >= 1_000_000 else (
                f"{dl / 1_000:.0f}K" if dl >= 1000 else str(dl)
            )
            w_label(top, f"⬇ {dl_txt}", 11, color=ACCENT).pack(side="right", padx=6)
            w_label(
                info, (h.get("description") or "")[:120], 11, color=MUTED,
                wraplength=420, justify="left",
            ).pack(anchor="w", pady=(2, 0))

            pid, title = h["project_id"], h.get("title", "item")
            btn = w_button(card, "⬇ Instalar", None, "main", width=105, height=34)
            btn.configure(command=lambda p=pid, t=title, b=btn: self._install_item(p, t, ver, loader, b))
            btn.pack(side="right", padx=12)

    def _load_icon_async(self, url: str, label: ctk.CTkLabel):
        def work():
            try:
                raw = http_get(url, timeout=8)
                pil = Image.open(io.BytesIO(raw)).convert("RGBA").resize(
                    (46, 46), Image.Resampling.LANCZOS
                )
                cimg = ctk.CTkImage(light_image=pil, dark_image=pil, size=(46, 46))
                self._icon_refs.append(cimg)
                self.after(0, lambda: label.configure(image=cimg, text=""))
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _install_item(self, pid, title, ver, loader, btn):
        spec = CONTENT_TYPES[self.cat_kind]
        pr = active_profile(self.cfg)
        if spec["loader"] and pr["loader"] not in ("Fabric", "Forge"):
            self.toast("Para instalar mods elige Fabric o Forge en tu perfil.", "warning")
            return
        btn.configure(state="disabled", text="⏳...")
        dest = self._cat_dir()

        def work():
            try:
                files = modrinth_install(
                    pid, ver, loader if spec["loader"] else None, dest, set()
                )
                extra = f" (+{len(files) - 1} dep.)" if len(files) > 1 else ""
                self.after(0, lambda: (
                    btn.configure(text="✓ Instalado"),
                    self._refresh_installed(),
                    self.toast(f"{title} instalado{extra}.", "success"),
                ))
            except Exception as exc:
                self.after(0, lambda: (
                    btn.configure(state="normal", text="Reintentar"),
                    self.toast(str(exc), "error"),
                ))

        threading.Thread(target=work, daemon=True).start()

    def _update_all_mods(self):
        pr = active_profile(self.cfg)
        if pr["loader"] not in ("Fabric", "Forge"):
            self.toast("Solo se actualizan mods en perfiles Fabric o Forge.", "warning")
            return
        ver = pr.get("version") or (self.versions[0] if self.versions else "1.21.4")
        mods_dir = profile_dir(self.cfg) / "mods"
        self.upd_btn.configure(state="disabled", text="⏳ Buscando...")

        def work():
            try:
                res = update_mods(mods_dir, pr["loader"], ver, progress=self.log)
                msg = (
                    f"{len(res)} mod(s) actualizados."
                    if res else "Todos los mods están al día."
                )
                self.after(0, lambda: (self._refresh_installed(), self.toast(msg, "success")))
            except Exception as exc:
                self.after(0, lambda: self.toast(str(exc), "error"))
            finally:
                self.after(0, lambda: self.upd_btn.configure(
                    state="normal", text="🔄 Actualizar todo"
                ))

        threading.Thread(target=work, daemon=True).start()

    # ======================================================================= #
    #  PÁGINA: MUNDOS (Backups & Restauración)
    # ======================================================================= #
    def _build_worlds(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["worlds"] = p
        head = w_box(p)
        head.pack(fill="x", padx=24, pady=(18, 6))
        w_label(head, "Mundos y Copias de Seguridad", 24, True).pack(side="left")
        w_button(
            head, "📁 Carpeta backups", lambda: open_folder(self._backups_dir()), "ghost"
        ).pack(side="right", padx=4)
        w_button(head, "🔄 Refrescar", self._enter_worlds, "ghost").pack(side="right", padx=4)
        w_label(
            p, "Crea copias ZIP de tus mundos con un clic y restáuralas cuando quieras.",
            12, color=MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 10))

        body = w_box(p)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        left = w_box(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        w_label(left, "Mundos del perfil activo", 14, True, ACCENT).pack(anchor="w", pady=(0, 6))
        self.worlds_list = w_scroll(left)
        self.worlds_list.pack(fill="both", expand=True)

        right = w_box(body)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        w_label(right, "Copias de seguridad (.zip)", 14, True, ACCENT).pack(anchor="w", pady=(0, 6))
        self.backups_list = w_scroll(right)
        self.backups_list.pack(fill="both", expand=True)

    def _saves_dir(self) -> Path:
        d = profile_dir(self.cfg) / "saves"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _backups_dir(self) -> Path:
        d = profile_dir(self.cfg) / "backups"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _enter_worlds(self):
        for w in self.worlds_list.winfo_children():
            w.destroy()
        for w in self.backups_list.winfo_children():
            w.destroy()
        reset_scroll(self.worlds_list)
        reset_scroll(self.backups_list)
        saves, backups = self._saves_dir(), self._backups_dir()
        worlds = sorted([d for d in saves.iterdir() if d.is_dir()])
        if not worlds:
            w_label(self.worlds_list, "Aún no hay mundos en este perfil.", 13, color=MUTED).pack(pady=20)
        for d in worlds:
            row = ctk.CTkFrame(self.worlds_list, fg_color=OVERLAY, bg_color=GLASS_CARD, corner_radius=10)
            row.pack(fill="x", pady=4, padx=4)
            w_label(row, f"🌍  {d.name}", 14, True).pack(side="left", padx=12, pady=12)
            w_button(
                row, "💾 Backup", lambda n=d.name: self._do_backup(n),
                "main", width=95, height=32,
            ).pack(side="right", padx=6)
            w_button(
                row, "📁", lambda p=d: open_folder(p), "ghost", width=36, height=32
            ).pack(side="right", padx=2)

        zips = sorted(backups.glob("*.zip"), reverse=True)
        if not zips:
            w_label(self.backups_list, "Sin copias de seguridad.", 13, color=MUTED).pack(pady=20)
        for z in zips:
            row = ctk.CTkFrame(self.backups_list, fg_color=OVERLAY, bg_color=GLASS_CARD, corner_radius=10)
            row.pack(fill="x", pady=4, padx=4)
            mb = z.stat().st_size / (1024 * 1024)
            w_label(row, f"{z.stem}  ({mb:.1f} MB)", 12).pack(side="left", padx=12, pady=10)
            w_button(
                row, "✕", lambda p=z: (p.unlink(missing_ok=True), self._enter_worlds()),
                "danger", width=32, height=28,
            ).pack(side="right", padx=6)
            w_button(
                row, "↩ Restaurar", lambda p=z: self._do_restore(p),
                "blue", width=100, height=28,
            ).pack(side="right", padx=4)

    def _do_backup(self, world_name: str):
        try:
            dest = backup_world(self._saves_dir(), world_name, self._backups_dir())
            self._enter_worlds()
            self.toast(f"Backup creado: {dest.name}", "success")
        except Exception as exc:
            self.toast(str(exc), "error")

    def _do_restore(self, zip_path: Path):
        if not messagebox.askyesno(
            "Restaurar mundo", f"¿Restaurar {zip_path.name}? Sobrescribirá el mundo actual."
        ):
            return
        try:
            w = restore_world(zip_path, self._saves_dir())
            self._enter_worlds()
            self.toast(f"Mundo «{w}» restaurado.", "success")
        except Exception as exc:
            self.toast(str(exc), "error")

    # ======================================================================= #
    #  PÁGINA: SERVIDORES
    # ======================================================================= #
    def _build_servers(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["servers"] = p
        head = w_box(p)
        head.pack(fill="x", padx=24, pady=(18, 6))
        w_label(head, "Servidores Multijugador", 24, True).pack(side="left")
        w_button(head, "🔄 Ping todos", self._enter_servers, "ghost").pack(side="right", padx=4)
        w_button(head, "＋ Añadir servidor", self._add_server, "main").pack(side="right", padx=4)
        w_label(
            p, "Consulta estado en tiempo real y entra directamente con un clic.",
            12, color=MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 10))
        self.srv_list = w_scroll(p)
        self.srv_list.pack(fill="both", expand=True, padx=24, pady=(0, 18))

    def _enter_servers(self):
        for w in self.srv_list.winfo_children():
            w.destroy()
        reset_scroll(self.srv_list)
        for i, srv in enumerate(self.cfg["servers"]):
            card = ctk.CTkFrame(
                self.srv_list, fg_color=OVERLAY, bg_color=GLASS_CARD, corner_radius=12,
                border_width=1, border_color=BORDER,
            )
            card.pack(fill="x", pady=4, padx=6)
            left = w_box(card, fg_color=OVERLAY)
            left.pack(side="left", fill="both", expand=True, padx=16, pady=10)
            top = w_box(left, fg_color=OVERLAY)
            top.pack(anchor="w")
            dot = w_label(top, "●", 14, True, MUTED)
            dot.pack(side="left", padx=(0, 6))
            w_label(top, srv["name"], 15, True).pack(side="left")
            w_label(top, f"  ({srv['address']})", 12, color=MUTED).pack(side="left")
            status = w_label(left, "Consultando estado...", 11, color=MUTED)
            status.pack(anchor="w", pady=(3, 0))

            w_button(
                card, "✕", lambda idx=i: self._del_server(idx),
                "danger", width=36, height=34,
            ).pack(side="right", padx=(4, 12))
            w_button(
                card, "▶ Entrar",
                lambda a=srv["address"]: (self.show_page("play"), self.play(server=a)),
                "main", width=110, height=34,
            ).pack(side="right", padx=4)
            self._ping_async(srv["address"], dot, status)

    def _ping_async(self, addr: str, dot, label):
        host, _, port = addr.partition(":")
        port_i = int(port) if port.isdigit() else 25565

        def work():
            try:
                r = ping_server(host, port_i)
                txt = (
                    f"{r['online']}/{r['max']} jugadores · {r['ms']} ms · "
                    f"{r['motd'][:70]}"
                )
                self.after(0, lambda: (
                    dot.configure(text_color=MOSS),
                    label.configure(text=txt, text_color=TEXT),
                ))
            except Exception:
                self.after(0, lambda: (
                    dot.configure(text_color=DANGER),
                    label.configure(text="Sin respuesta (offline)", text_color=DANGER),
                ))

        threading.Thread(target=work, daemon=True).start()

    def _add_server(self):
        name = (ctk.CTkInputDialog(text="Nombre del servidor:", title="Añadir servidor").get_input() or "").strip()
        if not name:
            return
        addr = (ctk.CTkInputDialog(text="Dirección IP (ej. mc.hypixel.net):", title="Añadir servidor").get_input() or "").strip()
        if not addr:
            return
        self.cfg["servers"].append({"name": name, "address": addr})
        save_cfg(self.cfg)
        self._enter_servers()

    def _del_server(self, idx: int):
        del self.cfg["servers"][idx]
        save_cfg(self.cfg)
        self._enter_servers()

    # ======================================================================= #
    #  PÁGINA: CUENTA
    # ======================================================================= #
    def _build_account(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["account"] = p
        w_label(p, "Cuenta de Jugador", 24, True).pack(anchor="w", padx=24, pady=(18, 10))

        body = w_scroll(p, fg_color=SIDEBAR_BG, border_width=0)
        body.pack(fill="both", expand=True, padx=18, pady=(0, 16))

        c1 = w_card(body)
        c1.pack(fill="x", padx=6, pady=6)
        i1 = w_box(c1)
        i1.pack(fill="x", padx=22, pady=18)
        w_label(i1, "Modo Offline (sin cuenta Microsoft)", 16, True, ACCENT).pack(anchor="w")
        w_label(
            i1,
            "Elige tu nombre de jugador. AstroLauncher descargará automáticamente la skin de ese "
            "nombre y la activará dentro del juego.",
            12, color=MUTED,
        ).pack(anchor="w", pady=(2, 10))
        row = w_box(i1)
        row.pack(anchor="w")
        self.acc_user = w_entry(row, 280)
        self.acc_user.insert(0, self.cfg["username"])
        self.acc_user.pack(side="left", padx=(0, 10))
        w_button(row, "Guardar nombre y cargar skin", self._save_offline_name, "main").pack(side="left")

        c2 = w_card(body)
        c2.pack(fill="x", padx=6, pady=10)
        i2 = w_box(c2)
        i2.pack(fill="x", padx=22, pady=18)
        w_label(i2, "Cuenta Microsoft / Xbox Live (Premium)", 16, True, ACCENT).pack(anchor="w")
        self.ms_lbl = w_label(i2, "", 13, color=MUTED)
        self.ms_lbl.pack(anchor="w", pady=(4, 10))
        br = w_box(i2)
        br.pack(anchor="w")
        w_button(br, "🔑 Iniciar sesión con Microsoft", self._ms_login, "blue").pack(
            side="left", padx=(0, 10)
        )
        w_button(br, "Cerrar sesión", self._ms_logout, "danger").pack(side="left")

    def _enter_account(self):
        ms = self.cfg.get("ms_account")
        self.ms_lbl.configure(
            text=f"Sesión activa: {ms['name']} (UUID: {ms['id']})"
            if ms and ms.get("name")
            else "No has iniciado sesión con Microsoft. Usando modo Offline."
        )

    def _save_offline_name(self):
        name = self.acc_user.get().strip() or "Steve"
        if not re.match(r"^[A-Za-z0-9_]{3,16}$", name):
            self.toast("Usa entre 3 y 16 letras, números o _.", "warning")
            return
        self.cfg["username"] = name
        save_cfg(self.cfg)
        self._sync_avatar_label()
        self._load_avatar_image(force_download=True)
        self.toast(f"Nombre «{name}» y skin actualizados.", "success")

    def _ms_login(self):
        if not MS_CLIENT_ID:
            messagebox.showinfo(
                "Configurar OAuth",
                "Registra una aplicación gratuita en portal.azure.com y asigna su Client ID "
                "a la variable de entorno ASTRO_MS_CLIENT_ID.",
            )
            return
        login_url, state, verifier = mll.microsoft_account.get_secure_login_data(
            MS_CLIENT_ID, MS_REDIRECT
        )
        webbrowser.open(login_url)
        redirected = ctk.CTkInputDialog(
            text="Inicia sesión en el navegador y pega aquí la URL final completa:",
            title="Login Microsoft",
        ).get_input()
        if not redirected:
            return
        try:
            code = mll.microsoft_account.parse_auth_code_url(redirected.strip(), state)
            profile = mll.microsoft_account.complete_login(
                MS_CLIENT_ID, None, MS_REDIRECT, code, verifier
            )
            self.cfg["ms_account"] = profile
            save_cfg(self.cfg)
            self._enter_account()
            self._sync_avatar_label()
            self._load_avatar_image(force_download=True)
            self.toast(f"¡Bienvenido, {profile['name']}!", "success")
        except Exception as exc:
            self.toast(f"Error de login: {exc}", "error")

    def _ms_logout(self):
        self.cfg["ms_account"] = None
        save_cfg(self.cfg)
        self._enter_account()
        self._sync_avatar_label()
        self._load_avatar_image()
        self.toast("Sesión Microsoft cerrada.", "info")

    # ======================================================================= #
    #  PÁGINA: SKINS Y CAPAS (Aplicada automáticamente en el juego)
    # ======================================================================= #
    def _build_skins(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["skins"] = p
        w_label(p, "Skins y Aspecto en el Juego", 24, True).pack(anchor="w", padx=24, pady=(18, 4))
        w_label(
            p,
            "La skin que elijas aquí se verá automáticamente dentro de Minecraft (tanto en modo Offline como Premium).",
            12, color=MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 10))

        body = w_box(p)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        prev = w_card(body, width=250)
        prev.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        prev.grid_propagate(False)
        w_label(prev, "Vista previa", 13, True, MUTED).pack(pady=(14, 6))
        self.skin_canvas = ctk.CTkLabel(
            prev, text="Sin skin", width=156, height=276,
            fg_color=OVERLAY, bg_color=GLASS_CARD, corner_radius=12,
        )
        self.skin_canvas.pack(padx=18, pady=6)
        self.skin_caption = w_label(prev, "", 11, color=ACCENT)
        self.skin_caption.pack(pady=(2, 8))

        right = w_scroll(body)
        right.grid(row=0, column=1, sticky="nsew")
        in_ = w_box(right)
        in_.pack(fill="both", expand=True, padx=20, pady=16)

        w_label(in_, "Buscar skin por nombre de jugador", 16, True, ACCENT).pack(anchor="w")
        srow = w_box(in_)
        srow.pack(anchor="w", pady=(6, 14))
        self.skin_lookup_entry = w_entry(
            srow, 240, placeholder_text="Ej: Vegetta777, Notch, Technoblade..."
        )
        self.skin_lookup_entry.pack(side="left", padx=(0, 8))
        self.skin_lookup_entry.bind("<Return>", lambda e: self._lookup_skin_by_user())
        w_button(srow, "🔎 Buscar y activar skin", self._lookup_skin_by_user, "main").pack(
            side="left", padx=(0, 6)
        )
        w_button(srow, "💾 Guardar PNG", self._save_current_skin_png, "ghost").pack(side="left")

        ctk.CTkFrame(in_, height=1, fg_color=BORDER, bg_color=GLASS_CARD).pack(fill="x", pady=8)

        w_label(in_, "Cargar archivo de skin (.png)", 16, True, ACCENT).pack(anchor="w")
        w_button(in_, "📂 Seleccionar archivo .png", self._pick_skin, "blue").pack(
            anchor="w", pady=8
        )
        w_label(in_, "Modelo de brazos en el juego", 12, color=MUTED).pack(anchor="w", pady=(6, 2))
        self.skin_model = w_segmented(
            in_, ["classic (Steve 4px)", "slim (Alex 3px)"], self._on_skin_model_change
        )
        self.skin_model.pack(anchor="w", pady=4)
        self.skin_model.set(
            "slim (Alex 3px)" if self.cfg.get("skin_variant") == "slim" else "classic (Steve 4px)"
        )
        w_button(in_, "☁ Subir también a cuenta Microsoft", self._upload_skin_btn, "ghost").pack(
            anchor="w", pady=12
        )

    def _on_skin_model_change(self, val: str):
        self.cfg["skin_variant"] = "slim" if "slim" in val else "classic"
        save_cfg(self.cfg)
        self.toast(f"Modelo de brazos actualizado: {self.cfg['skin_variant']}", "info")

    def _enter_skins(self):
        p = self.cfg.get("skin_path", "")
        if p and Path(p).exists():
            self._show_skin(Path(p), caption=Path(p).name)
        else:
            ms = self.cfg.get("ms_account")
            name = (ms or {}).get("name") or self.cfg.get("username", "Steve")
            self._lookup_skin_by_user(name, silent=True)

    def _lookup_skin_by_user(self, username: str = None, silent: bool = False):
        name = (username or self.skin_lookup_entry.get()).strip()
        if not name:
            return

        def work():
            try:
                raw = fetch_skin_bytes(name)
                SKINS_DIR.mkdir(parents=True, exist_ok=True)
                cache_path = SKINS_DIR / f"{safe_name(name)}.png"
                cache_path.write_bytes(raw)
                self.cfg["skin_path"] = str(cache_path)
                save_cfg(self.cfg)
                self.after(0, lambda: (
                    self._show_skin(cache_path, caption=f"Skin activa: {name}"),
                    self._load_avatar_image(force_download=False),
                    None if silent else self.toast(f"Skin de «{name}» activada para el juego.", "success"),
                ))
            except Exception as exc:
                if not silent:
                    self.after(0, lambda: self.toast(f"No se pudo obtener skin: {exc}", "error"))

        threading.Thread(target=work, daemon=True).start()

    def _save_current_skin_png(self):
        p = self.cfg.get("skin_path", "")
        if not p or not Path(p).exists():
            self.toast("Primero carga o busca una skin.", "warning")
            return
        dest = filedialog.asksaveasfilename(
            title="Guardar skin como PNG", defaultextension=".png",
            initialfile=Path(p).name, filetypes=[("PNG", "*.png")],
        )
        if dest:
            shutil.copyfile(p, dest)
            self.toast(f"Guardada en {dest}", "success")

    def _pick_skin(self):
        path = filedialog.askopenfilename(
            title="Selecciona una skin", filetypes=[("Imagen PNG", "*.png")]
        )
        if not path:
            return
        self.cfg["skin_path"] = path
        save_cfg(self.cfg)
        self._show_skin(Path(path), caption=Path(path).name)
        self._load_avatar_image(force_download=False)
        self.toast("Skin activada para el juego.", "success")

    def _show_skin(self, path: Path, caption: str = ""):
        try:
            rendered = render_skin_front(Image.open(path), scale=8)
            self._skin_photo = ctk.CTkImage(
                light_image=rendered, dark_image=rendered, size=rendered.size
            )
            self.skin_canvas.configure(image=self._skin_photo, text="")
            self.skin_caption.configure(text=caption or path.name)
        except Exception as exc:
            self.toast(f"No se pudo abrir la skin: {exc}", "error")

    def _upload_skin_btn(self):
        ms = self.cfg.get("ms_account")
        if not ms or not ms.get("access_token"):
            self.toast("Inicia sesión con Microsoft en «Cuenta».", "warning")
            return
        path = Path(self.cfg.get("skin_path", ""))
        if not path.exists():
            self.toast("Selecciona primero un archivo PNG.", "warning")
            return
        variant = "slim" if "slim" in self.skin_model.get() else "classic"
        self.cfg["skin_variant"] = variant
        save_cfg(self.cfg)
        threading.Thread(target=self._upload_skin_worker, args=(path, variant), daemon=True).start()

    def _upload_skin_worker(self, path: Path, variant: str):
        try:
            upload_skin(self.cfg["ms_account"]["access_token"], path, variant)
            self.toast("¡Skin subida a tu cuenta oficial de Minecraft!", "success")
        except Exception as exc:
            self.toast(str(exc), "error")

    # ======================================================================= #
    #  PÁGINA: LOGS Y DIAGNÓSTICO
    # ======================================================================= #
    def _build_logs(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["logs"] = p
        head = w_box(p)
        head.pack(fill="x", padx=24, pady=(18, 6))
        w_label(head, "Visor de Logs y Crash Reports", 24, True).pack(side="left")
        w_button(head, "🔍 Analizar errores", self._analyze_log, "main").pack(side="right", padx=4)
        w_button(head, "📋 Copiar", self._copy_log, "ghost").pack(side="right", padx=4)
        w_button(head, "🔄 Recargar", self._enter_logs, "ghost").pack(side="right", padx=4)

        bar = w_box(p)
        bar.pack(fill="x", padx=24, pady=4)
        w_label(bar, "Archivo:", 12, color=MUTED).pack(side="left", padx=(0, 8))
        self.log_menu = w_menu(bar, ["latest.log"], self._load_log_file, width=380)
        self.log_menu.pack(side="left")

        self.diag_lbl = w_label(p, "", 12, True, ACCENT)
        self.diag_lbl.pack(anchor="w", padx=24, pady=4)
        self.log_box = ctk.CTkTextbox(
            p, fg_color=OVERLAY, bg_color=SIDEBAR_BG, text_color=TEXT, font=(MONO, 11),
            corner_radius=12, border_width=1, border_color=BORDER,
        )
        self.log_box.pack(fill="both", expand=True, padx=24, pady=(4, 18))

    def _enter_logs(self):
        inst = profile_dir(self.cfg)
        files = []
        latest = inst / "logs" / "latest.log"
        if latest.exists():
            files.append(str(latest))
        cr = inst / "crash-reports"
        if cr.exists():
            files += [str(x) for x in sorted(cr.glob("*.txt"), reverse=True)[:15]]
        if not files:
            self.log_menu.configure(values=["(sin logs todavía)"])
            self.log_menu.set("(sin logs todavía)")
            self.log_box.delete("1.0", "end")
            self.log_box.insert("end", "Aún no se han generado logs en este perfil.")
            return
        self.log_menu.configure(values=files)
        self.log_menu.set(files[0])
        self._load_log_file(files[0])

    def _load_log_file(self, path_str: str):
        p = Path(path_str)
        self.log_box.delete("1.0", "end")
        self.diag_lbl.configure(text="")
        if p.exists():
            self.log_box.insert("end", p.read_text(encoding="utf-8", errors="replace")[-80_000:])
            self.log_box.see("end")

    def _copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.log_box.get("1.0", "end"))
        self.toast("Log copiado al portapapeles.", "info")

    def _analyze_log(self):
        text = self.log_box.get("1.0", "end")
        rules = [
            ("OutOfMemoryError", "💡 Falta memoria RAM: sube los GB asignados en «Perfiles»."),
            ("UnsupportedClassVersionError", "💡 Versión de Java incompatible: instala Java 17 o Java 21."),
            ("ModResolutionException", "💡 Falta una dependencia de mod (ej. Fabric API) o hay incompatibilidad."),
            ("MixinApplyError", "💡 Dos mods entran en conflicto (Mixin). Revisa los últimos instalados."),
            ("GLFW error", "💡 Error gráfico GLFW: actualiza los drivers de tu tarjeta gráfica."),
        ]
        found = [msg for key, msg in rules if key in text]
        self.diag_lbl.configure(
            text="  |  ".join(found) if found
            else "✓ No se detectaron errores comunes conocidos en este log."
        )

    # ======================================================================= #
    #  PÁGINA: AJUSTES (Liquid Glass + fondo.jpg + Escritorio + Discord)
    # ======================================================================= #
    def _build_settings(self):
        p = ctk.CTkFrame(self, fg_color=SIDEBAR_BG, corner_radius=0, border_width=0)
        self.pages["settings"] = p
        w_label(p, "Ajustes del Launcher", 24, True).pack(anchor="w", padx=24, pady=(18, 10))

        scroll = w_scroll(p, fg_color=SIDEBAR_BG, border_width=0)
        scroll.pack(fill="both", expand=True, padx=18, pady=(0, 16))

        # --- Tarjeta 1: Comunidad Discord & Escritorio (astrolc.png) ---
        c0 = w_card(scroll)
        c0.pack(fill="x", padx=6, pady=6)
        i0 = w_box(c0)
        i0.pack(fill="x", padx=24, pady=16)
        w_label(i0, "Comunidad y Acceso Directo", 16, True, ACCENT).pack(anchor="w", pady=(0, 8))

        quick_actions = w_box(i0)
        quick_actions.pack(fill="x", pady=4)
        w_button(
            quick_actions, "💬 Unirse al Discord oficial", self._open_discord,
            "discord", width=230, height=40,
        ).pack(side="left", padx=(0, 10))
        w_button(
            quick_actions, "📌 Crear icono en el Escritorio (astrolc)",
            self._make_shortcut_action, "main", width=275, height=40,
        ).pack(side="left")
        w_button(
            quick_actions, "🔄 Buscar actualizaciones", self.check_for_updates,
            "blue", width=220, height=40,
        ).pack(side="left", padx=(10, 0))

        w_label(
            i0, f"Invitación oficial de Discord: {DISCORD_INVITE_URL}",
            11, color=MUTED,
        ).pack(anchor="w", pady=(8, 0))

        # --- Tarjeta 2: Apariencia Liquid Glass ---
        c1 = w_card(scroll)
        c1.pack(fill="x", padx=6, pady=8)
        i1 = w_box(c1)
        i1.pack(fill="x", padx=24, pady=16)

        w_label(i1, "Apariencia Apple Liquid Glass", 16, True, ACCENT).pack(anchor="w", pady=(0, 8))

        trow = w_box(i1)
        trow.pack(fill="x", pady=4)
        w_label(trow, "Tema visual:", 13, color=MUTED).pack(side="left", padx=(0, 12))
        self.theme_seg = w_segmented(
            trow, ["🌙 Noche Cristal", "☀️ Cristal Claro"], self._on_theme_toggle
        )
        self.theme_seg.set(
            "☀️ Cristal Claro" if self.cfg.get("theme") == "light" else "🌙 Noche Cristal"
        )
        self.theme_seg.pack(side="left")

        w_label(i1, "Imagen de fondo (por defecto: fondo.jpg)", 12, color=MUTED).pack(
            anchor="w", pady=(12, 2)
        )
        bg_row = w_box(i1)
        bg_row.pack(fill="x", pady=2)
        self.set_bg = w_entry(bg_row, 400)
        self.set_bg.insert(0, self.cfg.get("background_image", str(DEFAULT_BG)))
        self.set_bg.pack(side="left", padx=(0, 8))
        w_button(bg_row, "📂 Elegir imagen", self._pick_bg_image, "ghost", width=130).pack(
            side="left", padx=4
        )
        w_button(bg_row, "↺ Usar fondo.jpg", self._reset_bg_image, "ghost", width=130).pack(
            side="left", padx=4
        )

        sl_row = w_box(i1)
        sl_row.pack(fill="x", pady=(10, 2))
        w_label(sl_row, "Desenfoque de fondo:", 12, color=MUTED).pack(side="left")
        self.blur_slider = ctk.CTkSlider(
            sl_row, from_=0, to=12, number_of_steps=24, width=180, bg_color=_resolve_fg(sl_row),
            progress_color=ACCENT, button_color=ACCENT,
        )
        self.blur_slider.set(float(self.cfg.get("bg_blur", 2.0)))
        self.blur_slider.pack(side="left", padx=10)

        w_label(sl_row, "Brillo:", 12, color=MUTED).pack(side="left", padx=(16, 0))
        self.dim_slider = ctk.CTkSlider(
            sl_row, from_=0.25, to=1.0, number_of_steps=15, width=180, bg_color=_resolve_fg(sl_row),
            progress_color=ACCENT, button_color=ACCENT,
        )
        self.dim_slider.set(float(self.cfg.get("bg_dim", 0.72)))
        self.dim_slider.pack(side="left", padx=10)

        self.set_snap = w_switch(
            i1, "Mostrar versiones Snapshot por defecto en el selector"
        )
        if self.cfg.get("show_snapshots"):
            self.set_snap.select()
        self.set_snap.pack(anchor="w", pady=(12, 4))

        # --- Tarjeta 3: Juego y Java ---
        c2 = w_card(scroll)
        c2.pack(fill="x", padx=6, pady=8)
        i2 = w_box(c2)
        i2.pack(fill="x", padx=24, pady=16)

        w_label(i2, "Juego y Entorno Java (Windows · macOS · Linux)", 16, True, ACCENT).pack(
            anchor="w", pady=(0, 8)
        )

        w_label(i2, "Carpeta de datos de Minecraft (.minecraft)", 12, color=MUTED).pack(anchor="w")
        r1 = w_box(i2)
        r1.pack(fill="x", pady=(2, 10))
        self.set_mc = w_entry(r1, 430)
        self.set_mc.insert(0, self.cfg["minecraft_dir"])
        self.set_mc.pack(side="left", padx=(0, 8))
        w_button(r1, "Examinar...", self._browse_mc, "ghost", width=110).pack(side="left")

        w_label(i2, "Ejecutable de Java (vacío = usar Java del sistema)", 12, color=MUTED).pack(
            anchor="w"
        )
        r2 = w_box(i2)
        r2.pack(fill="x", pady=(2, 10))
        self.set_java = w_entry(r2, 430, placeholder_text="java / javaw.exe")
        self.set_java.insert(0, self.cfg["java_path"])
        self.set_java.pack(side="left", padx=(0, 8))
        w_button(r2, "Examinar...", self._browse_java, "ghost", width=110).pack(
            side="left", padx=(0, 6)
        )
        w_button(r2, "☕ Probar Java", self._test_java, "blue", width=120).pack(side="left")

        w_label(i2, "Al iniciar el juego", 12, color=MUTED).pack(anchor="w", pady=(6, 2))
        self.set_close = w_segmented(
            i2, ["Mantener abierto", "Minimizar", "Cerrar launcher"], lambda v: None
        )
        self.set_close.pack(anchor="w", pady=4)
        self.set_close.set({
            "keep": "Mantener abierto",
            "minimize": "Minimizar",
            "close": "Cerrar launcher",
        }.get(self.cfg.get("close_action", "keep"), "Mantener abierto"))

        w_button(i2, "💾 Guardar ajustes", self._save_settings, "main", height=42).pack(
            anchor="w", pady=(16, 4)
        )

    def _make_shortcut_action(self):
        ok, msg = create_desktop_shortcut()
        self.toast(msg, "success" if ok else "error")

    def _on_theme_toggle(self, val):
        new_theme = "light" if "Claro" in val else "dark"
        self.cfg["theme"] = new_theme
        save_cfg(self.cfg)
        apply_palette(new_theme)
        self._load_avatar_image(force_download=False)
        self._redraw_bg_panels()
        self.toast("Tema actualizado.", "info")

    def _pick_bg_image(self):
        p = filedialog.askopenfilename(
            title="Seleccionar imagen de fondo",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp *.bmp")],
        )
        if p:
            self.set_bg.delete(0, "end")
            self.set_bg.insert(0, p)

    def _reset_bg_image(self):
        self.set_bg.delete(0, "end")
        self.set_bg.insert(0, str(DEFAULT_BG))

    def _browse_mc(self):
        d = filedialog.askdirectory(title="Carpeta de Minecraft")
        if d:
            self.set_mc.delete(0, "end")
            self.set_mc.insert(0, d)

    def _browse_java(self):
        f = filedialog.askopenfilename(title="Ejecutable de Java")
        if f:
            self.set_java.delete(0, "end")
            self.set_java.insert(0, f)

    def _test_java(self):
        try:
            out = java_info(self.set_java.get().strip())
            messagebox.showinfo("Java detectado", out or "Java respondió correctamente.")
        except Exception as exc:
            self.toast(f"No se encontró Java: {exc}", "error")

    def _save_settings(self):
        self.cfg["minecraft_dir"] = self.set_mc.get().strip() or str(DEFAULT_MC_DIR)
        self.cfg["java_path"] = self.set_java.get().strip()
        self.cfg["show_snapshots"] = bool(self.set_snap.get())
        self.cfg["background_image"] = self.set_bg.get().strip() or str(DEFAULT_BG)
        self.cfg["bg_blur"] = round(float(self.blur_slider.get()), 2)
        self.cfg["bg_dim"] = round(float(self.dim_slider.get()), 2)
        self.cfg["close_action"] = {
            "Mantener abierto": "keep",
            "Minimizar": "minimize",
            "Cerrar launcher": "close",
        }[self.set_close.get()]
        save_cfg(self.cfg)
        self._load_bg()
        self._bg_size = (0, 0)
        self._draw_bg(self.winfo_width(), self.winfo_height())
        self.refresh_versions()
        self.toast("Ajustes aplicados.", "success")


if __name__ == "__main__":
    Launcher().mainloop()
