// NÉMORA — datos de campaña. Coordenadas en un mundo lógico de 720 px de alto.
export const GAME = {
  title: 'NÉMORA',
  subtitle: 'El último umbral',
  version: '1.0.0',
  gravity: 1700,
  playerSpeed: 290,
  jumpSpeed: 745,
};

const ground = (x, w, y = 620, type = 'concrete') => ({ x, y, w, h: 760 - y, type });
const platform = (x, y, w, type = 'metal') => ({ x, y, w, h: 28, type, oneWay: true });
const switchAt = (id, x, y, label, extra = {}) => ({ id, x, y, label, mode: 'toggle', ...extra });
const watcherAt = (x, y, minX, maxX, extra = {}) => ({ x, y, minX, maxX, dir: -1, ...extra });
const memoryAt = (id, x, y, title, text) => ({ id, x, y, title, text });
const checkpointAt = (x, y = 620) => ({ x, y });

export const LEVELS = [
  {
    id: 'city',
    number: 'I',
    name: 'La ciudad dormida',
    place: 'Sector residencial · Nivel 09',
    background: 'city',
    width: 6600,
    spawn: { x: 130, y: 500 },
    weather: 'rain',
    tint: '#87b7bd',
    objective: 'Sigue la señal hasta el elevador del sector.',
    platforms: [
      ground(0, 1120), ground(1220, 1380), ground(2780, 1120),
      ground(4120, 1280), ground(5520, 1080),
      platform(560, 500, 210), platform(1450, 498, 220),
      platform(1770, 408, 180), platform(3050, 496, 240),
      platform(3430, 398, 220), platform(4450, 498, 200),
      platform(4780, 405, 210), platform(5740, 496, 220),
    ],
    switches: [
      switchAt('city-gate-power', 1970, 620, 'Núcleo de compuerta', {
        objective: 'La compuerta está abierta. Cruza el sector sin ser detectada.',
        toast: 'La frecuencia responde. La compuerta se está abriendo.',
      }),
      switchAt('city-bridge', 3740, 620, 'Mando del puente', {
        objective: 'El puente de mantenimiento se ha desplegado.',
        toast: 'Engranajes ocultos despiertan bajo la lluvia.',
      }),
    ],
    bridges: [
      { id: 'city-gate', x: 2200, y: 350, w: 54, h: 270, switch: 'city-gate-power', type: 'gate' },
      { id: 'city-span', x: 3900, y: 574, w: 220, h: 26, switch: 'city-bridge', type: 'bridge' },
    ],
    watchers: [watcherAt(2520, 520, 2320, 2710), watcherAt(4570, 430, 4200, 4930)],
    covers: [
      { x: 2380, y: 500, w: 90, h: 120, type: 'cabinet' },
      { x: 4320, y: 500, w: 120, h: 120, type: 'cabinet' },
    ],
    shadows: [{ x: 2320, y: 500, w: 240, h: 120 }, { x: 4250, y: 480, w: 300, h: 140 }],
    checkpoints: [checkpointAt(140), checkpointAt(2920), checkpointAt(4700)],
    memories: [
      memoryAt('city-1', 675, 442, 'Una mañana cualquiera', 'Vera grabó esto antes del Apagón: «Si la ciudad vuelve a soñar, no la dejes soñar sola».'),
      memoryAt('city-2', 3535, 340, 'Turno de noche', 'Los técnicos no desaparecieron. Sus nombres fueron borrados de los turnos, uno por uno.'),
      memoryAt('city-3', 5850, 438, 'La promesa', 'Iria prometió volver con ayuda. Vera respondió: «Entonces aprenderé a esperar dentro».'),
    ],
    triggers: [
      { id: 'intro', x: 90, speaker: 'Iria', text: 'La señal de Vera terminó aquí. Once años después, su voz vuelve a latir bajo mis pies.', duration: 6 },
      { id: 'gate-hint', x: 1730, speaker: 'Iria', text: 'Esa cerradura vibra. Puedo excitarla con el diapasón.', duration: 4 },
      { id: 'watcher', x: 2260, speaker: 'Iria', text: 'Un celador. Su lente no atraviesa las sombras ni los armarios.', duration: 5 },
      { id: 'end', x: 6100, speaker: 'Vera · señal', text: 'No busques mi cuerpo, Iria. Busca la partitura.', duration: 5 },
    ],
    exit: { x: 6440, y: 480, w: 90, h: 140, label: 'Entrar en el archivo' },
    decor: [
      { type: 'sign', x: 350, y: 455, text: 'NIVEL 09' },
      { type: 'sign', x: 1850, y: 450, text: 'SUEÑO COLECTIVO' },
      { type: 'glyph', x: 2040, y: 470, text: '∿' },
      { type: 'sign', x: 5210, y: 455, text: 'ARCHIVO →' },
    ],
  },
  {
    id: 'cistern',
    number: 'II',
    name: 'El archivo de agua',
    place: 'Cisterna mayor · Memoria líquida',
    background: 'cistern',
    width: 7000,
    spawn: { x: 120, y: 500 },
    weather: 'drops',
    tint: '#78aaa9',
    objective: 'Cruza la cisterna y restaura las dos válvulas de presión.',
    platforms: [
      ground(0, 900, 620, 'stone'), ground(1040, 1010, 620, 'stone'),
      ground(2350, 1050, 620, 'stone'), ground(3800, 1200, 620, 'stone'),
      ground(5150, 1850, 620, 'stone'),
      platform(430, 498, 190, 'stone'), platform(1210, 496, 210),
      platform(1570, 400, 180), platform(2510, 496, 220),
      platform(2860, 398, 210), platform(3460, 498, 150),
      platform(3610, 400, 150), platform(4030, 496, 200),
      platform(4350, 396, 190), platform(5350, 496, 200),
      platform(5660, 398, 220), platform(6200, 496, 180),
    ],
    switches: [
      switchAt('cistern-timed', 1810, 620, 'Válvula de presión', {
        mode: 'timed', duration: 13, objective: 'La pasarela resistirá unos segundos. ¡Cruza!',
        toast: 'Presión liberada. La pasarela no permanecerá abierta mucho tiempo.',
      }),
      switchAt('cistern-a', 4140, 496, 'Válvula de memoria A', {
        objective: 'Una válvula canta. Falta su voz gemela.', toast: 'El agua repite un nombre: Vera.',
      }),
      switchAt('cistern-b', 4690, 620, 'Válvula de memoria B', {
        objective: 'Las dos voces abren el conducto inferior.', toast: 'Las voces se reconocen. El conducto está abierto.',
      }),
    ],
    bridges: [
      { id: 'cistern-span', x: 2050, y: 574, w: 300, h: 26, switch: 'cistern-timed', type: 'bridge' },
      { id: 'cistern-gate', x: 4930, y: 350, w: 58, h: 270, switch: 'cistern-b', requires: ['cistern-a', 'cistern-b'], type: 'gate' },
    ],
    watchers: [
      watcherAt(1430, 510, 1100, 1960),
      watcherAt(2800, 455, 2410, 3330, { range: 400 }),
      watcherAt(5520, 450, 5200, 6100, { range: 420 }),
    ],
    covers: [
      { x: 1300, y: 500, w: 100, h: 120, type: 'cabinet' },
      { x: 1600, y: 490, w: 110, h: 130, type: 'pipes' },
      { x: 2670, y: 490, w: 110, h: 130, type: 'cabinet' },
      { x: 5480, y: 485, w: 120, h: 135, type: 'pipes' },
    ],
    shadows: [
      { x: 1240, y: 490, w: 260, h: 130 }, { x: 2580, y: 470, w: 300, h: 150 },
      { x: 5400, y: 470, w: 330, h: 150 },
    ],
    checkpoints: [checkpointAt(130), checkpointAt(2440), checkpointAt(5230)],
    memories: [
      memoryAt('cistern-1', 1650, 342, 'El censo sumergido', 'Cada gota devuelve una voz. El archivo no guarda documentos: guarda recuerdos.'),
      memoryAt('cistern-2', 3010, 340, 'La primera partitura', 'Vera descubrió que una emoción compartida podía sincronizar a miles de durmientes.'),
      memoryAt('cistern-3', 5850, 340, 'Lo que Iria olvidó', 'Vera no fue tomada por la Máquina. Entró para sacar a Iria de ella.'),
    ],
    triggers: [
      { id: 'intro', x: 100, speaker: 'Iria', text: 'El aire sabe a cobre. Estas tuberías no transportan agua: transportan voces.', duration: 5 },
      { id: 'timed', x: 1580, speaker: 'Iria', text: 'Esa válvula cederá con un pulso. Después tendré que correr.', duration: 4 },
      { id: 'valves', x: 3920, speaker: 'Vera · señal', text: 'Dos frecuencias. Una sola puerta. No dejes que apague una voz.', duration: 5 },
      { id: 'truth', x: 5270, speaker: 'Iria', text: 'Yo estuve conectada. Vera ocupó mi lugar para que pudiera despertar.', duration: 5 },
    ],
    exit: { x: 6820, y: 480, w: 90, h: 140, label: 'Descender al coro' },
    decor: [
      { type: 'glyph', x: 700, y: 470, text: '≋' },
      { type: 'sign', x: 2200, y: 455, text: 'PRESIÓN · 13 s' },
      { type: 'glyph', x: 4210, y: 340, text: 'A' },
      { type: 'glyph', x: 4740, y: 490, text: 'B' },
    ],
  },
  {
    id: 'choir',
    number: 'III',
    name: 'La partitura humana',
    place: 'El Coro · Cámara de sincronía',
    background: 'choir',
    width: 7300,
    spawn: { x: 120, y: 500 },
    weather: 'dust',
    tint: '#82b9b3',
    objective: 'Interpreta la secuencia del Coro: III · I · II.',
    platforms: [
      ground(0, 1250, 620, 'ceramic'), ground(1370, 1000, 620, 'ceramic'),
      ground(2520, 920, 620, 'ceramic'), ground(3650, 1100, 620, 'ceramic'),
      ground(4970, 2330, 620, 'ceramic'),
      platform(430, 498, 180, 'ceramic'), platform(720, 398, 190, 'ceramic'),
      platform(1480, 496, 190, 'ceramic'), platform(1800, 398, 180, 'ceramic'),
      platform(2110, 498, 170, 'ceramic'), platform(2670, 496, 180, 'ceramic'),
      platform(2960, 396, 200, 'ceramic'), platform(3760, 496, 170, 'ceramic'),
      platform(4030, 396, 180, 'ceramic'), platform(4470, 496, 160, 'ceramic'),
      platform(5160, 496, 190, 'ceramic'), platform(5460, 394, 200, 'ceramic'),
      platform(5970, 496, 180, 'ceramic'), platform(6250, 396, 200, 'ceramic'),
    ],
    switches: [
      switchAt('choir-1', 1050, 620, 'Tono I', { sequence: 'choir-entry', order: 1 }),
      switchAt('choir-2', 1530, 496, 'Tono II', { sequence: 'choir-entry', order: 2 }),
      switchAt('choir-3', 2150, 620, 'Tono III', { sequence: 'choir-entry', order: 3 }),
      switchAt('choir-a', 3850, 496, 'Pulso izquierdo', {
        mode: 'timed', duration: 16, sequence: 'choir-heart', pair: 'choir-b',
        toast: 'El hemisferio izquierdo despierta.',
      }),
      switchAt('choir-b', 4520, 496, 'Pulso derecho', {
        mode: 'timed', duration: 16, sequence: 'choir-heart', pair: 'choir-a',
        toast: 'El hemisferio derecho responde.',
      }),
    ],
    sequences: {
      'choir-entry': { order: ['choir-3', 'choir-1', 'choir-2'], progress: 0, complete: false },
      'choir-heart': { order: ['choir-a', 'choir-b'], progress: 0, complete: false, simultaneous: true },
    },
    bridges: [
      { id: 'choir-entry-gate', x: 2320, y: 330, w: 60, h: 290, sequence: 'choir-entry', type: 'gate' },
      { id: 'choir-echo-a', x: 3440, y: 540, w: 210, h: 24, sequence: 'choir-entry', type: 'bridge' },
      { id: 'choir-heart-gate', x: 4770, y: 320, w: 62, h: 300, sequence: 'choir-heart', type: 'gate' },
      { id: 'choir-echo-b', x: 4750, y: 540, w: 220, h: 24, sequence: 'choir-heart', type: 'bridge' },
    ],
    echoes: [
      { x: 2390, y: 510, w: 130, h: 22 }, { x: 2760, y: 420, w: 130, h: 22 },
      { x: 3220, y: 500, w: 120, h: 22 }, { x: 5330, y: 420, w: 120, h: 22 },
      { x: 5780, y: 500, w: 120, h: 22 }, { x: 6220, y: 410, w: 120, h: 22 },
    ],
    watchers: [
      watcherAt(2850, 460, 2550, 3380, { range: 390 }),
      watcherAt(5290, 440, 5000, 5880, { range: 430 }),
      watcherAt(6480, 410, 6200, 6900, { range: 380 }),
    ],
    covers: [
      { x: 2720, y: 480, w: 100, h: 140, type: 'cabinet' },
      { x: 5170, y: 470, w: 120, h: 150, type: 'pipes' },
      { x: 6300, y: 460, w: 100, h: 160, type: 'cabinet' },
    ],
    shadows: [{ x: 2600, y: 460, w: 350, h: 160 }, { x: 5100, y: 450, w: 380, h: 170 }],
    checkpoints: [checkpointAt(130), checkpointAt(2580), checkpointAt(5030)],
    memories: [
      memoryAt('choir-1m', 820, 340, 'La partitura', 'Tres tonos abren la carne de la Máquina. La secuencia estaba escondida en una nana.'),
      memoryAt('choir-2m', 3150, 338, 'El propósito', 'El Coro no controla por crueldad. Predice el dolor y lo evita quitando la elección.'),
      memoryAt('choir-3m', 6360, 338, 'La voz de Vera', 'Vera sostiene la disonancia para que el Coro no pueda cerrar la puerta tras Iria.'),
    ],
    triggers: [
      { id: 'intro', x: 100, speaker: 'Iria', text: 'La nana de Vera. Tres tonos: el último, el primero y el del medio.', duration: 5 },
      { id: 'sequence', x: 880, speaker: 'Sistema', text: 'CERRADURA ACÚSTICA · ORDEN: III — I — II', duration: 5 },
      { id: 'wrong', x: 2200, speaker: 'Iria', text: 'La cerradura escucha. Si me equivoco, tendré que empezar la frase.', duration: 4 },
      { id: 'heart', x: 3660, speaker: 'Vera · señal', text: 'Los dos pulsos deben sonar antes de que muera el primero.', duration: 5 },
      { id: 'core', x: 6740, speaker: 'Iria', text: 'Vera está al otro lado. Ya no hay partitura que me detenga.', duration: 4 },
    ],
    exit: { x: 7110, y: 480, w: 90, h: 140, label: 'Ascender al núcleo' },
    decor: [
      { type: 'glyph', x: 1080, y: 480, text: 'I' },
      { type: 'glyph', x: 1560, y: 345, text: 'II' },
      { type: 'glyph', x: 2180, y: 480, text: 'III' },
      { type: 'sign', x: 600, y: 450, text: 'III · I · II' },
      { type: 'sign', x: 5750, y: 450, text: 'NO HAY SILENCIO SIN VOCES' },
    ],
  },
  {
    id: 'dawn',
    number: 'IV',
    name: 'El último umbral',
    place: 'Pozo de ventilación · Amanecer',
    background: 'dawn',
    width: 6400,
    spawn: { x: 120, y: 500 },
    weather: 'ash',
    tint: '#d0b78a',
    objective: 'Asciende por el pozo y alcanza el núcleo antes del colapso.',
    platforms: [
      ground(0, 980, 620, 'rust'), ground(1120, 780, 620, 'rust'),
      ground(2050, 720, 620, 'rust'), ground(2940, 650, 620, 'rust'),
      ground(3780, 830, 620, 'rust'), ground(4820, 1580, 620, 'rust'),
      platform(480, 498, 180, 'rust'), platform(820, 396, 170, 'rust'),
      platform(1220, 498, 190, 'rust'), platform(1550, 396, 180, 'rust'),
      platform(2150, 496, 170, 'rust'), platform(2460, 392, 170, 'rust'),
      platform(3040, 496, 170, 'rust'), platform(3350, 392, 170, 'rust'),
      platform(3890, 496, 170, 'rust'), platform(4160, 392, 170, 'rust'),
      platform(4470, 290, 190, 'rust'), platform(4950, 496, 170, 'rust'),
      platform(5210, 392, 170, 'rust'), platform(5510, 286, 390, 'rust'),
    ],
    movers: [
      { id: 'lift-a', x: 1900, y: 530, w: 150, h: 24, axis: 'x', range: 0, speed: 0, phase: 0 },
      { id: 'lift-b', x: 2770, y: 500, w: 170, h: 24, axis: 'y', range: 150, speed: 0.8, phase: 1 },
      { id: 'lift-c', x: 3590, y: 480, w: 190, h: 24, axis: 'y', range: 180, speed: 0.7, phase: 2.5 },
      { id: 'lift-d', x: 4610, y: 450, w: 210, h: 24, axis: 'y', range: 190, speed: 0.9, phase: 4 },
    ],
    switches: [
      switchAt('dawn-release', 4255, 392, 'Seguro del núcleo', {
        once: true, objective: 'El núcleo está expuesto. Llega hasta Vera.',
        toast: 'El pozo se pliega. No mires abajo.',
      }),
    ],
    bridges: [],
    watchers: [watcherAt(1660, 450, 1180, 1840, { range: 380 }), watcherAt(4050, 400, 3820, 4510, { range: 400 })],
    covers: [{ x: 1380, y: 490, w: 110, h: 130, type: 'cabinet' }, { x: 3960, y: 470, w: 120, h: 150, type: 'pipes' }],
    shadows: [{ x: 1320, y: 480, w: 280, h: 140 }, { x: 3900, y: 450, w: 300, h: 170 }],
    checkpoints: [checkpointAt(130), checkpointAt(2130), checkpointAt(3850), checkpointAt(4900)],
    memories: [
      memoryAt('dawn-1', 900, 338, 'El precio del orden', 'Sin el Coro, los trenes se detendrán y las compuertas olvidarán sus turnos. La libertad no será cómoda.'),
      memoryAt('dawn-2', 2550, 334, 'La otra versión', 'Vera vio un futuro donde Iria gobernaba la Máquina con bondad. También vio cuánto duraba esa bondad.'),
      memoryAt('dawn-3', 5300, 334, 'La tercera vía', 'Una partitura puede gobernar o acompañar. Todo depende de si deja responder a las voces.'),
    ],
    triggers: [
      { id: 'intro', x: 100, speaker: 'Iria', text: 'El núcleo está sobre la tormenta. Vera, si puedes oírme, voy a sacarte.', duration: 5 },
      { id: 'release', x: 4210, speaker: 'Vera · señal', text: 'Cuando sueltes el seguro, el pozo perderá su forma. No te detengas.', duration: 5 },
      { id: 'choice', x: 5480, speaker: 'Vera · señal', text: 'No vine a destruirla, Iria. Vine a enseñarle a escuchar.', duration: 5 },
    ],
    exit: { x: 5740, y: 136, w: 150, h: 150, label: 'Hablar con el núcleo', core: true },
    decor: [
      { type: 'sign', x: 500, y: 450, text: 'VENTILACIÓN ↑' },
      { type: 'glyph', x: 4255, y: 265, text: '∿' },
      { type: 'sign', x: 5480, y: 430, text: 'NÚCLEO' },
    ],
  },
];

export const ENDINGS = {
  free: {
    title: 'La ciudad despierta',
    kicker: 'FINAL · PUERTA ABIERTA',
    text: 'Iria rompe la partitura. Millones de ojos se abren a la vez. Los trenes se detienen, las compuertas quedan mudas y, por primera vez en once años, Némora debe decidir qué hacer con su mañana. Vera toma la mano de su hermana. El silencio ya no es obediencia: es el instante anterior a una respuesta.',
  },
  control: {
    title: 'Una mano bondadosa',
    kicker: 'FINAL · LA NUEVA DIRECTORA',
    text: 'Iria ocupa el centro del Coro y devuelve a Vera a la superficie. Bajo su cuidado, nadie vuelve a pasar hambre ni miedo. Cada noche, la ciudad sueña el mismo sueño amable. Vera nunca deja de buscar una grieta en esa perfección, ni Iria deja de preguntarse por qué su hermana ya no sonríe al dormir.',
  },
  listen: {
    title: 'La partitura incompleta',
    kicker: 'FINAL VERDADERO · TODAS LAS MEMORIAS',
    text: 'Con los recuerdos reunidos, Iria no destruye la Máquina ni la gobierna: le devuelve todas las voces que había borrado. El Coro duda. Después, por primera vez, pregunta. Las compuertas se abren desde dentro. Vera despierta junto a su hermana mientras Némora comienza una conversación que ninguna de las dos podrá controlar.',
  },
};
