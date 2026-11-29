# Investigador local

Aplicación independiente de CodeForge para investigar preguntas y datos reales en Termux. Usa Python y SQLite, sin paquetes externos. No es un sistema de investigación universal completo: implementa el ciclo operativo descrito abajo y conserva sus límites explícitos.

## Instalar y ejecutar en Termux

Si descargaste `investigador-termux.zip` al teléfono:

```sh
pkg update && pkg install python unzip
termux-setup-storage
cd ~/storage/downloads
unzip investigador-termux.zip -d ~/
cd ~/investigador
python launcher.py
```

La primera vez acepta el permiso de almacenamiento de Android. Si ya existe `~/investigador`, usa otra carpeta para no sobrescribir tus archivos.

Si ya tienes el repositorio:

```sh
pkg update && pkg install python git
# Desde la raíz de este repositorio:
cd investigador
python launcher.py
```

El asistente permite elegir OpenRouter, Groq, Cerebras, Gemini compatible, Ollama u otro proveedor; introduce el ID exacto de modelo y la clave correspondiente, o elige 0 para operar sin modelo. No guarda la clave en archivos. Para el arranque no interactivo usa `python app.py` y las variables de entorno indicadas más abajo.

Abre **http://127.0.0.1:8765** en el navegador del teléfono. Para detener: Ctrl+C. La base de datos se guarda en `~/.investigador/research.sqlite3`; conserva los CSV originales, los CSV externos de verificación y los documentos de texto originales. Para respaldarla, detén el servidor y copia el directorio `~/.investigador`. `INVESTIGADOR_DATA` cambia su ubicación. `INV_PORT` cambia el puerto.

La aplicación no requiere modelo para calcular estadísticas. Para generar una síntesis lingüística configura antes de arrancar un proveedor compatible con Chat Completions:

```sh
export INV_LLM_BASE='https://openrouter.ai/api/v1'
export INV_LLM_MODEL='ID_DE_UN_MODELO_DISPONIBLE'
read -rs INV_LLM_KEY; export INV_LLM_KEY; echo
python app.py
```

También se pueden usar Groq (`https://api.groq.com/openai/v1`), Cerebras (`https://api.cerebras.ai/v1`), o un servidor compatible local. Utiliza el ID y clave propios del proveedor. Los planes gratuitos, sus modelos, cuotas y condiciones cambian; no se garantiza gratuidad ni disponibilidad. No se incluyen claves. Las variables de entorno son visibles para procesos con permisos del mismo usuario; no pegues claves en archivos compartidos. El texto del problema, los resultados, los fragmentos recuperados de documentos y fuentes y las experiencias relacionadas se envían al proveedor configurado. Si activas la búsqueda, las consultas propuestas por el modelo se envían también a Wikipedia y Crossref. No adjuntes información sensible si no aceptas estos envíos. Consulta sus políticas; el sistema no entrena el modelo ni modifica sus pesos, pero no controla el uso que haga el proveedor de los datos.

## Uso y alcance

Escribe una pregunta y, opcionalmente, adjunta un CSV UTF-8 con encabezados, hasta cinco documentos TXT o Markdown en UTF-8 y activa la búsqueda. El motor recupera hasta 12 fragmentos mediante coincidencia léxica y conserva sus identificadores, nombres, huellas y posiciones; una coincidencia léxica no garantiza relevancia. El motor calcula estadísticas descriptivas y explora asociaciones de Pearson y Spearman en columnas numéricas. Selecciona hasta 12 candidatas únicamente en una partición de descubrimiento y realiza una prueba de permutación en datos reservados con semilla reproducible y corrección de Bonferroni sobre todos los candidatos elegibles, incluidos los que no llegan a ejecutarse; guarda los parámetros, el orden y las decisiones. El muestreo aleatorio no es apropiado para series temporales, datos agrupados u observaciones dependientes. En Opciones de datos puedes indicar una columna de fechas AAAA-MM-DD: se desactivan las correlaciones aleatorias y se evalúa una regresión con fechas futuras frente a una línea base. Alternativamente puedes indicar una columna categórica para comparar grupos seleccionados en descubrimiento con datos reservados. Ambos resultados son descriptivos y no prueban causalidad ni significación. Después puedes contrastar los candidatos con un CSV externo de las mismas columnas; el usuario debe comprobar que los datos sean realmente independientes. Las asociaciones no prueban causalidad, novedad ni reproducibilidad externa. La búsqueda consulta las API de Wikipedia en español y Crossref, lee introducciones de Wikipedia cuando están disponibles y conserva enlaces, extractos y metadatos; no verifica relevancia ni consulta automáticamente el texto completo de los artículos de Crossref. Tras la primera búsqueda, si hay un modelo configurado, le pide hasta dos consultas adicionales a partir de la pregunta y los títulos obtenidos. Las búsquedas solo se realizan contra esas dos APIs fijas; cada ronda queda registrada y puede recuperarse. El modelo puede producir hipótesis, pero su texto es interpretación, no evidencia. Cuando hay fragmentos y modelo configurado, el sistema solicita afirmaciones con citas textuales y comprueba de forma determinista si las citas aparecen en los fragmentos indicados. Si hay citas inexistentes o inválidas, pide una corrección y vuelve a comprobar una vez. También señala posibles conflictos basados en palabras, negaciones y números; son alertas que necesitan revisión humana. La coincidencia literal no demuestra que la cita implique la afirmación, que la fuente sea fiable, ni que el hecho sea cierto. La síntesis libre recibe esa revisión, y se comprueba además si sus identificadores de cita existen. La memoria recupera investigaciones por similitud léxica y dominio y resume resultados de métodos anteriores. La prioridad experimental combina la asociación observada en descubrimiento con una frecuencia histórica suavizada por método; tras un resultado sin apoyo, puede priorizar el método alternativo sobre la misma pareja. También propone transferencias entre dominios con una semejanza sencilla del número de variables numéricas; no demuestra equivalencia ni generalización. La conclusión siempre queda inconclusa hasta evaluación humana independiente.

La API `/api/metrics` ofrece conteos operativos, no una medida de descubrimientos válidos. El servidor persiste estados, eventos y artefactos; si se interrumpe durante una investigación, al volver a arrancar marca la tarea interrumpida y permite reiniciarla desde la interfaz. La reanudación conserva los checkpoints de análisis y fuentes ya completados y comienza por la etapa pendiente; si se interrumpe una búsqueda, conserva las rondas ya completadas y repite la ronda pendiente; las rondas de revisión de afirmaciones también se guardan; otras etapas incompletas se repiten. Las tareas anteriores a esta versión sin checkpoint se reinician. Errores de fuentes o proveedor quedan registrados. Una cola ejecuta una investigación a la vez y un bloqueo impide que dos servidores usen simultáneamente la misma base de datos. Se protege el teléfono con límites de 2 MB por CSV, 1 MB en documentos, 10 000 filas y 40 columnas; no son cuotas del proveedor. No ejecuta código arbitrario ni permite experimentos definidos por el modelo.

**Limitaciones importantes:** no implementa investigación web general, lectura de PDF u otros formatos binarios, planificación general multiiteración para problemas arbitrarios, verificación automática de hechos, análisis espacial/causal, aprendizaje general de estrategias, transferencia semántica profunda entre dominios ni validación científica completa. La adaptación implementada se limita a ordenar las pruebas de asociación disponibles; los resultados históricos pueden estar sesgados y no garantizan una mejora. No puede garantizar descubrimientos inéditos ni resolver problemas desconocidos. Las pruebas automatizadas se han ejecutado en Linux con un proveedor HTTP de prueba; no constituyen una certificación de seguridad o validación científica y no sustituyen una prueba en tu teléfono o con tus credenciales reales. El endpoint de IA requiere red, configuración y credenciales válidas. No expongas el servidor a redes públicas: no incluye autenticación ni TLS. El valor predeterminado escucha solo en el teléfono; `INV_HOST` permite cambiarlo bajo tu responsabilidad. La búsqueda es optativa, pero con un proveedor configurado el problema se envía automáticamente al iniciar la investigación.

## Pruebas

```sh
python -m unittest discover -s tests -v
```

### Procedencia y planificación

Cada entrada CSV se identifica con SHA-256. Las verificaciones externas repetidas con el mismo contenido se rechazan y se informa cuántas filas coinciden exactamente con el original cuando tienen los mismos encabezados. La ausencia de coincidencias no demuestra independencia: pueden existir registros transformados, muestras relacionadas o errores de procedencia. La corrección considera todas las hipótesis candidatas porque la ejecución posterior puede depender de resultados anteriores. Con muchos candidatos y 499 permutaciones puede no ser posible alcanzar significación después de la corrección; el resultado debe considerarse inconcluso y se necesitan más datos o un análisis adecuado fuera de esta herramienta.
