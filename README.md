<div align="center">

<img src="public/icon.svg" alt="Logo de AstroLauncher" width="140" />

# AstroLauncher

**Launcher de Minecraft: Java Edition para Windows, macOS y Linux.**

[![Discord](https://img.shields.io/badge/Discord-Únete-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/wPdVN2rhKy)

</div>

## Qué hace

- **Juega sin conexión o con cuenta de Microsoft.** Sin conexión basta con elegir un nombre.
- **Todas las versiones** de Mojang: estables, snapshots y clásicas. El Java que necesita cada una se descarga solo.
- **Fabric, Quilt, Forge y NeoForge** se instalan desde el launcher. OptiFine se detecta si ya lo has instalado.
- **Catálogo de Modrinth**: mods, modpacks `.mrpack`, texturas, shaders y data packs, con sus dependencias.
- **Perfiles separados**, cada uno con su versión, mods, mundos, memoria y argumentos.
- **Mundos y servidores**: copias de seguridad, ping en directo y entrada directa.
- **Skins** con visor 3D, visibles dentro del juego también sin conexión.

## Descargar

En [Releases](../../releases): instalador `.exe` para Windows, `.dmg` para macOS, y `.deb` o `.AppImage` para Linux.

## Desarrollo

Necesitas Node 22, Rust estable y las [dependencias de Tauri 2](https://v2.tauri.app/start/prerequisites/) de tu sistema.

```bash
npm install
npm run tauri dev     # abre la app con recarga en caliente
npm run dev           # solo la interfaz, en el navegador y con datos de ejemplo
npm run tauri build   # genera los instaladores
cargo test --manifest-path src-tauri/Cargo.toml
```

| Carpeta | Contenido |
| --- | --- |
| `src/` | Interfaz en React y TypeScript |
| `src-tauri/src/` | Núcleo en Rust: descargas, loaders, lanzamiento, cuentas, skins |
| `android/` | Capa de AstroLauncher sobre el motor Amethyst para móvil (en preparación, sin APK publicado) |
| `legacy/` | La versión 4.2.3 en Python, como referencia |

GitHub Actions compila los tres sistemas en cada push a `main` y publica una release al crear un tag `v*`.

## Comunidad

[Discord](https://discord.gg/wPdVN2rhKy)
