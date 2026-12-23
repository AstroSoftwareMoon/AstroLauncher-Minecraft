#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

BINARY="$ROOT_DIR/dist/AstroLauncher-Linux"
VERSION="$(sed -n 's/^APP_VERSION = "\([^"]*\)"/\1/p' AstroLauncher.py)"
if [[ ! -f "$BINARY" ]]; then
    echo "[ERROR] No se encontró el ejecutable Linux: $BINARY" >&2
    echo "Compila primero AstroLauncher.py con PyInstaller en Linux." >&2
    exit 1
fi
if [[ -z "$VERSION" ]]; then
    echo "[ERROR] No se pudo leer APP_VERSION de AstroLauncher.py." >&2
    exit 1
fi

for tool in dpkg dpkg-deb tar install; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "[ERROR] No se encontró '$tool'; instala las herramientas de empaquetado." >&2
        exit 1
    fi
done

LINUXDEPLOY="${LINUXDEPLOY:-linuxdeploy}"
APPIMAGETOOL="${APPIMAGETOOL:-appimagetool}"
export APPIMAGETOOL
if ! command -v "$LINUXDEPLOY" >/dev/null 2>&1 && [[ ! -x "$LINUXDEPLOY" ]]; then
    echo "[ERROR] Falta linuxdeploy; se necesita para generar el AppImage." >&2
    exit 1
fi
if ! command -v "$APPIMAGETOOL" >/dev/null 2>&1 && [[ ! -x "$APPIMAGETOOL" ]]; then
    echo "[ERROR] Falta appimagetool; se necesita para generar el AppImage." >&2
    exit 1
fi

ARCH="$(dpkg --print-architecture)"
DEB_ROOT="$ROOT_DIR/build/linux/deb-root"
APP_DIR="$ROOT_DIR/build/linux/AppDir"
ICON_FILE="$ROOT_DIR/build/linux/astrolauncher.png"
mkdir -p "$DEB_ROOT/DEBIAN" \
    "$DEB_ROOT/usr/bin" \
    "$DEB_ROOT/usr/share/applications" \
    "$DEB_ROOT/usr/share/icons/hicolor/512x512/apps" \
    "$APP_DIR/usr/bin" \
    "$APP_DIR/usr/share/icons/hicolor/512x512/apps"

python - "$ROOT_DIR/astrolc.png" "$ICON_FILE" <<'PY'
import sys
from PIL import Image

source, destination = sys.argv[1:]
with Image.open(source) as image:
    image = image.convert("RGBA")
    image.thumbnail((512, 512), Image.Resampling.LANCZOS)
    icon = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    icon.alpha_composite(image, ((512 - image.width) // 2, (512 - image.height) // 2))
    icon.save(destination, format="PNG")
with Image.open(destination) as icon:
    if icon.size != (512, 512):
        raise RuntimeError(f"El icono generado tiene un tamaño inesperado: {icon.size}")
PY

install -m 0755 "$BINARY" "$DEB_ROOT/usr/bin/astrolauncher"
install -m 0644 "$ICON_FILE" "$DEB_ROOT/usr/share/icons/hicolor/512x512/apps/astrolauncher.png"
cat > "$DEB_ROOT/usr/share/applications/astrolauncher.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=AstroLauncher
Comment=Launcher multiplataforma de Minecraft
Exec=astrolauncher
Icon=astrolauncher
Terminal=false
Categories=Game;
StartupNotify=true
DESKTOP
cat > "$DEB_ROOT/DEBIAN/control" <<CONTROL
Package: astrolauncher
Version: $VERSION
Section: games
Priority: optional
Architecture: $ARCH
Depends: libc6, libstdc++6, libtcl8.6, libtk8.6, libx11-6, libxext6, libxrender1, libxtst6, libxi6, libxss1, libxft2, libfontconfig1, libgl1
Maintainer: AstroSoftwareMoon
Description: AstroLauncher, launcher multiplataforma de Minecraft
 Gestiona perfiles y versiones de Minecraft con una interfaz gráfica.
CONTROL

dpkg-deb --build --root-owner-group "$DEB_ROOT" \
    "$ROOT_DIR/dist/AstroLauncher_${VERSION}_${ARCH}.deb"

install -m 0755 "$BINARY" "$APP_DIR/usr/bin/astrolauncher"
install -m 0644 "$ICON_FILE" "$APP_DIR/usr/share/icons/hicolor/512x512/apps/astrolauncher.png"
cat > "$APP_DIR/astrolauncher.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=AstroLauncher
Comment=Launcher multiplataforma de Minecraft
Exec=astrolauncher
Icon=astrolauncher
Terminal=false
Categories=Game;
StartupNotify=true
DESKTOP

cd "$ROOT_DIR/dist"
APPIMAGE_EXTRACT_AND_RUN=1 "$LINUXDEPLOY" \
    --appdir "$APP_DIR" \
    --executable "$APP_DIR/usr/bin/astrolauncher" \
    --desktop-file "$APP_DIR/astrolauncher.desktop" \
    --icon-file "$ICON_FILE" \
    --output appimage
APPIMAGE_FILE="$(find . -maxdepth 1 -type f -name '*.AppImage' -print -quit)"
if [[ -z "$APPIMAGE_FILE" ]]; then
    echo "[ERROR] linuxdeploy no generó el AppImage." >&2
    exit 1
fi
mv "$APPIMAGE_FILE" "AstroLauncher-${VERSION}-x86_64.AppImage"
tar -czf "AstroLauncher-Linux-x64.tar.gz" AstroLauncher-Linux

echo "Paquetes Linux generados en dist/:"
echo "  AstroLauncher_${VERSION}_${ARCH}.deb"
echo "  AstroLauncher-${VERSION}-x86_64.AppImage"
echo "  AstroLauncher-Linux-x64.tar.gz"
