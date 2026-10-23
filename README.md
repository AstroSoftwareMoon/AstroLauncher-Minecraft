<div align="center">

<img src="astrolc.png" alt="AstroLauncher Logo" width="140" />

# ✦ AstroLauncher 4.2.3 · Liquid Glass Edition

**Launcher de Minecraft multiplataforma (Windows, macOS y Linux) con estética Apple Liquid Glass.**

[![Discord](https://img.shields.io/badge/Discord-Únete%20a%20la%20comunidad-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/wPdVN2rhKy)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-38bdf8?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Plataformas](https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-6366f1?style=for-the-badge)](#instalación-y-ejecución)

</div>

---

## ✨ Características Principales

- **Diseño Apple Liquid Glass**: Interfaz con paneles traslúcidos de cristal esmerilado sobre fondo dinámico (`fondo.jpg`), bordes especulares anti-alias sin artefactos en las esquinas y controles en forma de cápsula.
- **Selector de Versiones Integrado (Sin Ventanas Emergentes)**:
  - Catálogo oficial completo de Mojang sincronizado en vivo (**900+ versiones**: **Release**, **Snapshot**, **Beta** y **Alpha**).
  - Desplegable integrado dentro de la propia ventana principal con búsqueda instantánea, filtros por tipo y scroll rápido infinito.
- **Skins Visibles Dentro del Juego (Offline y Premium)**:
  - Inyección automática del pack de skin (`AstroSkinPack`) para que tu skin y modelo de brazos (`Clásico 4px` o `Slim 3px`) se vean dentro de la partida en cualquier versión de Minecraft, incluso en modo **Offline**.
  - Visor 2D de cuerpo completo y cabeza 2D completa con capa de sombrero en el perfil superior.
- **Soporte Nativo de Mod Loaders**: **Vanilla**, **Fabric**, **Forge** y **OptiFine**.
- **Catálogo Integrado de Modrinth**: Instala y actualiza **Mods**, **Shaders**, **Resource Packs**, **Data Packs** e importa modpacks `.mrpack`.
- **Gestión de Mundos y Servidores**: Copias de seguridad (`.zip`) con restauración en un clic y lista de servidores con ping en tiempo real.
- **Versiones instaladas**: consulta y elimina las versiones descargadas; el launcher avisa si una versión está asignada a perfiles.
- **Noticias y actualizaciones**: últimas noticias y versiones disponibles desde GitHub Releases; el aviso aparece una sola vez por cada nueva versión, sin actualizaciones automáticas.
- **Icono Oficial (`astrolc.png` / `astrolc.ico`)**: Aplicado automáticamente en la ventana, barra de tareas y acceso directo del Escritorio en Windows, macOS y Linux.

---

## 💬 Comunidad Oficial en Discord

Únete a nuestro servidor de Discord para soporte, actualizaciones y jugar con la comunidad:

👉 **[https://discord.gg/wPdVN2rhKy](https://discord.gg/wPdVN2rhKy)**

---

## 📥 Descarga Directa (Releases)

Puedes descargar el ejecutable ya compilado para tu sistema operativo desde la sección **[Releases](../../releases)**:

- 🪟 **Windows**: `AstroLauncher-Windows.exe`
- 🍎 **macOS**: `AstroLauncher-macOS`
- 🐧 **Linux**: paquete `.deb` para Debian/Ubuntu, `.AppImage` portable y `.tar.gz`.

> **Requisito para jugar a Minecraft**: Tener instalado **Java 17** o **Java 21** (por ejemplo, [Adoptium Temurin](https://adoptium.net/)).

---

## 🛠️ Ejecutar desde el Código Fuente

```bash
pip install -r requirements.txt
python AstroLauncher.py
```

Para crear el acceso directo en el Escritorio con el icono oficial `astrolc.png`:

```bash
python AstroLauncher.py --install
```

---

## ⚙️ Compilación Automática en GitHub Actions

Este repositorio incluye el flujo [`.github/workflows/build.yml`](.github/workflows/build.yml), que compila automáticamente los ejecutables independientes de **Windows**, **macOS** y **Linux** (empaquetando `astrolc.png`, `astrolc.ico` y `fondo.jpg`) en cada *push* y los publica directamente en **GitHub Releases** al crear un tag `v*`.

### Compilación local para Linux

En Debian/Ubuntu instala `python3`, `python3-tk`, `python3-venv`, `dpkg-dev`, `patchelf`, `linuxdeploy`, `appimagetool` y Java 17 o 21. Después ejecuta:

```bash
chmod +x build.sh package_linux.sh
./build.sh
```

Se crearán `.deb`, `.AppImage` y `.tar.gz` dentro de `dist/`. Las noticias y el comprobador de actualizaciones consultan la API de GitHub Releases; el repositorio debe ser público para que los clientes puedan acceder sin credenciales.
