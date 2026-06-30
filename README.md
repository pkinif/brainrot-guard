<p align="center">
  <h1 align="center">brainrot-guard</h1>
  <p align="center"><em>Your build finished four minutes ago. You're still on Facebook.</em></p>
  <p align="center">Block distraction sites. Unlock with squats.</p>
</p>

<p align="center">
  <a href="https://github.com/dopamines-/brainrot-guard/actions/workflows/ci.yml"><img src="https://github.com/dopamines-/brainrot-guard/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey" alt="Windows | Linux | macOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT"></a>
</p>

![demo](https://github.com/dopamines-/brainrot-guard/assets/demo.gif)

---

brainrot-guard blocks Facebook, Reddit, YouTube, and the rest until you complete a short physical challenge. Say you did the reps — get 5 minutes. Lie — sites stay blocked. Temporary access, then auto re-block.

Built for developers who notice the compile finished and their thumb didn't stop scrolling.

Two layers:

| Layer | Role |
|-------|------|
| **Chrome extension** (recommended on Windows) | Redirects blocked domains to a challenge page inside the browser. Works with Secure DNS enabled. |
| **Hosts file** | System-wide block as backup. Requires admin to write on Windows. Skipped when Chrome mode is on and hosts is not writable. |

Everything else — unlock flow, stop lock, stats — runs through a local HTTP API (`127.0.0.1:9876`).

## Quick start

### Linux / macOS / WSL

```bash
pipx install brainrot-guard
brainrot-guard config sites add facebook.com   # defaults already include common sites
brainrot-guard start                            # prompts for sudo when writing /etc/hosts
brainrot-guard unlock
```

From source:

```bash
git clone https://github.com/dopamines-/brainrot-guard.git
cd brainrot-guard
bash scripts/install-wsl.sh
source .venv/bin/activate
brainrot-guard start
```

Do not run `sudo brainrot-guard` — sudo breaks the venv PATH. The tool asks for elevation only when it needs to touch `/etc/hosts`.

### Windows (recommended setup)

Install from **PowerShell**, not WSL — WSL only blocks Linux apps, not Chrome on Windows.

**One command** (venv + config + service; one UAC prompt for `install`):

```powershell
cd brainrot-guard
.\scripts\install.ps1 -Full
```

Then load the Chrome extension: `chrome://extensions` → Developer mode → **Load unpacked** → `extension/` → **Sync rules now**.

**Step by step** (same result):

```powershell
cd brainrot-guard
.\scripts\install.ps1
.\.venv\Scripts\Activate.ps1
pip install -e .

brainrot-guard config set general.auto_start_on_boot true
brainrot-guard config set chrome.enabled true
brainrot-guard install          # one UAC — registers SYSTEM task + starts service
brainrot-guard status
```

**Chrome extension:**

1. Open `chrome://extensions`
2. Enable Developer mode → **Load unpacked** → select the `extension/` folder
3. Click the extension icon → **Sync rules now**

Visiting a blocked site (e.g. `facebook.com`) opens the challenge page. Complete the timer, confirm honestly, and you get temporary access.

After `install`, `unlock`, `status`, and the extension page talk to the background service — **no further UAC prompts** for daily use.

| Command | Admin (UAC)? |
|---------|----------------|
| `install` | once |
| `fix-hosts` | once (if needed, see below) |
| `unlock`, `status`, `repair` | never |
| `stop` | never — but refused during stop lock |
| `uninstall` | once |

Config and state on Windows live in `C:\ProgramData\brainrot-guard\` (shared between your user session and the SYSTEM service).

#### If something breaks on Windows

```powershell
brainrot-guard repair          # restart service, no UAC
brainrot-guard fix-hosts       # one UAC — removes stale entries from hosts file
```

Run `fix-hosts` once if sites show **connection refused** after unlock while Chrome mode is on. That means an old hosts block is still active; the extension cannot override it.

Reload the extension after updates (`chrome://extensions` → Reload → Sync rules).

#### Stop lock

After `start` or boot auto-start, `stop` is blocked for `stop_cooldown_hours` (default 2). Use `unlock` for temporary access instead. To fully remove blocking: wait for the lock to expire, or run `uninstall`.

## Unlock flow

```bash
brainrot-guard unlock
```

1. A random challenge is picked (squats, push-ups, or a short action prompt).
2. A timer runs for the configured duration.
3. You confirm whether you actually did it.
4. **Yes** → sites open for `unlock_window_minutes` (default 5), then re-block.
5. **No** → sites stay blocked. No penalty beyond that.

Rep count escalates with each successful unlock in the same calendar day (15 → 25 → 40 → 60, then ×1.5 per step).

The Chrome block page follows the same flow via the local API.

## Commands

| Command | Description |
|---------|-------------|
| `install` | Register Windows always-on service (one UAC). |
| `uninstall` | Remove service and clean hosts block. |
| `repair` | Restart service after crashes or port conflicts (Windows). |
| `fix-hosts` | Remove brainrot-guard block from hosts file (one UAC). |
| `start` | Activate blocking via service or legacy daemon. |
| `stop` | Deactivate blocking — refused during stop lock. |
| `unlock` | Start the exercise challenge. |
| `status` | Active state, stop lock, today's stats. |
| `restart` | Restart scheduled task (one UAC). |
| `config` | Sites, unlock window, Chrome mode, challenges. |
| `stats week` | Exercise history. |

## Configuration

**Linux / macOS:** `~/.config/brainrot-guard/config.toml`

**Windows:** `C:\ProgramData\brainrot-guard\config.toml`

```bash
brainrot-guard config show
brainrot-guard config sites list
brainrot-guard config sites add news.ycombinator.com
brainrot-guard config set general.unlock_window_minutes 10
brainrot-guard config set general.stop_cooldown_hours 2
brainrot-guard config set chrome.enabled true
brainrot-guard config challenges-reset    # restore default challenge pool
```

Default blocked sites: Facebook, LinkedIn, X/Twitter, Reddit, YouTube, Instagram (plus companion CDN domains where relevant).

See [`config.py`](src/brainrot_guard/config.py) for the full default template.

## Architecture (Phase 2)

```
┌─────────────┐     HTTP :9876     ┌──────────────────┐
│ Chrome ext  │ ◄────────────────► │  Windows service │
│ (DNR rules) │                    │  (Task Scheduler)│
└──────┬──────┘                    └────────┬─────────┘
       │ redirect                           │ optional
       ▼                                    ▼
 blocked.html                         /etc/hosts block
 (challenge UI)                       (backup layer)
```

- **API** (`api_port`, default 9876): session control, unlock, status, domain list for the extension.
- **Extension** (`extension/`, MV3): syncs DNR rules from the API; redirects main-frame requests to `blocked.html`.
- **Service** (`service-run`): poll loop for auto re-block after unlock expiry; boot auto-start when configured.
- **Hosts**: applied when Chrome is off, or as a writable backup when Chrome is on. In Chrome-only mode without write access, blocking is extension-only.

Legacy Phase 1 (`start` without `install`, repeated UAC on each hosts write) still works but is deprecated on Windows.

## FAQ

**Does it verify that I did the exercises?**
No. Honor system. Saying "no" keeps sites blocked — that's the intended honest path.

**Can I bypass it by editing hosts manually?**
Yes. The tool assumes you installed it because you want the friction.

**Why an extension if hosts already blocks sites?**
Hosts blocking alone gives ugly browser errors. The extension shows a proper challenge page and clears rules on unlock. On Windows, the extension also works when the service cannot write to hosts.

**Do I need to disable Chrome Secure DNS?**
No, if the extension is loaded and rules are synced. Secure DNS bypasses hosts but not extension redirects.

**I'm a developer and I need to stop during the stop lock.**
You can't — that's deliberate. Use `unlock` for temporary access, wait for the lock to expire, or `uninstall`.

**WSL vs native Windows?**
WSL blocks Linux network stack only. To block Chrome on Windows, install natively in PowerShell and use the extension.

## Development

```bash
pip install -e ".[dev]"
pytest -q
```

## Uninstall

```bash
brainrot-guard uninstall
pipx uninstall brainrot-guard   # if installed via pipx
```

On Linux/macOS without the Windows service: `brainrot-guard stop` removes the hosts block.

## License

[MIT](LICENSE)
