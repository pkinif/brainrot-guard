# Show HN — draft

Copy-paste into https://news.ycombinator.org/submit

---

**Title (pick one):**

- Show HN: brainrot-guard – block distraction sites until you do squats
- Show HN: I block Facebook at the OS level until I finish 40 squats
- Show HN: A CLI that makes doomscrolling cost reps (hosts + Chrome extension)

**URL:** https://github.com/pkinif/brainrot-guard

**Text:**

I built this for myself. My compile would finish and I'd still be on Reddit. Blocking apps were too easy to disable. So I made distraction sites cost squats.

How it works:

- Blocks Facebook, Reddit, YouTube, etc. via a Chrome extension (DNR redirect to a challenge page) with an optional `/etc/hosts` backup layer.
- To unlock: random challenge (squats, push-ups, …), timer runs, then an honesty prompt. Yes → 5 minutes of access → auto re-block.
- Reps escalate through the day if you keep unlocking.
- On Windows: background service on localhost:9876, one UAC at install, then no more prompts for daily unlock.

Stack: Python CLI, local HTTP API, MV3 Chrome extension, Task Scheduler on Windows. Linux/macOS use hosts blocking + the same unlock flow.

Install (Windows):

    git clone https://github.com/pkinif/brainrot-guard.git
    cd brainrot-guard
    .\scripts\install.ps1 -Full

Then load `extension/` in Chrome and click Sync rules.

Not a parental control tool — honor system, no webcam. You can still bypass it if you really want to; the friction is the point.

Demo GIF in the README. Happy to answer questions about the hosts vs extension split, the stop lock (can't disable for 2h after start), or the Windows service setup.

---

## Posting tips

- Post **Tuesday–Thursday, 9–11am US Eastern** for best HN traffic.
- Stay online 2–3 hours to reply to every comment quickly.
- If someone asks "why not Cold Turkey / Freedom?" — honest answer: those are good products; this is open-source, CLI-first, and the unlock ritual is the feature.
- If someone asks about bypass — acknowledge it; self-control tools aren't DRM.

## Reddit variants (shorter)

**r/sideproject / r/ADHD / r/productivity**

Title: I made a tool that blocks social media until I do squats — open source

Body: Same hook as above, 3 paragraphs max, link to repo, mention the demo GIF.

**r/programming**

Angle: "Hosts file + Chrome DNR + local API — how I wired a focus tool on Windows without disabling Secure DNS."
