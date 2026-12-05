# Lingua Live · Android

Aplicación Android independiente del resto del repositorio. Traduce texto con actualización diferida y voz por frases; permite escuchar, copiar y compartir resultados, cambiar idiomas y consultar/borrar un historial local.

## Uso y límites

- Android 6.0 o superior, conexión a Internet y un servicio de reconocimiento de voz instalado. El micrófono se solicita únicamente al usar voz.
- El texto se envía al servicio público **MyMemory** (sin clave), que impone cuotas, un límite de 500 bytes por solicitud y puede no admitir determinados pares o fallar. No enviar datos sensibles. No es un servicio contratado ni se garantiza disponibilidad, privacidad contractual o calidad profesional.
- La transcripción y la síntesis usan los motores instalados en el dispositivo; algunos idiomas requieren descargar voces desde los ajustes de Android. La naturalidad y los resultados parciales dependen del motor. La escucha termina al finalizar cada frase; no es interpretación continua simultánea.
- Solo se guardan localmente las traducciones solicitadas con el botón o finalizadas por voz. El historial se puede borrar. La aplicación no requiere una cuenta.

## Compilar

En Android Studio, abre esta carpeta como proyecto y usa JDK 17 y SDK Android 35. También se puede ejecutar `gradle testDebugUnitTest assembleDebug` con Gradle 8.9. El APK de depuración se genera en `app/build/outputs/apk/debug/app-debug.apk`. El flujo de GitHub Actions compila el mismo APK y lo publica como artefacto. Es un APK firmado con la clave de depuración, apropiado para pruebas, no para distribución en Play Store. Para producción se requiere una clave de firma propia y una revisión de seguridad, privacidad, cuotas y proveedores.
