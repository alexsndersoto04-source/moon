#!/usr/bin/env bash
# ============================================================================
#  MOTOR — instalador para Termux (también sirve en Linux/macOS con Python 3)
#
#  Uso desde Termux:
#    1) Instalador de un comando (descarga el release v1.0.0):
#         curl -fsSL https://raw.githubusercontent.com/alexsndersoto04-source/moon/v1.0.0/motor/install-termux.sh | bash
#    2) Desde un clon o paquete ya descargado (estás dentro de motor/):
#         bash install-termux.sh
#
#  Opciones:
#    --dest DIR     instalar en DIR (por defecto: clon → en el sitio;
#                   curl → $HOME/.motor)
#    --no-verify    omitir la verificación final
#    --port N       crea además el comando `motor-ui` con ese puerto
#    -h, --help     esta ayuda
#
#  Qué hace:
#    - instala Python si falta (pkg install python en Termux)
#    - copia el app a un destino estable (salvo instalación "en el sitio")
#    - crea el comando `motor` en $PREFIX/bin (Termux) o ~/.local/bin
#    - verifica con un solve real
# ============================================================================
set -eu

REPO="alexsndersoto04-source/moon"
TAG="${MOTOR_TAG:-v1.0.0}"
TARBALL="https://codeload.github.com/$REPO/tar.gz/refs/tags/$TAG"

DEST=""
PORT=""
VERIFY=1

while [ $# -gt 0 ]; do
  case "$1" in
    --dest)      DEST="${2:?--dest necesita una ruta}"; shift 2 ;;
    --no-verify) VERIFY=0; shift ;;
    --port)      PORT="${2:?--port necesita un número}"; shift 2 ;;
    -h|--help)   sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "Opción desconocida: $1 (usa --help)" >&2; exit 2 ;;
  esac
done

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m✗\033[0m %s\n' "$*" >&2; exit 1; }

# --- 1) Python -------------------------------------------------------------
have_python() {
  command -v python3 >/dev/null 2>&1 &&
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null
}
if ! have_python; then
  if command -v pkg >/dev/null 2>&1; then
    say "Instalando Python (pkg)…"
    pkg install -y python || fail "No se pudo instalar Python con pkg"
    have_python || fail "Python 3.10+ sigue sin estar disponible"
  else
    fail "Necesito Python 3.10 o superior. Instálalo e inténtalo de nuevo."
  fi
fi
PYVER=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')
say "Python $PYVER OK"

# --- 2) ¿Instalación local o descarga? --------------------------------------
SRC=""
_cand="${BASH_SOURCE[0]:-$0}"
if [ -n "$_cand" ] && [ -f "$_cand" ]; then
  _dir=$(cd "$(dirname "$_cand")" && pwd) || _dir=""
  [ -n "$_dir" ] && [ -f "$_dir/motor.py" ] && SRC="$_dir"
fi

TMP=""
if [ -z "$SRC" ]; then
  say "Descargando MOTOR $TAG de GitHub…"
  command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || {
    command -v pkg >/dev/null 2>&1 && pkg install -y curl
  }
  TMP=$(mktemp -d) || fail "No se pudo crear directorio temporal"
  trap 'rm -rf "$TMP"' EXIT
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$TARBALL" -o "$TMP/motor.tar.gz" || fail "Descarga falló: $TARBALL"
  else
    wget -qO "$TMP/motor.tar.gz" "$TARBALL" || fail "Descarga falló: $TARBALL"
  fi
  tar -xzf "$TMP/motor.tar.gz" -C "$TMP" || fail "No se pudo descomprimir"
  MOTOR_PY=$(find "$TMP" -type f -name motor.py -path "*/motor/*" | head -n1)
  [ -n "$MOTOR_PY" ] || fail "El paquete descargado no contiene motor/"
  SRC=$(dirname "$MOTOR_PY")
  say "Descarga OK"
fi

# --- 3) Destino --------------------------------------------------------------
IN_PLACE=0
if [ -z "$DEST" ]; then
  if git -C "$SRC" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    IN_PLACE=1
    DEST="$SRC"
    say "Clon git detectado → instalación en el sitio (git pull actualiza MOTOR)"
  else
    DEST="$HOME/.motor"
  fi
fi
mkdir -p "$DEST" 2>/dev/null || fail "No se puede crear $DEST"

if [ "$IN_PLACE" -eq 0 ] && [ "$SRC" != "$DEST" ]; then
  say "Copiando a $DEST (data/ existente se conserva)…"
  (cd "$SRC" && tar cf - --exclude='./data' --exclude='__pycache__' \
      --exclude='*.pyc' --exclude='*.db' --exclude='*.db-wal' \
      --exclude='*.db-shm' .) | (cd "$DEST" && tar xf -) \
    || fail "Copia fallida"
fi

# --- 4) Comando `motor` en el PATH -------------------------------------------
BIN_DIR="${PREFIX:-/usr/local}/bin"
if ! mkdir -p "$BIN_DIR" 2>/dev/null || [ ! -w "$BIN_DIR" ]; then
  BIN_DIR="$HOME/.local/bin"
  mkdir -p "$BIN_DIR" || fail "No se puede crear $BIN_DIR"
fi
make_wrapper() { # make_wrapper NOMBRE "argumentos extra"
  local target="$BIN_DIR/$1"
  [ -f "$target" ] && mv "$target" "$target.bak"
  cat > "$target" <<EOF
#!/usr/bin/env sh
# lanzador MOTOR (generado por install-termux.sh — no editar)
exec python3 "$DEST/motor.py" $2 "\$@"
EOF
  chmod +x "$target"
}
make_wrapper motor ""
[ -n "$PORT" ] && make_wrapper motor-ui "ui --port $PORT"

case ":$PATH:" in
  *":$BIN_DIR:"*) : ;;
  *) say "Aviso: $BIN_DIR no está en el PATH."
     echo "     Añade:  export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac

# --- 5) Verificación ----------------------------------------------------------
if [ "$VERIFY" -eq 1 ]; then
  say "Verificando instalación…"
  out=$(python3 "$DEST/motor.py" solve "x^2 - 5x + 6 = 0" 2>&1) || true
  case "$out" in
    *"2, 3"*) say "✓ El motor resuelve y verifica correctamente" ;;
    *) fail "La verificación falló: $out" ;;
  esac
fi

# --- 6) Resumen ----------------------------------------------------------------
cat <<EOF

────────────────────────────────────────────────────────────
  MOTOR $TAG instalado en:  $DEST
  Comando:                  $BIN_DIR/motor$([ -n "$PORT" ] && echo "  (y motor-ui → puerto $PORT)")
────────────────────────────────────────────────────────────

  Uso diario en Termux:

    motor solve "x^2 - 5x + 6 = 0"     resolver un problema
    motor solve "1, 2, 4, 8, 16, ..."  secuencias
    motor explore 10 --solve           explorar problemas nuevos
    motor expedition 100               campaña de aprendizaje
    motor stats                        estado de la base
    motor ui                           interfaz web → http://localhost:8080
$([ -n "$PORT" ] && echo "    motor-ui                         interfaz en el puerto $PORT")

  En Termux puedes abrir la UI con:
    termux-open-url http://localhost:8080     (opcional: pkg install termux-api)

  Configuración y datos (nunca se suben a git):
    $DEST/data/config.json   claves API de los proveedores LLM
    $DEST/data/motor.db      base de conocimiento

  Desinstalar:
    rm -f $BIN_DIR/motor$([ -n "$PORT" ] && echo " $BIN_DIR/motor-ui") && rm -rf "$DEST"

────────────────────────────────────────────────────────────
EOF
