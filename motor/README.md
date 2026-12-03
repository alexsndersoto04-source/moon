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

## Termux (Android)

Todo funciona con el Python estándar de Termux, sin paquetes extra:

```bash
pkg update
pkg install python git
git clone <repo> && cd moon/motor

# La UI en el navegador del dispositivo:
python3 motor.py ui --port 8080
# → http://localhost:8080

# Si quieres acceso desde la red local:
python3 motor.py ui --port 8080        # ya escucha en 0.0.0.0

# Expediciones largas en background (la pantalla se puede apagar):
termux-wake-lock
python3 motor.py expedition 500 &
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
