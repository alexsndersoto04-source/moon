# NÉMORA: El último umbral

Juego independiente completo para Android y navegador. **No forma parte de CodeForge** y vive aislado en `juegos/nemora/`.

## Descarga

**[Descargar NÉMORA para Android (APK)](https://github.com/alexsndersoto04-source/moon/releases/download/nemora-v1.0.0/Nemora-1.0.0-debug.apk)**

[Página de la release y checksum](https://github.com/alexsndersoto04-source/moon/releases/tag/nemora-v1.0.0). El APK se publica con el nombre `Nemora-1.0.0-debug.apk`. Es una compilación debug firmada por Android e instalable directamente; no requiere cuenta, conexión ni permisos de Internet.

> Android puede solicitar autorización para instalar apps de origen desconocido. La primera versión tiene identificador `com.nemora.game.debug` para no interferir con futuras builds de producción.

## Jugar en navegador

```bash
cd juegos/nemora
npm install
npm start
```

Abre `http://localhost:4322`. Para generar la versión web offline y los assets Android:

```bash
npm run build:web
```

La salida queda en `dist/` y `android/app/src/main/assets/`.

## Compilar APK

Requisitos: Node.js 20+, JDK 17, Android SDK 35 y Gradle 8.10.

```bash
cd juegos/nemora
npm ci
npm test
npm run build:web
gradle -p android assembleDebug
```

APK resultante: `android/app/build/outputs/apk/debug/Nemora-1.0.0-debug.apk`.

El workflow `.github/workflows/nemora-android.yml` ejecuta las pruebas y compila el APK en un entorno Android limpio. El artefacto se llama `nemora-android-apk`.

## Contenido

- 4 capítulos con escenarios, puzles y dificultad propios.
- 12 recuerdos coleccionables y 3 finales.
- Sigilo, checkpoints, plataformas móviles, secuencias, ecos y persecución final.
- Controles táctiles multipunto, teclado, mando háptico opcional y pausa automática.
- Guardado local y selección de capítulos.
- Arte raster original con transparencia; nada de personajes formados por primitivas.
- Sonido generativo original, sin samples de terceros.
- PWA offline y shell Android nativa.

## Estructura

```text
src/                 Código del juego y shell HTML
src/assets/          Arte fuente y assets runtime
tools/               Procesado de arte y build web/Android
android/             Proyecto Android nativo
docs/GDD.md          Diseño de juego
test/                Pruebas de datos, assets y empaquetado
```

## Privacidad

No hay analítica, publicidad, cuentas ni solicitudes de red. El progreso se guarda únicamente en `localStorage` del dispositivo. La aplicación Android no solicita permiso de Internet.

## Nota de producción

Es un juego completo de escala independiente. Su acabado busca una dirección de arte cinematográfica y personajes pintados, pero no pretende igualar el presupuesto o volumen de animación de un estudio AA/AAA. Las poses secundarias se resuelven con transformaciones del rig 2D para mantener una silueta consistente.
