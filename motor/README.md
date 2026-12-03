# MOTOR — motor matemático auto-aprendizaje

Motor de resolución y exploración de problemas matemáticos, 100 % Python
(stdlib, sin dependencias externas). Genera problemas con ground truth exacto,
los resuelve con álgebra simbólica/patrones/probabilidad, verifica cada
resultado y **aprende** de sus éxitos (bandits Thompson por dominio y por
solver, heurísticas destiladas, base de conocimiento SQLite). Opcionalmente
usa un LLM gratuito (OpenRouter, Groq, Gemini, Cerebras…) para problemas
verbales que el motor local no alcanza.

```
motor/
├── motor.py          # CLI
├── engine/           # el cerebro (expr, algebra, patterns, probability,
│                     # knowledge, llm, explorer, orchestrator, config, numbers)
├── ui/               # interfaz web (http.server stdlib, sin CDN)
├── tests/            # suite de verificación (108 tests)
├── tools/run_suite.py
└── data/             # base de conocimiento + config.json  (git ignorado)
```

## Uso rápido

¿Estás en **Termux/Android**? Ve directo a
[Instalar en Termux](#instalar-en-termux-android) (instalador de un comando).

```bash
cd motor

# Resolver
python3 motor.py solve "x^2 - 5x + 6 = 0"
python3 motor.py solve "1, 2, 4, 8, 16, ..."
python3 motor.py solve "factoriza 360"

# Explorar y aprender
python3 motor.py explore 10 --solve
python3 motor.py expedition 100            # campaña autónoma (sin LLM)

# Interfaz web (localhost:8080)
python3 motor.py ui

# Base de conocimiento
python3 motor.py stats
```

## Verificación

```bash
python3 tools/run_suite.py           # ~4 s: 108 tests + expedición 200
python3 tools/run_suite.py --full    # + suite de familias por pipeline
```

## Configurar un LLM (opcional)

1. Abre la UI → pestaña **Configuración** (o edita `data/config.json`).
2. Elige un proveedor con tier gratuito (Groq, OpenRouter `:free`, Gemini…),
   pega tu API key y actívalo. Las claves se guardan solo en
   `data/config.json` (permisos 600, ignorado por git) y nunca se imprimen
   completas en la UI.
3. Alternativa por variable de entorno: `MOTOR_API_GROQ=sk-…`.
4. Prueba con `python3 motor.py test-llm` o el botón "Probar conexión".

Sin LLM el motor resuelve solo (~95 %+ de los problemas generados); con LLM
además ataca problemas verbales y preguntas abiertas (`motor.py ask "…"`).

## Sync opcional con Supabase

En **Configuración → Supabase**: crea la tabla `motor_knowledge` con el SQL
que muestra la pantalla, pega tu URL y anon key, y pulsa *Sincronizar*.
Los problemas se empujan con upsert por `fingerprint`.

## Instalar en Termux (Android)

MOTOR es 100 % stdlib: solo necesita el Python de Termux (3.10+), sin
paquetes externos. Elige una de las tres formas:

### Opción 1 — Instalador de un comando (recomendada)

Pega esto en Termux y listo: descarga el release `v1.0.0`, instala Python si
falta y deja el comando `motor` disponible **desde cualquier carpeta**:

```bash
curl -fsSL https://raw.githubusercontent.com/alexsndersoto04-source/moon/v1.0.0/motor/install-termux.sh | bash
```

Opciones del instalador: `--port N` (crea además `motor-ui` con ese puerto),
`--dest DIR` (dónde instalar; por defecto `$HOME/.motor`), `--no-verify`.

### Opción 2 — Paquete descargable (sin git ni pipe a bash)

Descarga en el navegador del teléfono (o con `curl`) el paquete del release
[v1.0.0](https://github.com/alexsndersoto04-source/moon/releases/tag/v1.0.0)
— botón **Source code (tar.gz)** o **(zip)**; el motor vive en `motor/`:

```bash
# tar.gz (Termux trae tar incluido)
curl -LO https://github.com/alexsndersoto04-source/moon/archive/refs/tags/v1.0.0.tar.gz
tar xzf v1.0.0.tar.gz
cd moon-1.0.0/motor && bash install-termux.sh

# o el .zip desde el navegador:
pkg install -y unzip
unzip v1.0.0.zip && cd moon-1.0.0/motor && bash install-termux.sh
```

### Opción 3 — Clonar el repositorio

```bash
pkg install -y git python
git clone -b arena/08809ea7-moon https://github.com/alexsndersoto04-source/moon.git
cd moon/motor && bash install-termux.sh
```

Al estar dentro de un clon git, el instalador enlaza el comando `motor`
directamente a la copia: `git pull` + volver a ejecutar el instalador
(actualiza sin tocar tu `data/`).

### Uso diario (ya con el comando `motor` instalado)

```bash
motor solve "x^2 - 5x + 6 = 0"      # resolver
motor solve "1, 2, 4, 8, 16, ..."   # secuencias
motor explore 10 --solve            # explorar problemas nuevos
motor expedition 100                # campaña de aprendizaje
motor stats                         # base de conocimiento
motor ui                            # interfaz web → http://localhost:8080
```

Para abrir la UI en el navegador del teléfono:

```bash
motor ui &                          # o: motor ui --port 8080 &
termux-open-url http://localhost:8080    # opcional: pkg install termux-api
```

Expediciones largas en background (la pantalla se puede apagar):

```bash
termux-wake-lock
motor expedition 500 &
```

Notas:
- SQLite viene incluido en Termux; la base vive en `data/motor.db`
  (WAL mode, segura ante cierres).
- `data/` y `config.json` están en `.gitignore`: **nunca subas tus API keys**.
- Para backup: `curl http://localhost:8080/api/export` o copia `data/`.
- Rendimiento típico en un teléfono: ~400 solves/s en el pipeline local.

## Diseño

- **Nada de `eval`**: parser/tokenizer propio (`engine/expr.py`) con
  aritmética exacta (`Fraction`) y raíces de radicales exactas cuando aplica.
- **Ground truth por construcción**: cada problema generado conoce su
  respuesta; cada solución se verifica sustituyendo antes de guardarse.
- **Aprendizaje real**: los bandits Thompson eligen dominio y solver según
  éxitos pasados (tabla `solvers`/`hypotheses`); las expedición mutan y
  componen problemas resueltos para endurecer el pipeline.
- **LLM como refuerzo, no como dependencia**: caché local, reintentos con
  backoff, y degradación honesta (si no hay proveedor, lo dice).
