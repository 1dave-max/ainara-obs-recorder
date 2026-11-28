# Ainara OBS Recorder

A skill for [Ainara](https://github.com/khromalabs/ainara) that lets you control OBS Studio screen
recording by voice/chat. Pure remote control over OBS's own built-in `obs-websocket` API — it never
captures or encodes video itself, and it launches OBS for you if it isn't already running.

## What it can do

- **"start recording my screen"** — launches OBS if it isn't already open, waits a few seconds so you
  can switch to whatever you want recorded, then starts recording the currently active OBS scene.
- **"stop recording"** — stops it and tells you where OBS saved the file.
- **"pause the recording"** / **"resume recording"**
- **"am I recording?"** — reports whether it's currently recording and for how long.
- **"open OBS"** — just launches the app without touching recording.

When it has to launch OBS itself, it starts minimized to the system tray by default rather than
popping open on top of whatever you're doing — OBS still launches and initializes completely
normally underneath.

## Install

1. Copy `my_skills/tools/obs.py` into your Ainara checkout's `my_skills/tools/` folder.
2. Add `obsws-python` to `my_skills/requirements.txt` (Ainara auto-installs it into `my_skills/.venv`
   on the next restart — no manual `pip install` needed).
3. Follow the one-time OBS-side setup below.
4. Restart Ainara and try "start recording my screen".

<details>
<summary><strong>One-time OBS setup</strong> (click to expand)</summary>

### Prerequisites

- Ainara already installed and able to start (Polaris or `scripts/scheduler.py`).
- OBS Studio 28 or newer. obs-websocket (the API this skill talks to) ships built into OBS from that
  version on — nothing extra to install inside OBS itself. (Older OBS needs the separate
  obs-websocket 5.x plugin, not covered here.)
- No OBS account or login is needed — just a local server toggle.

### Step 1 — Enable OBS's WebSocket server

1. Open OBS Studio.
2. Go to **Tools → WebSocket Server Settings** (older OBS: **Tools → obs-websocket Settings**).
3. Tick **Enable WebSocket server**.
4. Note the **Server Port** — default `4455`, which is also this skill's default, so you usually
   don't need to change or configure anything.
5. If **Enable Authentication** is ticked, click **Show Connect Info** (or the eye icon) and note the
   **Server Password** — you'll need it in Step 2. If you're the only one with access to this
   machine, feel free to untick authentication instead and skip the password entirely.
6. Click **OK**.

### Step 2 — Give Ainara the port/password (only if you changed either)

If you left the port at `4455` and turned authentication off, skip this step. Otherwise, add this to
`~/.config/ainara/ainara.yaml`:

```yaml
skills:
  tools_obs:
    port: 4455                        # only if you changed it in OBS
    password: "the-server-password"   # only if authentication is enabled
```

(or set the environment variables `OBS_WS_PORT` / `OBS_WS_PASSWORD` instead — env vars always win
over `ainara.yaml` if both are set).

### Step 3 — Set up a full-screen scene

This skill only starts/stops whatever OBS is already pointed at — it doesn't build a scene for you.

1. In OBS, create a scene (or use an existing one) with a full-screen capture source: **Display
   Capture** on Linux/Windows, **Screen Capture** on macOS.
2. Make that scene the currently active/program scene in OBS.

If you keep several scenes around, name the one you want and add it to `ainara.yaml`:

```yaml
skills:
  tools_obs:
    scene_name: "Full Screen"   # exact scene name -- Ainara switches to it automatically
```

### Step 4 — Restart Ainara once

This lets it auto-install `obsws-python` into `ainara/my_skills/.venv` (it reads
`my_skills/requirements.txt` and installs anything missing on every startup).

### (optional) OBS popping open when it auto-launches

By default `start_recording` launches OBS minimized to the system tray (needs OBS's own **Show
system tray icon** setting enabled — on by default). If you'd rather it always pop open visibly:

```yaml
skills:
  tools_obs:
    minimize_to_tray: false   # default true
```

### Troubleshooting

| Symptom | Fix |
|---|---|
| "Could not reach OBS's WebSocket server in time" | Make sure OBS Studio is installed and its WebSocket server is enabled (Step 1). If it's already open, check the port in `ainara.yaml`/`OBS_WS_PORT` matches what OBS shows. |
| "the password doesn't match" | Re-check `skills.tools_obs.password` (or `OBS_WS_PASSWORD`) against OBS's Server Password, or turn authentication off in OBS. |
| "Could not launch OBS Studio -- it doesn't appear to be installed" | Ainara only tries the `obs` binary, Flatpak, and Snap on Linux (`open -a OBS` on macOS, `obs64` on PATH on Windows). Open OBS yourself first, then retry. |
| Recording starts but nothing useful is captured | The currently active OBS scene doesn't have a working Display/Screen Capture source — this skill doesn't create sources. |
| "obsws-python is not installed in the user-skills venv" | Restart Ainara so it installs from `my_skills/requirements.txt`, or run `ainara/my_skills/.venv/bin/pip install obsws-python` once by hand. |

### All settings (`~/.config/ainara/ainara.yaml`)

```yaml
skills:
  tools_obs:
    # host: "localhost"                # default localhost
    # port: 4455                       # default 4455
    # password: "..."                  # only if OBS auth is enabled
    # scene_name: "Full Screen"        # switch to this scene before every recording
    # auto_launch_app: true            # default true -- try opening OBS when it's not running
    # start_delay_seconds: 5           # default 5 -- pause before recording actually starts
    # minimize_to_tray: true           # default true -- launch OBS minimized when auto-launched
```

</details>

See `LICENSE_LGPL3.md` for the license this file carries.
