#!/usr/bin/env bash
# Descarga el motor Amethyst en una versión fija, le aplica la capa de AstroLauncher y compila el APK.
# Necesita JDK 21 y JDK 8, y ANDROID_HOME con las licencias del SDK aceptadas. Uso: ./build.sh [debug|release]
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
commit=9423d6054115767b56de7ed0b83ed18fc1eba3c2
kind="${1:-debug}"
work="${ASTRO_WORK:-$here/work}"

if [ ! -d "$work/.git" ]; then
  git init -q "$work"
  git -C "$work" remote add origin https://github.com/AngelAuraMC/Amethyst-Android.git
fi
cd "$work"
git fetch -q --depth 1 origin "$commit"
git checkout -qf "$commit"
git submodule update --init --recursive --depth 1
git apply "$here/astro.patch"
cp -r "$here/overlay/." .
[ "${2:-}" = "--prepare" ] && exit 0

chmod +x gradlew
./gradlew ":app_pojavlauncher:assemble${kind^}"
mkdir -p "$here/out"
cp "app_pojavlauncher/build/outputs/apk/$kind/app_pojavlauncher-$kind.apk" "$here/out/AstroLauncher-Android.apk"
echo "APK: $here/out/AstroLauncher-Android.apk"
