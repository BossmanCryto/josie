#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

APP_HOME="${JOSIE_CONNECTED_APPS_HOME:-$HOME/.local/share/josie-connected-apps}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/josie-connected-apps"
CONFIG_FILE="${JOSIE_CONFIG:-$CONFIG_DIR/config.env}"
CONFIG_DIR="$(dirname "$CONFIG_FILE")"
REPO_DIR="${JOSIE_REPO_DIR:-$HOME/josie}"
if [[ -z "${JOSIE_REPO_DIR:-}" && -n "${BASH_SOURCE[0]:-}" ]]; then
  checkout="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  if [[ -f "$checkout/python/josie_config.py" ]]; then REPO_DIR="$checkout"; fi
fi
REPO_URL="https://github.com/BossmanCryto/josie.git"
DASHBOARD="$REPO_DIR/python/connected_apps_web.py"
MODE="${1:-setup}"

say() { printf '%s\n' "$*"; }
has() { command -v "$1" >/dev/null 2>&1; }
open_url() {
  if has termux-open-url; then termux-open-url "$1" >/dev/null 2>&1 || true
  else say "Open: $1"
  fi
}

install_packages() {
  if ! has pkg; then
    say "This installer must run inside Termux."
    exit 1
  fi
  pkg update -y
  pkg install -y python git gh rclone curl
}

write_config() {
  umask 077
  mkdir -p "$CONFIG_DIR" "$APP_HOME"
  if [[ -z "${JOSIE_CONFIG:-}" ]]; then chmod 700 "$CONFIG_DIR"; fi
  chmod 700 "$APP_HOME"
  if [[ -L "$CONFIG_FILE" ]]; then say "Refusing a symlink for config.env"; exit 1; fi
  if [[ ! -e "$CONFIG_FILE" ]]; then
    cat >"$CONFIG_FILE" <<'EOF'
# Local only. Never commit this file or paste its contents into chat.
# Add values after completing the matching provider setup.
GOOGLE_CLOUD_PROJECT=
GOOGLE_APPLICATION_CREDENTIALS=
# GOOGLE_REFRESH_TOKEN=
# GOOGLE_OAUTH_SCOPES="https://www.googleapis.com/auth/calendar.readonly"
# FIRECRAWL_API_KEY=
# OPENAI_API_KEY=
ACADEMIC_EMAIL=
GOOGLE_RCLONE_REMOTE=gdrive
OUTLOOK_RCLONE_REMOTE=outlook
EOF
  fi
  chmod 600 "$CONFIG_FILE"
}

sync_repo() {
  if [[ -d "$REPO_DIR/.git" ]]; then
    git -C "$REPO_DIR" pull --ff-only
  elif [[ -e "$REPO_DIR" ]]; then
    say "$REPO_DIR exists but is not a Git repository; set JOSIE_REPO_DIR to another path."
    exit 1
  else
    git clone "$REPO_URL" "$REPO_DIR"
  fi
}

status() {
  python3 "$REPO_DIR/python/josie_config.py"
}

setup_accounts() {
  say "Account approval cannot be bypassed. Complete each provider's own sign-in screen."
  say "1) Google Drive: run 'rclone config' and name the remote gdrive"
  say "2) Outlook/OneDrive: run 'rclone config' and name the remote outlook"
  say "3) GitHub: run 'gh auth login --web'"
  say "4) Gmail/Calendar: approve Google scopes in the Google connector you choose"
  say "5) Google Cloud: put your project ID in $CONFIG_FILE"
  say "6) Firecrawl: put your API key in $CONFIG_FILE"
  say "7) Academic: put your school email in $CONFIG_FILE"
  say "Setup pages are opening when Termux:API is available."
  open_url "https://myaccount.google.com/connections"
  open_url "https://myapplications.microsoft.com/"
  open_url "https://github.com/settings/installations"
  open_url "https://console.cloud.google.com/projectselector2/home/dashboard"
  open_url "https://www.firecrawl.dev/app"
}

start_dashboard() {
  [[ -f "$DASHBOARD" ]] || sync_repo
  say "Starting the local dashboard"
  say "Press Ctrl-C to stop."
  exec python3 "$DASHBOARD"
}

case "$MODE" in
  setup)
    install_packages
    write_config
    sync_repo
    setup_accounts
    status
    ;;
  status)
    status
    ;;
  auth)
    write_config
    setup_accounts
    ;;
  start)
    write_config
    start_dashboard
    ;;
  *)
    say "Usage: $0 [setup|status|auth|start]"
    exit 2
    ;;
esac
