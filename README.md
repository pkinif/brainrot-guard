<p align="center">
  <h1 align="center">brainrot-guard</h1>
  <p align="center"><em>Your compile finished four minutes ago. You're still on Reddit.</em></p>
</p>

<p align="center">
  <a href="https://github.com/dopamines-/brainrot-guard/actions/workflows/ci.yml"><img src="https://github.com/dopamines-/brainrot-guard/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-lightgrey" alt="Linux | macOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT"></a>
</p>

![demo](https://github.com/dopamines-/brainrot-guard/assets/demo.gif)

---

You know the move. `cargo build` says "Compiling…" and your thumb opens X. The build succeeds. You don't notice. You're reading a thread about a language you've never used.

**brainrot-guard** makes that reflex cost squats.

## Before / after

You want to stop doomscrolling during build waits. Your brain installs a browser extension, a DNS sinkhole, a VPN profile, a Raspberry Pi, and a Notion tracker you'll never open.

With brainrot-guard:

```bash
# ponytail: the OS already has a block list. It's called /etc/hosts.
brainrot-guard start
```

Want Facebook back? Do the burpees. Lie to the CLI at your own shame — we don't judge, we just don't unlock.

## How it works

Before opening a distraction site, climb the only ladder that matters:

```
1. Are you blocked?              → yes: good
2. Do you actually need it?      → probably not
3. Got idle energy?              → squats
4. Still lying?                  → respect. stay blocked.
5. Only then: 5 minutes, re-block
```

No guilt sermons. No parental controls. If you're bored enough to edit `/etc/hosts` by hand, you've earned it.

## Install

The most effort brainrot-guard will ever ask of you (after the squats):

```bash
pipx install brainrot-guard
brainrot-guard config sites add facebook.com   # defaults exist; this is for your special addictions
sudo brainrot-guard start
```

That's it. He'd be proud. He won't say it.

(`sudo` only for `/etc/hosts`. Everything else runs as you. We're lazy, not reckless.)

From source:

```bash
git clone https://github.com/dopamines-/brainrot-guard.git
cd brainrot-guard
pip install -e .
sudo brainrot-guard start
```

Keep it running in a tmux session if you're the sort of person who closes terminals mid-sprint.

## Unlock ritual

```bash
brainrot-guard unlock
```

```
╭─ brainrot-guard ─────────────────────────────────╮
│  Do 25 squats. Timer starts now.                 │
│  ████████████░░░░░░░░  0:32                      │
│  Your PR can wait. Your glutes can't.            │
╰──────────────────────────────────────────────────╯
Did you actually do them? [y/n]
```

- **no** → `Respect. Sites stay blocked.`
- **yes** → 5 minutes of access, then auto re-block
- **3rd unlock today** → more reps. The algorithm remembers your choices.

## Commands

| Command | What it does |
|---------|--------------|
| `brainrot-guard start` | Block sites. Start daemon. Go write code. |
| `brainrot-guard stop` | Unblock everything. Kill daemon. Clean exit. |
| `brainrot-guard unlock` | Exercise first. Honesty system second. |
| `brainrot-guard status` | Blocked? Unlocked until when? Today's rep count. |
| `brainrot-guard config` | Add/remove sites. Tweak unlock window. |
| `brainrot-guard stats week` | Proof you sometimes do the squats. |

## Configuration

`~/.config/brainrot-guard/config.toml` — created on first run.

```bash
brainrot-guard config show
brainrot-guard config sites list
brainrot-guard config sites add news.ycombinator.com
brainrot-guard config set general.unlock_window_minutes 10
```

Defaults block the usual suspects (Facebook, LinkedIn, X/Twitter, Reddit, YouTube, Instagram). Challenge pool, escalation multipliers, and timer copy live in the same file. See [`config.py`](src/brainrot_guard/config.py) for the full default template.

**Escalation:** each successful unlock in a calendar day scales reps — 15 squats → 25 → 40 → 60, then ×1.5 per step.

**Timezone:** daily stats use your local timezone for "today" boundaries.

## FAQ

**Does it work on Windows?**
No. `/etc/hosts` is a Unix thing. Use WSL and accept your life choices.

**Can it verify I did the push-ups?**
No webcam. No accelerometer. No lie detector. We're building a guard, not a gym app. Honor system. The "no" path exists because integrity should be yours, not ours.

**What if I `sudo` edit hosts myself?**
You bypassed a CLI that asks you to do burpees. You played yourself.

**Why not a browser extension?**
Extensions are one Alt-Tab away from disabled. `/etc/hosts` is sudo. Friction where it counts.

**Why "brainrot-guard"?**
You know exactly why.

**Is this compatible with [ponytail](https://github.com/DietrichGebert/ponytail)?**
Yes. The best distraction blocker is the one with the fewest moving parts. This is `/etc/hosts` and squats.

## Uninstall

```bash
brainrot-guard stop   # cleans the hosts block. always.
pipx uninstall brainrot-guard
```

If you manually edited the sentinel block, that's on you. `stop` tries. ponytail: we don't parse your life.

## License

[MIT](LICENSE). The shortest license that works.
