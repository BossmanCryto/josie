#!/usr/bin/env python3
"""Reliable local-first runtime for the JOSIE command line."""
from __future__ import annotations

import argparse
import http.client
import json
import os
try:
    import pty
except ImportError:
    pty = None
import math
import tempfile
import shutil
import shlex
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from python.josie_config import load_env_file, local_status

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
DB_PATH = Path(os.environ.get("JOSIE_DB", str(HOME / "hummie/core/josie_memory.db")))
STATE_FILE = Path(os.environ.get("JOSIE_PROVIDER_STATE", str(HOME / ".cache/josie/provider-state.json")))
LOCAL_CHAT = os.environ.get("JOSIE_LOCAL_CHAT", "http://127.0.0.1:8080/chat")
OLLAMA_CHAT = os.environ.get("OLLAMA_CHAT_URL", "http://127.0.0.1:11434/api/chat")
DEFAULT_ORDER = "local,ollama,openrouter,pollinations"


class ProviderError(RuntimeError):
    def __init__(self, message: str, retry_after: int = 0):
        super().__init__(message)
        self.retry_after = retry_after


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate_https_url(url: str) -> None:
    if not url or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        raise ProviderError("Enter an HTTPS URL, not a shell command; whitespace is not allowed.")
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
        if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
            raise ValueError("invalid HTTPS URL")
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("invalid port")
    except ValueError:
        raise ProviderError("Valid HTTPS URL without embedded credentials required") from None


class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            validate_https_url(newurl)
        except ProviderError:
            raise ProviderError("unsafe redirect refused") from None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url: str, payload: dict | None = None, headers: dict | None = None, timeout: int = 20, *, follow_https: bool = False) -> bytes:
    if follow_https and (payload is not None or headers):
        raise ProviderError("redirects are restricted to unauthenticated GET requests")
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    merged = {"User-Agent": "JOSIE/3.0", **(headers or {})}
    if data is not None:
        merged.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=merged)
    try:
        with urllib.request.build_opener(HTTPSRedirect if follow_https else NoRedirect).open(req, timeout=timeout) as response:
            content = response.read(4_000_001)
            if len(content) > 4_000_000:
                raise ProviderError("response exceeds 4 MB")
            return content
    except urllib.error.HTTPError as exc:
        retry = (exc.headers or {}).get("Retry-After", "0")
        try:
            retry_after = max(0, int(float(retry)))
        except (ValueError, OverflowError):
            retry_after = 0
        raise ProviderError(f"HTTP {exc.code}", retry_after) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, http.client.HTTPException) as exc:
        raise ProviderError("connection failed") from exc


def json_request(url: str, payload: dict, headers: dict | None = None, timeout: int = 20) -> dict:
    try:
        value = json.loads(request(url, payload, headers, timeout).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError("provider returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise ProviderError("provider returned an unexpected response")
    return value


def _read_state() -> dict:
    try:
        value = json.loads(STATE_FILE.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}


def _write_state(value: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=STATE_FILE.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(value, out, indent=2, sort_keys=True)
            out.close()
            os.replace(tmp, STATE_FILE)
        finally:
            tmp.unlink(missing_ok=True)


def circuit_open(name: str) -> int:
    item = _read_state().get(name, {})
    try:
        return max(0, math.ceil(float(item.get("open_until", 0)) - time.time()))
    except (ValueError, OverflowError, TypeError, AttributeError):
        return 0


def record_success(name: str) -> None:
    state = _read_state()
    state[name] = {"failures": 0, "open_until": 0, "last_error": ""}
    _write_state(state)


def record_failure(name: str, error: Exception) -> None:
    state = _read_state()
    old = state.get(name, {})
    try:
        failures = max(1, int(old.get("failures", 0)) + 1)
    except (ValueError, OverflowError, TypeError, AttributeError):
        failures = 1
    requested = int(getattr(error, "retry_after", 0) or 0)
    cooldown = requested or min(300, 2 ** min(failures, 8))
    state[name] = {
        "failures": failures,
        "open_until": time.time() + cooldown,
        "last_error": str(error)[:160],
    }
    _write_state(state)


def local_provider(prompt: str, model: str) -> str:
    data = json_request(LOCAL_CHAT, {"prompt": prompt, "model": model}, timeout=25)
    reply = data.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        raise ProviderError("local cockpit returned no reply")
    return reply.strip()


def ollama_provider(prompt: str, model: str) -> str:
    ollama_model = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
    data = json_request(OLLAMA_CHAT, {
        "model": ollama_model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }, timeout=60)
    reply = data.get("message", {}).get("content")
    if not isinstance(reply, str) or not reply.strip():
        raise ProviderError("Ollama returned no reply")
    return reply.strip()


def openrouter_provider(prompt: str, model: str) -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        key_file = HOME / ".openrouter_key"
        key = key_file.read_text().strip() if key_file.is_file() else ""
    if not key:
        raise ProviderError("OPENROUTER_API_KEY is not configured")
    selected = model or os.environ.get("JOSIE_MODEL", "openrouter/auto")
    data = json_request(
        "https://openrouter.ai/api/v1/chat/completions",
        {"model": selected, "messages": [{"role": "user", "content": prompt}]},
        {"Authorization": f"Bearer {key}", "X-Title": "JOSIE"},
        timeout=45,
    )
    try:
        reply = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError("OpenRouter returned no reply") from exc
    if not isinstance(reply, str) or not reply.strip():
        raise ProviderError("OpenRouter returned no reply")
    return reply.strip()


def openai_provider(prompt: str, model: str) -> str:
    from python import josie_live
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ProviderError("OPENAI_API_KEY is not configured")
    try:
        return josie_live.answer(prompt, key, model=model or os.environ.get("OPENAI_MODEL") or None)
    except josie_live.Failure as exc:
        raise ProviderError(str(exc)) from None


def pollinations_enabled() -> bool:
    return os.environ.get("JOSIE_ENABLE_POLLINATIONS", "0").lower() in {"1", "true", "yes"}


def pollinations_provider(prompt: str, model: str) -> str:
    if not pollinations_enabled():
        raise ProviderError("Pollinations fallback is disabled")
    clean = urllib.parse.quote(prompt[:1200], safe="")
    text = request(f"https://text.pollinations.ai/{clean}", timeout=25).decode("utf-8", "replace").strip()
    if not text:
        raise ProviderError("Pollinations returned no reply")
    return text


PROVIDERS: dict[str, Callable[[str, str], str]] = {
    "local": local_provider,
    "ollama": ollama_provider,
    "openrouter": openrouter_provider,
    "openai": openai_provider,
    "pollinations": pollinations_provider,
}


def ask(prompt: str, model: str = "") -> tuple[str, str]:
    order = [x.strip() for x in os.environ.get("JOSIE_PROVIDER_ORDER", DEFAULT_ORDER).split(",") if x.strip()]
    failures: list[str] = []
    for name in order:
        if name == "pollinations" and not pollinations_enabled():
            failures.append("pollinations: disabled")
            continue
        provider = PROVIDERS.get(name)
        if provider is None:
            failures.append(f"{name}: unknown provider")
            continue
        remaining = circuit_open(name)
        if remaining:
            failures.append(f"{name}: cooling down for {remaining}s")
            continue
        try:
            reply = provider(prompt, model)
            record_success(name)
            return reply, name
        except Exception as exc:
            record_failure(name, exc)
            failures.append(f"{name}: {exc}")
    detail = "; ".join(failures) or "no providers enabled"
    raise ProviderError(f"No provider completed the request ({detail})")


def connector_status() -> dict[str, bool]:
    result = local_status()
    result["OpenRouter"] = bool(os.environ.get("OPENROUTER_API_KEY", "").strip()
                                or (HOME / ".openrouter_key").is_file())
    result["Ollama CLI"] = shutil.which("ollama") is not None
    result["Shizuku/rish"] = bool(shutil.which("rish") or (HOME / "rish").is_file())
    return result


def print_status() -> int:
    load_env_file()
    print("JOSIE 3.0 status")
    print(f"  Python: {sys.version.split()[0]}")
    print(f"  Platform: {'iOS / a-Shell compatible client' if ios_client() else sys.platform}")
    print("  Available tools:", ", ".join(name for name in ("python3", "curl", "ssh", "lg2", "git", "firecrawl", "node", "docker") if shutil.which(name)) or "none detected")
    print(f"  Interactive terminal: {'yes' if sys.stdin.isatty() else 'no'}")
    print("  Providers:")
    configured = connector_status()
    order = {x.strip() for x in os.environ.get("JOSIE_PROVIDER_ORDER", DEFAULT_ORDER).split(",")}
    for name in PROVIDERS:
        wait = circuit_open(name)
        status = f"cooldown {wait}s" if wait else "untested"
        if name not in order or (name == "pollinations" and not pollinations_enabled()):
            status = "disabled"
        elif name == "openrouter" and not configured["OpenRouter"]:
            status = "setup needed"
        elif name == "openai" and not configured["OpenAI"]:
            status = "setup needed"
        print(f"    {name:12} {status}")
    print("  Local configuration only. Provider access has not been tested.")
    for name, ready in configured.items():
        print(f"    {name:16} {'configured' if ready else 'setup needed'}")
    return 0


def ios_client() -> bool:
    return sys.platform == 'ios' or 'a-shell' in sys.executable.lower()


def run_program(argv: list[str]) -> int:
    try:
        return subprocess.run(argv, check=False).returncode
    except (OSError, NotImplementedError):
        print(f"Unable to run {Path(argv[0]).name}. Check installation and permissions.", file=sys.stderr)
        return 127


def cmd_shell(argv: list[str]) -> int:
    if ios_client() or pty is None:
        print('Use the a-Shell prompt directly; nested shells are unavailable.', file=sys.stderr)
        return 2
    shell = os.environ.get("SHELL") or shutil.which("bash") or shutil.which("sh") or "/system/bin/sh"
    if argv:
        return run_program(argv)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Interactive shell requires a TTY.", file=sys.stderr)
        return 2
    return pty.spawn([shell, "-l"])


def cmd_fix() -> int:
    print("Safe diagnostics only; no system services or device settings changed.")
    return print_status()


def direct_fetch(url: str) -> int:
    from html.parser import HTMLParser
    validate_https_url(url)

    class Summary(HTMLParser):
        active = False
        def __init__(self):
            super().__init__()
            self.parts = []
        def handle_starttag(self, tag, attrs):
            if tag == "title":
                self.active = True
        def handle_endtag(self, tag):
            if tag == "title":
                self.active = False
        def handle_data(self, data):
            if self.active:
                self.parts.append(data)

    raw = request(url, follow_https=True)
    page = Summary()
    page.feed(raw.decode("utf-8", "replace"))
    title = " ".join(" ".join(page.parts).split())[:250]
    print("Title:", "".join(c for c in title if c.isprintable()) or "(no title)")
    print("Bytes:", len(raw))
    print("Static HTTPS only; no browser rendering or Firecrawl credits.")
    return 0


def firecrawl_http(action: str, target: str) -> int:
    key = os.getenv("FIRECRAWL_API_KEY", "").strip()
    if not key:
        raise ProviderError("FIRECRAWL_API_KEY missing; static HTTPS is available through agi fetch")
    if action == "scrape":
        validate_https_url(target)
        payload = {"url": target, "formats": ["markdown"]}
    else:
        payload = {"query": target, "limit": 3}
    try:
        response = json_request("https://api.firecrawl.dev/v2/" + action, payload, {"Authorization": "Bearer " + key}, timeout=45)
    except ProviderError as exc:
        if str(exc) in {"HTTP 402", "HTTP 429"}:
            raise ProviderError("Firecrawl quota or rate limit; no retry attempted.") from None
        raise
    data = response.get("data")
    if response.get("success") is not True or not isinstance(data, dict):
        raise ProviderError("Firecrawl did not return successful data")
    if action == "scrape":
        output = data.get("markdown")
        if not isinstance(output, str):
            raise ProviderError("Firecrawl returned no Markdown")
    else:
        rows = data.get("web")
        if not isinstance(rows, list) or not all(isinstance(row, dict) and isinstance(row.get("url"), str) for row in rows):
            raise ProviderError("Firecrawl returned invalid search results")
        output = "\n".join(str(row.get("title", "")) + "  " + row["url"] for row in rows[:3]) or "No web matches."
    print("".join(c for c in output.replace(key, "[hidden]") if c.isprintable() or c == "\n"))
    return 0


def safe_dashboard() -> int:
    from python import connected_apps_web
    try:
        connected_apps_web.main()
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, NotImplementedError):
        print("Loopback dashboard unavailable on this device or port.", file=sys.stderr)
        return 1


def memory(query: str) -> int:
    if not DB_PATH.is_file():
        print(f"Memory database not found: {DB_PATH}", file=sys.stderr)
        return 1
    try:
        with sqlite3.connect(DB_PATH) as conn:
            if query:
                rows = conn.execute(
                    "SELECT timestamp,event,outcome FROM memory WHERE event LIKE ? OR outcome LIKE ? ORDER BY id DESC LIMIT 10",
                    (f"%{query}%", f"%{query}%"),
                ).fetchall()
            else:
                rows = conn.execute("SELECT timestamp,event,outcome FROM memory ORDER BY id DESC LIMIT 10").fetchall()
    except sqlite3.Error as exc:
        print(f"Memory error: {exc}", file=sys.stderr)
        return 1
    for timestamp, event, outcome in rows:
        print(f"[{timestamp}] {event}\n  {str(outcome)[:500]}")
    return 0


def repl(model: str) -> int:
    print("JOSIE REPL 3.0 — :help for commands, :paste for multiline, :quit to exit")
    while True:
        try:
            line = input("josie > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in {":quit", ":exit", "exit", "quit"}:
            return 0
        if line == ":help":
            print(":status | :fetch URL | :search QUERY | :scrape URL | :memory QUERY | :models | :connectors status | :shell | :paste | :quit")
            print("Plain text uses the configured AI providers; search/scrape may use credits.")
            continue
        if line == ":status":
            print_status()
            continue
        if line == ":shell":
            cmd_shell([])
            continue
        if line == ":paste":
            print("Paste text; finish with a line containing only :end")
            block: list[str] = []
            while True:
                try:
                    value = input()
                except (EOFError, KeyboardInterrupt):
                    print("\nPaste cancelled.")
                    return 0
                if value == ":end":
                    break
                block.append(value)
            line = "\n".join(block).strip()
            if not line:
                continue
        elif line.startswith(":"):
            try:
                args = shlex.split(line[1:])
            except ValueError:
                print("Invalid command quoting. Type :help.", file=sys.stderr)
                continue
            if not args or args[0] not in {"fetch", "search", "scrape", "memory", "models", "connectors"} or (args[0] == "connectors" and args[1:] not in ([], ["status"])):
                print("Unknown session command. Type :help.", file=sys.stderr)
                continue
            try:
                main(args)
            except SystemExit:
                pass
            except (KeyboardInterrupt, EOFError):
                print("\nCommand cancelled.")
            continue
        try:
            reply, provider = ask(line, model)
            print(f"[{provider}] {reply}")
        except ProviderError as exc:
            print(f"ERROR {exc}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agi", description="JOSIE local-first command center")
    sub = parser.add_subparsers(dest="command")
    ask_parser = sub.add_parser("ask", aliases=["q", "prompt"])
    ask_parser.add_argument("text", nargs="+")
    ask_parser.add_argument("-m", "--model", default=os.environ.get("JOSIE_MODEL", ""))
    repl_parser = sub.add_parser("repl", aliases=["chat"])
    repl_parser.add_argument("-m", "--model", default=os.environ.get("JOSIE_MODEL", ""))
    shell_parser = sub.add_parser("shell", aliases=["bash", "sh"])
    shell_parser.add_argument("argv", nargs=argparse.REMAINDER)
    memory_parser = sub.add_parser("memory", aliases=["recall", "vault"])
    memory_parser.add_argument("query", nargs="*")
    sub.add_parser("status", aliases=["check", "doctor", "diagnostics", "audit", "eco"])
    sub.add_parser("fix", aliases=["repair", "heal", "tune"])
    connectors = sub.add_parser("connectors", aliases=["apps"])
    connectors.add_argument("action", choices=["status", "auth", "start"], default="status", nargs="?")
    sub.add_parser("models", aliases=["model", "list-models"])
    sub.add_parser("web", aliases=["gui", "cockpit"])
    fetch_parser = sub.add_parser("fetch", help="static HTTPS retrieval")
    fetch_parser.add_argument("url")
    for action in ("search", "scrape"):
        tool = sub.add_parser(action, aliases=["fc-" + action])
        tool.add_argument("terms", nargs="+")
    return parser


def main(argv: list[str] | None = None) -> int:
    load_env_file()
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in {"do", "run", "goal", "task", "exec"}:
        print("Automatic execution is disabled. Use agi ask for advice or agi shell for an explicit command.", file=sys.stderr)
        return 2
    if argv and argv[0] == "help":
        argv = ["--help"]
    if argv and not argv[0].startswith("-") and argv[0] not in {
        "ask", "q", "prompt", "repl", "chat", "shell", "sh", "bash", "memory", "recall",
        "vault", "status", "check", "doctor", "diagnostics", "audit", "eco", "fix", "repair",
        "heal", "tune", "connectors", "apps", "models", "model", "list-models", "web", "gui",
        "cockpit", "search", "fc-search", "scrape", "fc-scrape", "fetch"
    }:
        argv.insert(0, "ask")
    if argv and argv[0] in {"-m", "--model"}:
        argv.insert(0, "ask")
    args = parser.parse_args(argv)
    if not args.command:
        return repl(os.environ.get("JOSIE_MODEL", "")) if sys.stdin.isatty() else parser.print_help() or 0
    command = args.command
    if command in {"ask", "q", "prompt"}:
        try:
            reply, provider = ask(" ".join(args.text), args.model)
            print(f"[{provider}] {reply}")
            return 0
        except ProviderError as exc:
            print(f"ERROR {exc}", file=sys.stderr)
            return 1
    if command in {"repl", "chat"}:
        return repl(args.model)
    if command in {"shell", "bash", "sh"}:
        return cmd_shell(args.argv)
    if command in {"memory", "recall", "vault"}:
        return memory(" ".join(args.query))
    if command in {"status", "check", "doctor", "diagnostics", "audit", "eco"}:
        return print_status()
    if command in {"fix", "repair", "heal", "tune"}:
        return cmd_fix()
    if command in {"connectors", "apps"}:
        script = ROOT / "scripts" / "termux_connected_apps.sh"
        if args.action == "status":
            print("JOSIE local configuration only. Provider access has not been tested.")
            for name, configured in local_status().items():
                print(f"  {name}: {'yes' if configured else 'no'}")
            return 0
        if ios_client():
            if args.action == "start":
                return safe_dashboard()
            print("Use official provider login pages; Termux setup is unavailable on iOS.", file=sys.stderr)
            return 2
        return run_program(["bash", str(script), args.action])
    if command in {"search", "fc-search", "scrape", "fc-scrape", "fetch"}:
        try:
            if command == "fetch":
                return direct_fetch(args.url)
            action = command.split("-")[-1]
            if not ios_client():
                if shutil.which("fc-" + action):
                    return run_program(["fc-" + action, *args.terms])
                if shutil.which("firecrawl"):
                    return run_program(["firecrawl", action, " ".join(args.terms)])
            return firecrawl_http(action, " ".join(args.terms))
        except (ProviderError, ValueError) as exc:
            print(f"ERROR {exc}", file=sys.stderr)
            return 1
    if command in {"web", "gui", "cockpit"}:
        return safe_dashboard()
    if command in {"models", "model", "list-models"}:
        print("Providers:", ", ".join(PROVIDERS))
        print("Ollama model:", os.environ.get("OLLAMA_MODEL", "qwen2.5:3b"))
        print("OpenRouter model:", os.environ.get("JOSIE_MODEL") or "openrouter/auto")
        return 0
    parser.error(f"unknown command: {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
