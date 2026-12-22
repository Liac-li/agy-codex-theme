#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
THEME_NAME="ghostty-codex"
THEME_SRC="${REPO_DIR}/themes/${THEME_NAME}.json"
WRAPPER_SRC="${REPO_DIR}/bin/agy-codex"
AGY_LINK_SRC="${REPO_DIR}/bin/agy"

AGY_THEMES_DIR="${HOME}/.gemini/antigravity-cli/themes"
AGY_SETTINGS="${HOME}/.gemini/antigravity-cli/settings.json"
THEME_DST="${AGY_THEMES_DIR}/${THEME_NAME}.json"
BIN_DIR="${HOME}/.local/bin"
WRAPPER_DST="${BIN_DIR}/agyc"

usage() {
  cat <<EOF
Usage: ./install.sh [options]

Options:
  (default)          Symlink theme into ~/.gemini/antigravity-cli/themes/ and install ~/.local/bin/agyc
  --set-theme        Also set "colorScheme": "${THEME_NAME}" in ~/.gemini/antigravity-cli/settings.json
  --bg <auto|#HEX>   Update colors.bg in themes/${THEME_NAME}.json ("auto" probes terminal/config bg)
  --detect-bg        Print detected terminal background hex color (e.g. #161922) and exit
  --check            Verify installation status (and Herdr agy integration if installed)
  --uninstall        Remove installed symlinks cleanly
  -h, --help         Show this help
EOF
}

detect_terminal_bg() {
  python3 - <<'PY'
import os, re, select, sys, termios, tty

HEX_RE = re.compile(r"#?([0-9a-fA-F]{6})\b")

def norm_hex(raw: str) -> str | None:
    m = HEX_RE.search(raw.strip())
    return f"#{m.group(1).lower()}" if m else None

def probe_osc11() -> str | None:
    # Skip OSC 11 inside Herdr where outer terminal queries may not be forwarded directly.
    if os.environ.get("HERDR_ENV") == "1":
        return None
    try:
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return None
    try:
        saved = termios.tcgetattr(fd)
    except termios.error:
        os.close(fd)
        return None
    try:
        tty.setraw(fd)
        os.write(fd, b"\x1b]11;?\x07")
        buf = b""
        for _ in range(6):
            r, _, _ = select.select([fd], [], [], 0.04)
            if not r:
                break
            chunk = os.read(fd, 256)
            if not chunk:
                break
            buf += chunk
            if b"\x07" in buf or b"\x1b\\" in buf:
                break
        m = re.search(rb"rgb:([0-9a-fA-F]{2,4})/([0-9a-fA-F]{2,4})/([0-9a-fA-F]{2,4})", buf)
        if m:
            r_h, g_h, b_h = (g[:2].decode("ascii").lower() for g in m.groups())
            return f"#{r_h}{g_h}{b_h}"
    except OSError:
        return None
    finally:
        try:
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)
        except termios.error:
            pass
        os.close(fd)
    return None

def parse_kv_file(path: str, keys: tuple[str, ...]) -> str | None:
    try:
        with open(os.path.expanduser(path), "r", encoding="utf-8", errors="ignore") as fp:
            for line in fp:
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("//"):
                    continue
                for key in keys:
                    if re.match(rf"^{re.escape(key)}\s*[=:]\s*", s):
                        val = re.split(r"[=:]", s, maxsplit=1)[1].strip().strip('"\'')
                        if val.lower() in ("reset", "none", "transparent"):
                            continue
                        hx = norm_hex(val)
                        if hx:
                            return hx
    except OSError:
        pass
    return None

def detect() -> tuple[str, str]:
    # 1. Ghostty configs (macOS & XDG)
    for p in (
        "~/.config/ghostty/config",
        "~/Library/Application Support/com.mitchellh.ghostty/config",
    ):
        hx = parse_kv_file(p, ("background",))
        if hx:
            return hx, p

    # 2. Live terminal OSC 11 query
    hx = probe_osc11()
    if hx:
        return hx, "osc11"

    # 3. Kitty / Alacritty / Herdr explicit bg
    for p, keys in (
        ("~/.config/kitty/kitty.conf", ("background",)),
        ("~/.config/herdr/config.toml", ("panel_bg",)),
    ):
        hx = parse_kv_file(p, keys)
        if hx:
            return hx, p

    return "#161922", "default"

color, source = detect()
print(f"{color}")
if os.environ.get("AGY_DETECT_BG_VERBOSE") == "1":
    sys.stderr.write(f"[INFO] Detected terminal bg {color} (source: {source})\n")
PY
}

update_theme_bg() {
  local bg_arg="$1"
  local resolved_bg="${bg_arg}"
  if [[ "${bg_arg}" == "auto" ]]; then
    resolved_bg="$(AGY_DETECT_BG_VERBOSE=1 detect_terminal_bg)"
  fi
  python3 - "${THEME_SRC}" "${resolved_bg}" <<'PY'
import json, re, sys

path, bg = sys.argv[1], sys.argv[2].strip()
if not re.fullmatch(r"#[0-9a-fA-F]{6}", bg):
    sys.stderr.write(f"[ERR] Invalid hex color for --bg: {bg} (expected #RRGGBB)\n")
    sys.exit(1)

with open(path, "r", encoding="utf-8") as f:
    data = json.load(f)
data.setdefault("colors", {})["bg"] = bg.lower()
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")
print(f"[OK] Updated {path}: colors.bg = {bg.lower()}")
PY
}

do_install() {
  local set_theme="${1:-false}"
  local bg_opt="${2:-}"

  mkdir -p "${AGY_THEMES_DIR}" "${BIN_DIR}"
  chmod +x "${WRAPPER_SRC}"
  ln -sfn agy-codex "${AGY_LINK_SRC}"

  if [[ -n "${bg_opt}" ]]; then
    update_theme_bg "${bg_opt}"
  fi

  ln -sfn "${THEME_SRC}" "${THEME_DST}"
  ln -sfn "${WRAPPER_SRC}" "${WRAPPER_DST}"

  echo "[OK] Linked theme:   ${THEME_DST} -> ${THEME_SRC}"
  echo "[OK] Linked wrapper: ${WRAPPER_DST} -> ${WRAPPER_SRC}"

  if [[ "${set_theme}" == "true" ]]; then
    python3 - "${AGY_SETTINGS}" "${THEME_NAME}" <<'PY'
import json, os, shutil, sys

path, theme = sys.argv[1], sys.argv[2]
os.makedirs(os.path.dirname(path), exist_ok=True)
data = {}
if os.path.exists(path):
    shutil.copy2(path, path + ".bak")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
data["colorScheme"] = theme
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")
print(f"[OK] Updated {path} (backup at {path}.bak): colorScheme = {theme}")
PY
  else
    echo
    echo "Next step: inside agy / agyc, run:"
    echo "  /theme ${THEME_NAME}"
    echo "Or re-run with: ./install.sh --set-theme"
  fi

  echo
  echo "Launch with: agyc"
  case ":${PATH}:" in
    *":${BIN_DIR}:"*) ;;
    *)
      echo "[HINT] ${BIN_DIR} is not in your PATH. Add this to ~/.zshrc:"
      echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
      ;;
  esac
  echo "(Optional) To use as default \`agy\`, add to ~/.zshrc:"
  echo "  alias agy=\"agyc\""
  if command -v herdr >/dev/null 2>&1; then
    echo "(Optional, Herdr detected) To let Herdr auto-restore agy conversations:"
    echo "  herdr integration install antigravity-cli"
  fi
}

do_check() {
  echo "Theme symlink:"
  ls -la "${THEME_DST}" 2>&1 || true
  echo
  echo "Theme colors.bg:"
  python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["colors"]["bg"])' "${THEME_SRC}" 2>&1 || true
  echo
  echo "Wrapper symlinks:"
  ls -la "${WRAPPER_DST}" "${AGY_LINK_SRC}" 2>&1 || true
  echo
  echo "colorScheme in settings.json:"
  if [[ -f "${AGY_SETTINGS}" ]]; then
    grep -n "colorScheme" "${AGY_SETTINGS}" || echo "(not set)"
  else
    echo "(settings.json not found)"
  fi
  if command -v herdr >/dev/null 2>&1; then
    echo
    echo "Herdr antigravity-cli integration:"
    herdr integration status 2>&1 | grep "antigravity-cli" || true
  fi
}

do_uninstall() {
  if [[ -L "${THEME_DST}" ]]; then
    rm "${THEME_DST}"
    echo "[OK] Removed theme symlink: ${THEME_DST}"
  else
    echo "[SKIP] Not a symlink: ${THEME_DST}"
  fi

  if [[ -L "${WRAPPER_DST}" ]]; then
    rm "${WRAPPER_DST}"
    echo "[OK] Removed wrapper symlink: ${WRAPPER_DST}"
  else
    echo "[SKIP] Not a symlink: ${WRAPPER_DST}"
  fi

  echo "Note: ~/.gemini/antigravity-cli/settings.json was not modified."
  echo "If needed, switch back inside agy via: /theme dark"
}

MODE="install"
SET_THEME="false"
BG_OPT=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --set-theme)
      SET_THEME="true"
      shift
      ;;
    --bg)
      if [[ $# -lt 2 ]]; then
        echo "[ERR] --bg requires a value (auto or #RRGGBB)" >&2
        exit 1
      fi
      BG_OPT="$2"
      shift 2
      ;;
    --detect-bg)
      MODE="detect-bg"
      shift
      ;;
    --check)
      MODE="check"
      shift
      ;;
    --uninstall)
      MODE="uninstall"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      usage >&2
      exit 1
      ;;
  esac
done

case "${MODE}" in
  install)
    do_install "${SET_THEME}" "${BG_OPT}"
    ;;
  detect-bg)
    AGY_DETECT_BG_VERBOSE=1 detect_terminal_bg
    ;;
  check)
    do_check
    ;;
  uninstall)
    do_uninstall
    ;;
esac
