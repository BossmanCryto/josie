# Connected Apps in Termux

This is a free local setup for the JOSIE connected-app dashboard. It installs only open-source command-line tools available in Termux. It does not bypass provider sign-in, create paid accounts, expose passwords, or promise that an account is authorized when it is not.

## One run

After this branch is merged, paste this into Termux:

```bash
pkg install -y curl && curl -fsSL https://raw.githubusercontent.com/BossmanCryto/josie/main/scripts/termux_connected_apps.sh | bash
```

The script installs Python, Git, GitHub CLI, rclone and curl; creates a private local configuration file; clones or updates `~/josie`; opens official setup pages when `termux-open-url` is available; and prints a status report without printing secrets.

## Account authorization

Provider approval remains interactive for security:

- Run `rclone config`, create a Google Drive remote named `gdrive`, and complete Google's sign-in.
- Run `rclone config`, create a Microsoft OneDrive remote named `outlook`, and complete Microsoft's sign-in.
- Run `gh auth login --web` for GitHub.
- For Gmail and Google Calendar, use an OAuth client or connector that requests those exact scopes. An rclone Drive login alone does not grant Gmail or Calendar access.
- Select or create a Google Cloud project, then place only its project ID in `~/.config/josie-connected-apps/config.env`. If using a service-account file, set `GOOGLE_APPLICATION_CREDENTIALS` to its local path.
- Create a Firecrawl key in your Firecrawl account, then place it in the same local config file.
- Set `ACADEMIC_EMAIL` only if “Academic” means your school identity. A school portal such as Canvas requires its own connector and login.

Never commit `config.env`, OAuth client secrets, service-account JSON, refresh tokens or API keys.

## Commands

```bash
bash ~/josie/scripts/termux_connected_apps.sh status
bash ~/josie/scripts/termux_connected_apps.sh auth
bash ~/josie/scripts/termux_connected_apps.sh start
```

The dashboard listens only on `127.0.0.1:8080` by default.

## Limits

This script can install tools, prepare safe local configuration and detect setup. It cannot accept consent screens for you, recover unknown credentials, create provider keys, activate billing or infer which academic service you use. Those actions must remain under your control.

## JOSIE Live on iSH or Linux

Use Python 3.8+ with TLS support. With a checkout of this branch, run
`sh scripts/build_ish_installer.sh > josie-ish.sh`, then `sh josie-ish.sh`.
On iPad you can also save the standalone installer in the iSH home directory
through Files, then run `sh ~/josie-ish.sh`. Keep iSH in the foreground.
The installer adds Python and certificates via apk if Python is absent on Alpine.
It backs up a changed local installation and leaves shell profiles alone.

Session mode prompts privately for fresh keys, ignoring previously exported values.
Enter skips a provider. Use only new credentials. Revoke any exposed keys first.
The checks read OpenAI model metadata and Firecrawl credit status. A permission
error on either endpoint can reflect a restricted key. These checks do not prove
generation works. Other than slash commands, input goes to the OpenAI Responses API.
Use `/web topic` for Firecrawl only and `/quit` to exit. Avoid sensitive prompts.
Generation and search can consume paid credits. The session does not save input.
Set OPENAI_MODEL to change the model from gpt-4.1-mini.

For repeatable checks after rotation, supply fresh OPENAI_API_KEY and
FIRECRAWL_API_KEY from a trusted local environment and run
`python3 -I ~/.local/share/josie-live/josie_live.py check`.
Exit 1 means at least one check or export needs attention.
The standalone ask and search commands also accept environment credentials.

## Drive automation

Use `sh ~/josie-ish.sh session --drive` with an existing Google Drive rclone
remote named gdrive. Verify the selected account in rclone first. With an
authenticated remote, every run creates one timestamped JSON health report in
JOSIE Live and reads it back. The ChatGPT connection does not sign in rclone.
Run `rclone config` on a supported device to set up that remote if needed.
With only Files available, use an existing writable folder instead:

```sh
mkdir -p "$HOME/selected"
mount -t ios . "$HOME/selected" && sh ~/josie-ish.sh session --folder "$HOME/selected"
```

Choose the intended folder when prompted. Some providers do not allow folder
selection. In that case move just the timestamped report via Files.
Local readback cannot verify cloud sync. With no flag, reports stay under
~/.local/state/josie. Neither mode sends source files, keys, prompts,
conversation text, or web results to the remote. There is no background daemon.
