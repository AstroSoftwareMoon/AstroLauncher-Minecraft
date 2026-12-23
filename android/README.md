# AstroLauncher para Android

Ejecuta Minecraft: Java Edition en el móvil. Usa el motor libre
[Amethyst](https://github.com/AngelAuraMC/Amethyst-Android) (LGPL-3.0), que trae Java para Android,
la traducción de OpenGL y los controles táctiles. Aquí solo está lo que cambia AstroLauncher:

- `astro.patch`: nombre, colores, botones, enlaces y descarga automática de Java 8.
- `overlay/`: iconos y fondo.
- `build.sh`: descarga el motor en una versión fija, aplica los cambios y compila.

Necesitas JDK 21, JDK 8 (lo pide un módulo del motor) y el SDK de Android.

```bash
export ANDROID_HOME=~/Android/Sdk
./build.sh            # deja out/AstroLauncher-Android.apk
```

## Firma

GitHub Actions compila el APK en cada push. Para que lo firme y lo añada a las releases, el repositorio
necesita dos secretos (Settings → Secrets and variables → Actions):

| Secreto | Valor |
| --- | --- |
| `ASTRO_KEYSTORE_BASE64` | El archivo `.jks` en base64 (`base64 -w0 astrolauncher.jks`) |
| `ASTRO_KEYSTORE_PASSWORD` | La contraseña del archivo |

Sin ellos sale un APK de pruebas, que no se publica. Guarda una copia de la clave fuera de GitHub: Android
solo acepta actualizaciones firmadas con la misma. En local, usa `./build.sh release` con `ASTRO_KEYSTORE`
(ruta al `.jks`) y `ASTRO_KEYSTORE_PASSWORD`.

Hay que iniciar sesión una vez con una cuenta de Microsoft que tenga Minecraft: Java Edition. Después
se pueden crear cuentas locales y jugar sin conexión. Sin el juego comprado queda la demo.

Los cambios de esta carpeta sobre Amethyst se publican también bajo LGPL-3.0.
