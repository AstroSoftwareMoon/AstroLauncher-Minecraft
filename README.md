<div align="center">

<img src="docs/banner.webp" alt="AstroLauncher: Minecraft Java Edition, listo para despegar" width="100%" />

<br />

[![Descargar](https://img.shields.io/badge/Descargar-Última_versión-ff9f43?style=for-the-badge&logo=github&logoColor=white)](../../releases/latest)
[![Discord](https://img.shields.io/badge/Discord-Únete-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/wPdVN2rhKy)

![Windows](https://img.shields.io/badge/Windows-0b1a3a?style=flat-square)
![macOS](https://img.shields.io/badge/macOS-0b1a3a?style=flat-square&logo=apple&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-0b1a3a?style=flat-square&logo=linux&logoColor=white)
![Android](https://img.shields.io/badge/Android_experimental-0b1a3a?style=flat-square&logo=android&logoColor=white)
![React](https://img.shields.io/badge/React-0b1a3a?style=flat-square&logo=react&logoColor=61dafb)
![Rust](https://img.shields.io/badge/Rust-0b1a3a?style=flat-square&logo=rust&logoColor=white)
![Tauri](https://img.shields.io/badge/Tauri_2-0b1a3a?style=flat-square&logo=tauri&logoColor=ffc131)

**Elige versión, elige mods y pulsa Jugar.**<br />
AstroLauncher descarga Minecraft, el Java que necesita y el loader, y lo deja todo listo.

[Descargar](#descargar) · [Qué puedes hacer](#qué-puedes-hacer) · [Android](#en-el-móvil) · [Preguntas](#preguntas-frecuentes) · [Desarrollo](#desarrollo)

<br />

<img src="docs/home.webp" alt="Pantalla de inicio con el perfil Supervivencia, un cohete despegando y la luna" width="92%" />

</div>

## Qué puedes hacer

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/fly.webp" alt="Instalación en curso, con un anillo de progreso alrededor de la luna" />
<h3>🚀 Jugar a cualquier versión</h3>
Estables, snapshots y clásicas. Mientras se instala, el progreso se dibuja como un anillo alrededor de la luna.
</td>
<td width="50%" valign="top">
<img src="docs/catalog.webp" alt="Catálogo de Modrinth con mods instalados" />
<h3>🧩 Instalar mods sin salir del launcher</h3>
Mods, modpacks, texturas, shaders y data packs de Modrinth, con las dependencias incluidas.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/profiles.webp" alt="Editor de perfiles con versión, loader y memoria" />
<h3>📦 Separar cada partida en su perfil</h3>
Cada perfil guarda su versión, mods, mundos y memoria. Con Fabric, Quilt, Forge o NeoForge.
</td>
<td valign="top">
<img src="docs/skins.webp" alt="Visor de skins en 3D" />
<h3>👕 Cambiar de skin</h3>
Pruébala en el visor 3D. Se ve dentro del juego también sin conexión.
</td>
</tr>
<tr>
<td valign="top">
<img src="docs/worlds.webp" alt="Lista de mundos con copias de seguridad" />
<h3>🌍 Proteger tus mundos</h3>
Haz copias de seguridad, restáuralas y entra directo a un mundo.
</td>
<td valign="top">
<img src="docs/servers.webp" alt="Lista de servidores con jugadores y ping" />
<h3>🛰️ Entrar a tus servidores</h3>
Mira cuánta gente hay y el ping antes de entrar, y guarda tus favoritos.
</td>
</tr>
</table>

<div align="center">
<img src="docs/light.webp" alt="AstroLauncher con el tema de día" width="80%" />
<br />
<sub>También hay tema de día. Las capturas usan datos de ejemplo.</sub>
</div>

## Descargar

Todo está en [**Releases**](../../releases/latest).

| Sistema | Archivo |
| --- | --- |
| **Windows** | `…_x64-setup.exe` |
| **macOS** (Intel y Apple Silicon) | `…_universal.dmg` |
| **Debian, Ubuntu y derivados** | `…_amd64.deb` |
| **Otras distribuciones de Linux** | `…_amd64.AppImage` |
| **Android** (experimental) | `…_android.apk` |

> [!NOTE]
> Los instaladores no llevan firma de Microsoft ni de Apple, así que el sistema puede avisarte la primera vez.
> Descárgalos solo desde esta página.

## En el móvil

<div align="center">
<img src="docs/android.webp" alt="La app de Android en vertical y en horizontal" width="100%" />
</div>

La app de Android ejecuta la **edición de PC** (Java), con controles táctiles, gracias al motor libre
[Amethyst](https://github.com/AngelAuraMC/Amethyst-Android).

La primera vez hay que entrar con una cuenta de Microsoft que tenga Minecraft comprado. Después puedes crear
cuentas locales y jugar sin conexión. Es una versión experimental: si algo falla, cuéntalo en Discord.

## Preguntas frecuentes

<details>
<summary><b>¿Puedo jugar sin conexión en el ordenador?</b></summary>
<br />

Sí: elige un nombre y pulsa Jugar. Los servidores que comprueban la cuenta, como Hypixel, solo aceptan cuentas de
Microsoft con Minecraft comprado.
</details>

<details>
<summary><b>¿Tengo que instalar Java?</b></summary>
<br />

No. El launcher descarga el Java oficial que necesita cada versión.
</details>

<details>
<summary><b>Vengo de la versión 4. ¿Pierdo mis mundos?</b></summary>
<br />

No. La 5.0 lee la configuración, los perfiles y los mundos de la misma carpeta. Aun así, haz una copia antes de actualizar.
</details>

<details>
<summary><b>¿Funciona OptiFine?</b></summary>
<br />

Sí, si ya lo has instalado con su propio instalador: AstroLauncher lo detecta.
</details>

## Desarrollo

La interfaz está hecha en **React y TypeScript** y el núcleo en **Rust**, unidos con **Tauri 2**. Necesitas Node 22, Rust
estable y las [dependencias de Tauri](https://v2.tauri.app/start/prerequisites/) de tu sistema.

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
| `src-tauri/src/` | Núcleo en Rust: descargas, loaders, lanzamiento, cuentas y skins |
| `android/` | Capa de AstroLauncher sobre Amethyst ([cómo compilarla](android/README.md)) |
| `legacy/` | La antigua versión 4.2.3, solo como referencia |

GitHub Actions compila todos los sistemas en cada push a `main` y publica una release al crear una etiqueta `v*`.

---

<div align="center">
<sub>AstroLauncher no es un producto oficial de Minecraft ni está asociado con Mojang o Microsoft.</sub>
</div>
