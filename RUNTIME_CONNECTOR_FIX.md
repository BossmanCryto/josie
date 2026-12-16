# Running JOSIE

Run `bash scripts/check_workspace.sh` in a checkout with Python 3.10+ and Bash. The Codespaces configuration runs the same checks in Python 3.12. They use a temporary home directory, simulated provider responses and a loopback HTTP server. No provider keys are required. A green test run verifies the code paths exercised by those tests. It does not establish that a remote account or device is accessible.

## Quick checks

```bash
python3 agi status
python3 agi connectors status
python3 agi connectors start
```

The last command starts the foreground dashboard on loopback. Stop it with Ctrl-C. The dashboard and CLI report configuration only. Gmail and Calendar require a token and matching entries in `GOOGLE_OAUTH_SCOPES`. Quote space-separated scopes. A Drive remote alone provides no evidence of mail or calendar access.

The installer reads supported entries from `~/.config/josie-connected-apps/config.env` as data. Existing environment variables take precedence. Setup no longer appends shell startup code. Older installations may still have a line sourcing this file in `~/.bashrc`. Review and remove that old installer line before using an untrusted configuration.

## CLI

Run `./agi` in an interactive terminal or use `python3 bin/agi repl`. Type `:paste` for multiline input, end with `:end`, or type `:quit`. Use `agi shell` for an interactive shell and `agi shell command arg` to run an explicit command. The legacy automatic command execution aliases are disabled.

The default provider order tries the local cockpit and Ollama first. A configured OpenRouter key enables a remote fallback. Set `JOSIE_PROVIDER_ORDER=local,ollama` to restrict requests to those two providers. Pollinations requires explicit opt-in with `JOSIE_ENABLE_POLLINATIONS=1` and sends the prompt in the URL. Service failures trigger a per-provider cooldown. The dashboard and the local chat cockpit are separate services and need distinct ports if run at the same time.

## Evidence and recovery

The Android audit separates executed checks from unused slots and untested actions. It avoids acquiring wake locks, launching arbitrary modules or starting the CLI. Exit codes 0, 1 and 2 mean complete success, at least one failure, and incomplete coverage respectively. The two telemetry helpers preserve unreadable history and distinguish rule output from actual inference. Run the helpers sequentially because they use the same ledger.

See [Connected apps](CONNECTED_APPS_TERMUX.md) for the Termux and iSH entry points.

## a-Shell mini

Use `python3 agi status`, `python3 agi fetch https://example.com`, or `python3 agi web` from an existing checkout. Python handles iOS HTTPS requests without a native Firecrawl CLI; Linux and Termux retain the existing CLI path. Search and scrape may consume authorized credits. The `fetch` command is static HTML only. The legacy unauthenticated device-control server is disabled, not removed. `fix` performs diagnostics only. The dashboard binds to loopback. Actual iPad execution and live providers remain unverified.

### Unified interactive session

Run `python3 agi repl` from the checkout. The explicit `:fetch https://example.com` command makes a bounded HTTPS request without a provider key; safe HTTPS redirects are allowed only for credential-free GET requests. Type `:help` for local commands, and `:quit` to exit. Plain text is sent to the selected AI providers, not executed as code. An existing OpenAI API credential can be used by explicitly setting `JOSIE_PROVIDER_ORDER=openai` (API usage may cost money). This does not change the default provider order. Use `OPENAI_MODEL` to select a supported model. No account connection in ChatGPT is automatically transferred into the terminal.

### a-Shell prompt troubleshooting

Run shell commands only at the a-Shell prompt, not at Python's `>>>` or an older URL-only prompt. A local `JOSIE/manifest.json` is an inventory, not an installed CLI. From an existing source checkout, run `python3 agi --help` to confirm the launcher exists. Python 3.13's traditional console can be selected by setting `PYTHON_BASIC_REPL=1` before starting interactive Python; JOSIE's script entry point does not require that console. No Apple account registrations or system packages are needed for JOSIE's static fetch.
