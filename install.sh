#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
THEME_NAME="ghostty-codex"
THEME_SRC="${REPO_DIR}/themes/${THEME_NAME}.json"
WRAPPER_SRC="${REPO_DIR}/bin/agy-codex"

AGY_THEMES_DIR="${HOME}/.gemini/antigravity-cli/themes"
AGY_SETTINGS="${HOME}/.gemini/antigravity-cli/settings.json"
THEME_DST="${AGY_THEMES_DIR}/${THEME_NAME}.json"
BIN_DIR="${HOME}/.local/bin"
WRAPPER_DST="${BIN_DIR}/agyc"

usage() {
  cat <<EOF
Usage: ./install.sh [option]

Options:
  (default)     Symlink theme into ~/.gemini/antigravity-cli/themes/ and install ~/.local/bin/agyc
  --set-theme   Also set "colorScheme": "${THEME_NAME}" in ~/.gemini/antigravity-cli/settings.json
  --check       Verify installation status
  --uninstall   Remove installed symlinks cleanly
  -h, --help    Show this help
EOF
}

do_install() {
  local set_theme="${1:-false}"

  mkdir -p "${AGY_THEMES_DIR}" "${BIN_DIR}"
  chmod +x "${WRAPPER_SRC}"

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
}

do_check() {
  echo "Theme symlink:"
  ls -la "${THEME_DST}" 2>&1 || true
  echo
  echo "Wrapper symlink:"
  ls -la "${WRAPPER_DST}" 2>&1 || true
  echo
  echo "colorScheme in settings.json:"
  if [[ -f "${AGY_SETTINGS}" ]]; then
    grep -n "colorScheme" "${AGY_SETTINGS}" || echo "(not set)"
  else
    echo "(settings.json not found)"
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

case "${1:-}" in
  "")
    do_install false
    ;;
  --set-theme)
    do_install true
    ;;
  --check)
    do_check
    ;;
  --uninstall)
    do_uninstall
    ;;
  -h|--help)
    usage
    ;;
  *)
    usage >&2
    exit 1
    ;;
esac
