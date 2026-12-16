"""Read local connector settings as data. Display no credential values."""
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

CONFIG_FILE = Path(os.environ.get("JOSIE_CONFIG") or
                   Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
                   / "josie-connected-apps/config.env")

# Never load PATH, shell startup hooks or interpreter options from this file.
SETTINGS = frozenset("""
GOOGLE_REFRESH_TOKEN GOOGLE_WORKSPACE_REFRESH_TOKEN GOOGLE_CLOUD_PROJECT
GCLOUD_PROJECT GOOGLE_APPLICATION_CREDENTIALS GOOGLE_RCLONE_REMOTE
GOOGLE_OAUTH_SCOPES GOOGLE_WORKSPACE_DOMAIN GOOGLE_ACCESS_TOKEN
GOOGLE_CLOUD_LOCATION GEMINI_MODEL OUTLOOK_RCLONE_REMOTE MS_REFRESH_TOKEN
MICROSOFT_REFRESH_TOKEN ACADEMIC_EMAIL GITHUB_TOKEN GH_TOKEN
FIRECRAWL_API_KEY OPENAI_API_KEY OPENAI_MODEL OPENROUTER_API_KEY OLLAMA_MODEL
JOSIE_MODEL JOSIE_PROVIDER_ORDER JOSIE_ENABLE_POLLINATIONS
""".split())


def load_env_file(path=CONFIG_FILE):
    try:
        lines = path.read_text(encoding="utf8").splitlines()
    except FileNotFoundError:
        return
    for raw in lines:
        key, sep, value = raw.partition("=")
        key = key.strip()
        if not sep or key not in SETTINGS or key in os.environ:
            continue
        try:
            parts = shlex.split(value, comments=True)
        except ValueError:
            continue
        if len(parts) == 1 and "\x00" not in parts[0]:
            os.environ[key] = parts[0]


def present(*names):
    return any(os.environ.get(key, "").strip() for key in names)


def google_scope(service):
    if not present("GOOGLE_REFRESH_TOKEN", "GOOGLE_WORKSPACE_REFRESH_TOKEN"):
        return False
    for scope in re.split(r"[,\s]+", os.environ.get("GOOGLE_OAUTH_SCOPES", "").lower()):
        if scope.startswith("https://www.googleapis.com/auth/"):
            scope = scope.split("/")[-1]
        if scope == service or scope.startswith(service + "."):
            return True
        if service == "gmail" and scope == "https://mail.google.com/":
            return True
    return False


def remote_names():
    if not shutil.which("rclone"):
        return set()
    try:
        result = subprocess.run(["rclone", "listremotes"], capture_output=True,
                                text=True, timeout=5)
        return set(result.stdout.splitlines()) if result.returncode == 0 else set()
    except (OSError, NotImplementedError, subprocess.TimeoutExpired, UnicodeError):
        return set()


def local_status():
    remotes = remote_names()
    drive = os.environ.get("GOOGLE_RCLONE_REMOTE") or "gdrive"
    outlook = os.environ.get("OUTLOOK_RCLONE_REMOTE") or "outlook"
    credentials = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    gh_dir = Path(os.environ.get("GH_CONFIG_DIR") or
                  Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "gh")
    return {
        "OneDrive": f"{outlook}:" in remotes,
        "Outlook": present("MS_REFRESH_TOKEN", "MICROSOFT_REFRESH_TOKEN"),
        "Google Drive": f"{drive}:" in remotes or google_scope("drive"),
        "Gmail": google_scope("gmail"),
        "Google Calendar": google_scope("calendar"),
        "Academic": present("ACADEMIC_EMAIL", "GOOGLE_WORKSPACE_DOMAIN"),
        "GitHub": present("GH_TOKEN", "GITHUB_TOKEN") or (gh_dir / "hosts.yml").is_file(),
        "Google Cloud": present("GOOGLE_CLOUD_PROJECT", "GCLOUD_PROJECT") or
                        bool(credentials and Path(credentials).expanduser().is_file()),
        "Firecrawl": present("FIRECRAWL_API_KEY"),
        "OpenAI": present("OPENAI_API_KEY"),
    }


if __name__ == "__main__":
    load_env_file()
    print("JOSIE local configuration only. Provider access has not been tested.")
    for label, configured in local_status().items():
        print(f"  {label + ':':17}{'yes' if configured else 'no'}")
