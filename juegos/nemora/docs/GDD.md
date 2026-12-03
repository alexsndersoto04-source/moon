# NÉMORA: El último umbral

## Visión

Aventura cinematográfica 2D de puzles, sigilo y exploración. Iria, una ingeniera de mantenimiento, desciende a Némora para encontrar a su hermana Vera, cuya señal reapareció once años después del Apagón. La Máquina que administra la ciudad no es un villano convencional: evita el sufrimiento retirando la capacidad de elegir.

NÉMORA toma del lenguaje de las aventuras cinematográficas independientes la atmósfera, la lectura visual y la vulnerabilidad, pero utiliza personajes, mundo, historia, puzles y mecánica propios. No reproduce assets, nombres, escenas ni diseños de otros juegos.

## Pilares

1. **Fragilidad, no combate.** Iria no lleva armas. Los celadores se evitan, se distraen o se interrumpen con resonancia.
2. **La escucha como mecánica.** El diapasón abre frecuencias, revela plataformas de eco y muestra recuerdos.
3. **Escenario que cuenta la historia.** Los carteles, la infraestructura y las memorias sustituyen a las exposiciones largas.
4. **Decisiones sin maniqueísmo.** Los finales consideran el coste de la libertad, el orden y la autonomía de la Máquina.

## Controles

- Movimiento: stick táctil izquierdo o A/D, flechas.
- Salto: botón SALTO o Espacio. Mantener para ganar altura.
- Agacharse y ocultarse: botón inferior o S/C.
- Resonancia: botón ∿ o Q. Afecta a mecanismos y celadores dentro del radio.
- Interactuar: botón contextual o E.
- Pausa: II o Escape. En Android, botón Atrás.

## Capítulos

| Capítulo | Lugar | Mecánica dominante | Duración orientativa |
|---|---|---|---|
| I · La ciudad dormida | Sector residencial | Movimiento, resonancia, primer sigilo | 5–7 min |
| II · El archivo de agua | Cisterna mayor | Pasarela temporizada, válvulas, cobertura | 6–8 min |
| III · La partitura humana | El Coro | Secuencias acústicas, plataformas de eco | 7–9 min |
| IV · El último umbral | Pozo de ventilación | Ascenso, plataformas móviles, colapso | 6–8 min |

Cada capítulo contiene tres recuerdos. Los doce recuerdos desbloquean el tercer final.

## Accesibilidad y mobile

- Controles táctiles multipunto, botones grandes y modo para mano izquierda.
- Opacidad táctil configurable.
- Vibración opcional.
- Reducción de sacudidas de cámara.
- Subtítulos siempre activos y nombres de hablante.
- Checkpoints frecuentes; no hay game over permanente.
- Diseño horizontal 16:9 adaptable a pantallas panorámicas.
- Sin conexión, anuncios, compras, cuentas ni recopilación de datos.

## Tecnología

Canvas 2D con JavaScript, bucle físico fijo a 60 Hz, arte WebP con alfa, audio WebAudio generativo y shell Android nativa con WebView. El build de producción se empaqueta como IIFE para funcionar desde `file:///android_asset/` sin servidor ni permisos de Internet.
