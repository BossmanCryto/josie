#!/usr/bin/env python3
"""JOSIE / Gem terminal client. Only a small status report can leave for Drive."""
import argparse
import datetime
import getpass
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import warnings

OPENAI = "https://api.openai.com/v1/"
FIRE = "https://api.firecrawl.dev/v2/"
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
SERVICES = {"OpenAI": "OPENAI_API_KEY", "Firecrawl": "FIRECRAWL_API_KEY"}


class Failure(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, key, body=None):
    if not key:
        raise Failure("missing credential")
    try:
        req = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json"},
            data=None if body is None else json.dumps(body).encode())
        with urllib.request.build_opener(NoRedirect).open(req, timeout=45) as stream:
            data = json.loads(stream.read(2_000_000))
        if not isinstance(data, dict):
            raise Failure("unexpected response")
        return data
    except urllib.error.HTTPError as exc:
        reason = {401: "check key", 402: "check credits", 403: "check permissions",
                  404: "check endpoint or model", 429: "quota or rate limit"}
        raise Failure("HTTP %d (%s)" % (exc.code, reason.get(exc.code, "request failed"))) from None
    except (ValueError, OSError, TypeError):
        raise Failure("network, certificate or response error") from None


def check(name, key):
    if name == "OpenAI":
        result = request(OPENAI + "models/" + urllib.parse.quote(MODEL, safe=""), key)
        if result.get("id") == MODEL:
            return "model metadata accessible"
    else:
        result = request(FIRE + "team/credit-usage", key)
        data = result.get("data")
        if result.get("success") is True and isinstance(data, dict):
            if isinstance(data.get("remainingCredits"), (int, float)):
                return "credits available" if data["remainingCredits"] > 0 else "no credits remaining"
    raise Failure("unexpected response")


def answer(prompt, key, model=None):
    data = request(OPENAI + "responses", key, {
        "model": model or MODEL, "input": prompt, "store": False,
        "instructions": "You are Gem, the JOSIE project assistant. Be concise and accurate.",
        "max_output_tokens": 900})
    if data.get("status") != "completed" or not isinstance(data.get("output"), list):
        raise Failure("response incomplete")
    parts = [part["text"] for msg in data["output"]
             if isinstance(msg, dict) and msg.get("type") == "message"
             and isinstance(msg.get("content"), list) for part in msg["content"]
             if isinstance(part, dict) and part.get("type") == "output_text"
             and isinstance(part.get("text"), str)]
    if not parts:
        raise Failure("no text response")
    return "\n".join(parts)


def search(query, key):
    data = request(FIRE + "search", key, {"query": query, "limit": 3})
    results = data.get("data")
    if data.get("success") is not True or not isinstance(results, dict) or not isinstance(results.get("web"), list):
        raise Failure("invalid search response")
    rows = results["web"][:3]
    if not all(isinstance(row, dict) and isinstance(row.get("url"), str) for row in rows):
        raise Failure("invalid search result")
    return "\n".join("%s  %s" % (r.get("title", ""), r["url"]) for r in rows) or "No web matches."


def credential(name, prompt, fresh=False):
    key = "" if fresh else os.getenv(SERVICES[name], "").strip()
    if not key and prompt:
        if not sys.stdin.isatty():
            raise Failure("use an interactive terminal")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                key = getpass.getpass("New %s key (hidden, Enter skips): " % name).strip()
            except (getpass.GetPassWarning, OSError, EOFError):
                raise Failure("hidden input unavailable") from None
    return key


def rclone(*args, payload=None):
    # Do not pass model or search credentials to another process.
    env = {k: v for k, v in os.environ.items() if k not in SERVICES.values()}
    try:
        result = subprocess.run(["rclone", *args, "--retries", "1", "--low-level-retries", "1"],
                                input=payload or b"", capture_output=True, env=env, timeout=55)
    except (OSError, subprocess.TimeoutExpired):
        raise Failure("Drive transfer unavailable") from None
    if result.returncode:
        raise Failure("Drive transfer failed. Check rclone config for gdrive.")
    return result.stdout


def export_status(status, folder=None, drive=False):
    # No prompts, keys, account names, URLs or provider response bodies.
    now = datetime.datetime.now(datetime.timezone.utc)
    name = "josie-" + now.strftime("%Y%m%dT%H%M%SZ-") + secrets.token_hex(5) + ".json"
    payload = (json.dumps({"utc": now.isoformat(), "checks": status}, indent=2) + "\n").encode()
    home = Path.home() / ".local" / "state" / "josie"
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (home / name).open("xb") as f:
        f.write(payload)
    print("Local report:", home / name)
    if folder:
        dest = Path(folder) / name
        with dest.open("xb") as f:
            f.write(payload)
        if dest.read_bytes() != payload:
            raise Failure("folder readback mismatch")
        print("Folder copy verified locally. Check cloud sync in Files.")
    if drive:
        target = "gdrive:JOSIE Live/" + name
        rclone("rcat", target, payload=payload)
        if rclone("cat", target) != payload:
            raise Failure("Drive readback mismatch")
        print("Remote readback verified:", target)


def show(value, keys):
    for key in keys.values():
        if key:
            value = value.replace(key, "[hidden]")
    print("".join(c for c in value if c.isprintable() or c == "\n"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "session", "ask", "search"], nargs="?", default="check")
    dest = parser.add_mutually_exclusive_group()
    dest.add_argument("--drive", action="store_true", help="upload status only via rclone remote gdrive")
    dest.add_argument("--folder", help="copy status to an existing selected folder")
    args = parser.parse_args(argv)
    os.umask(0o077)
    if args.mode in ("ask", "search"):
        name = "OpenAI" if args.mode == "ask" else "Firecrawl"
        key = credential(name, True)
        if not key:
            raise Failure("missing credential")
        query = input("Prompt: " if name == "OpenAI" else "Search: ").strip()
        if not query or key in query:
            raise Failure("empty or unsafe input")
        show((answer if name == "OpenAI" else search)(query, key), {name: key})
        return 0

    keys = {}
    status = {}
    failed = False
    for name in SERVICES:
        try:
            keys[name] = credential(name, args.mode == "session", fresh=args.mode == "session")
            status[name] = check(name, keys[name])
            failed |= status[name] == "no credits remaining"
        except Failure as error:
            status[name] = str(error)
            failed = True
        print(name, "-", status[name])
    try:
        export_status(status, args.folder, args.drive)
    except (Failure, OSError) as error:
        print(str(error) if isinstance(error, Failure) else "Report write failed.", file=sys.stderr)
        failed = True
    if args.mode == "session" and any(keys.values()):
        print("Use /web followed by a query for Firecrawl. Other prompts go to OpenAI. Requests can cost money.")
        while True:
            prompt = input("Gem (/quit to exit)> ").strip()
            if prompt == "/quit":
                break
            if not prompt or any(key and key in prompt for key in keys.values()):
                continue
            try:
                if prompt.startswith("/web "):
                    show(search(prompt[5:], keys.get("Firecrawl")), keys)
                else:
                    show(answer(prompt, keys.get("OpenAI")), keys)
            except Failure as error:
                print(error)
    return int(failed)


def run(argv=None):
    try:
        return main(argv)
    except Failure as error:
        print(error, file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        return 130


if __name__ == "__main__":
    sys.exit(run())
