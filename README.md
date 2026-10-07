# 🚀 AstroLauncher v3.7

[![Discord](https://img.shields.io/badge/Discord-Soporte_Oficial-5865F2?logo=discord&logoColor=white)](https://discord.gg/eBszxvAuhN)
[![Platform](https://img.shields.io/badge/Plataforma-Windows_%7C_Linux_%7C_macOS-blue)](https://github.com)
[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-brightgreen)](https://python.org)
[![Build](https://img.shields.io/badge/Compilaci%C3%B3n-GitHub%20Actions%20(Autom%C3%A1tica)-success)](.github/workflows/build.yml)

**AstroLauncher** es un launcher moderno, rápido y visual de Minecraft desarrollado en Python con [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), completamente multiplataforma (funciona de forma nativa en **Windows**, **Linux** y **macOS**).

---

## 💬 Soporte y Comunidad

¿Tienes dudas, sugerencias o necesitas ayuda técnica?  
Únete a nuestro servidor oficial de Discord:  
👉 **[https://discord.gg/eBszxvAuhN](https://discord.gg/eBszxvAuhN)**

---

## ✨ Características Principales

- 🌐 **100% Multiplataforma**: Compatible con Windows (10/11), distribuciones Linux (Ubuntu, Debian, Fedora, Arch, etc.) y macOS (Intel y Apple Silicon).
- 👤 **Cuentas Premium y No Premium**:
  - Inicia sesión con tu cuenta oficial de **Microsoft / Mojang** (OAuth seguro con navegador local).
  - Modo **No Premium (Offline)** con soporte para skins personalizadas.
- 📦 **Explorador Modrinth Integrado**:
  - Busca e instala **Mods**, **Resourcepacks (Texturas)**, **Shaders** y **Modpacks** con 1 solo clic.
  - Actualización automática de mods instalados con comprobación de hashes sha1.
  - Corrección visual inteligente de scroll en búsquedas.
- ⚡ **Soporte de Loaders**:
  - Descarga e instalación automática de **Vanilla**, **Fabric** y **Forge**.
- 🎮 **Gestión Avanzada de Perfiles**:
  - Cada perfil cuenta con su propia carpeta aislada (mundos, mods, opciones y capturas independientes).
  - Asignación gráfica de memoria RAM y presets optimizados de JVM (G1GC, Aikar).
  - Exportación e importación de perfiles completos en `.zip`.
- 🌍 **Mundos y Copias de Seguridad**:
  - Backups de mundos en un clic, restauración y transferencia de mundos entre perfiles.
- ☁️ **Servidores Predeterminados y Monitor en Tiempo Real**:
  - Ping en tiempo real (MOTD, jugadores conectados, latencia y versión).
  - Filtro por categorías (Anarquía, Minijuegos, SMP, PvP, Favoritos) y botón para unirse directamente.
- 👕 **Skins y Capas**:
  - Vista previa en tiempo real de skins locales.
  - Búsqueda y descarga de skins online por nombre de usuario (Dream, Technoblade, Notch...).
  - Gestor de capas oficiales de Mojang (equipar, alternar y ocultar capas asociadas a tu cuenta Microsoft).
- ⚙️ **Compilación Automática en GitHub**:
  - GitHub Actions compila automáticamente ejecutables nativos (`.exe` para Windows, binarios para Linux y macOS) en cada actualización.

---

## 🛠️ Cómo Subir este Proyecto a GitHub

Sigue estos sencillos pasos desde la terminal en esta carpeta:

```bash
# 1. Inicializar el repositorio Git local
git init

# 2. Agregar todos los archivos preparados
git add .

# 3. Crear el primer commit
git commit -m "AstroLauncher v3.7 - Soporte multiplataforma y CI"

# 4. Renombrar la rama a main
git branch -M main

# 5. Conectar con tu repositorio en GitHub (sustituye con tu URL)
git remote add origin https://github.com/TU_USUARIO/TU_REPOSITORIO.git

# 6. Subir el código
git push -u origin main
```

Una vez subido, entra a la pestaña **Actions** en tu repositorio de GitHub y verás cómo se compilan automáticamente las versiones para Windows, Linux y macOS.

---

## 📦 Descarga de Ejecutables Compilados

Una vez activado el flujo de GitHub Actions:
1. Ve a la pestaña **Actions** en GitHub.
2. Selecciona la última ejecución de **Build AstroLauncher**.
3. En la sección **Artifacts** al pie de la página, descarga el paquete correspondiente:
   - `AstroLauncher-Windows-x64.zip` (incluye `AstroLauncher.exe`)
   - `AstroLauncher-Linux-x64.tar.gz` (ejecutable para Linux)
   - `AstroLauncher-macOS-x64.zip` (ejecutable para macOS)

> 💡 **Para crear una Release oficial en GitHub:**  
> Simplemente crea una etiqueta de versión y súbela:
> ```bash
> git tag v3.7
> git push origin v3.7
> ```
> GitHub creará automáticamente una **Release** con los archivos listos para descargar.

---

## 💻 Compilación Local (Sin GitHub)

Si deseas compilar el ejecutable en tu propia computadora:

### En Windows:
Haz doble clic en `build.bat` o ejecuta:
```cmd
pip install -r requirements.txt
pyinstaller --noconsole --onefile --name AstroLauncher --collect-all customtkinter astrolauncher.py
```
El archivo ejecutable estará en `dist\AstroLauncher.exe`.

### En Linux / macOS:
Ejecuta el script:
```bash
chmod +x build.sh
./build.sh
```
El ejecutable estará disponible en `dist/AstroLauncher-linux` (o `dist/AstroLauncher-macos`).

---

## 🚀 Ejecutar desde el Código Fuente

Si solo deseas probar el launcher sin compilar:

```bash
# Instalar dependencias
pip install -r requirements.txt

# Ejecutar
python astrolauncher.py
```

---

## 📋 Requisitos del Sistema

- **Python**: 3.10 o superior.
- **Java**:
  - Minecraft 1.20.5+: Java 21 (Recomendado: [Eclipse Adoptium Temurin 21](https://adoptium.net/))
  - Minecraft 1.17 a 1.20.4: Java 17
  - Minecraft 1.16.5 o inferior: Java 8
- Conexión a internet para la descarga de recursos y versiones de Minecraft.

---

## 🤝 Soporte

Para reportar problemas o sugerir nuevas funciones, visita:
- **Discord oficial**: [https://discord.gg/eBszxvAuhN](https://discord.gg/eBszxvAuhN)
- **GitHub Issues**: Crea un issue en la pestaña correspondente de tu repositorio.

