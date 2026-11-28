# Ainara AI Companion Framework Project
# Copyright (C) 2025 Rubén Gómez - khromalabs.org
#
# This file is dual-licensed under:
# 1. GNU Lesser General Public License v3.0 (LGPL-3.0)
#    (See the included LICENSE_LGPL3.txt file or look into
#    <https://www.gnu.org/licenses/lgpl-3.0.html> for details)
# 2. Commercial license
#    (Contact: rgomez@khromalabs.org for licensing options)
#
# You may use, distribute and modify this code under the terms of either license.
# This notice must be preserved in all copies or substantial portions of the code.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# Lesser General Public License for more details.

"""
Ainara Skill: OBS Studio Screen Recording Control

Lets Ainara start/stop (and pause/resume) a full-screen recording in OBS
Studio, launching the app first if it isn't already running. Wraps OBS's
own built-in "obs-websocket" API (protocol v5) via the `obsws-python`
library. Built to sit alongside ToolsSpotify/ToolsFootball as another
my_skills/tools/ example -- everything needed lives in this one file, same
as every other skill in this directory.

REAL PATHS:
    this file      -> ainara/my_skills/tools/obs.py
    setup guide    -> ainara/my_skills/tools/OBS_SETUP_GUIDE.md (human-readable
                      walkthrough of the SETUP steps below)
    dependency     -> "obsws-python" in ainara/my_skills/requirements.txt --
                      auto-installed into my_skills/.venv by Ainara itself
                      (UserSkillProvider._setup_user_venv, see
                      framework/capabilities/skills.py) the next time Orakle
                      starts. You do NOT need to `pip install obsws-python`
                      yourself, in a venv or otherwise -- Ainara handles it.

SETUP -- do this once, in order:
  1. Make sure you're on OBS Studio 28 or newer -- obs-websocket v5 ships
     built into OBS itself from that version on (nothing extra to install
     inside OBS). Older OBS needs the separate obs-websocket 5.x plugin.
  2. In OBS: Tools -> "WebSocket Server Settings" (older OBS: "obs-websocket
     Settings"). Tick "Enable WebSocket server". Note the "Server Port"
     (default 4455 -- this skill's default too, so usually nothing to
     change). If "Enable Authentication" is on, click "Show Connect Info"
     (or the eye icon) and note the "Server Password" -- leave it unticked
     if you'd rather not deal with a password on a machine only you use.
  3. Provide the port/password to Ainara (only needed if you changed the
     port or turned authentication on) -- EITHER:
       a) Environment variables, checked first: OBS_WS_HOST, OBS_WS_PORT,
          OBS_WS_PASSWORD, set before starting Ainara. OR
       b) In ~/.config/ainara/ainara.yaml:
              skills:
                tools_obs:
                  # host: "localhost"                # optional, default localhost
                  # port: 4455                        # optional, default 4455
                  password: "the-server-password"     # only if auth is enabled in OBS
                  # scene_name: "Full Screen"          # optional -- see step 4
                  # auto_launch_app: true              # optional, default true
                  # start_delay_seconds: 5             # optional, default 5
                  # minimize_to_tray: true              # optional, default true -- see step 6
     Env vars always win over ainara.yaml if both are set (same precedence
     football.py/spotify.py use for their own credentials).
  4. In OBS, create (or pick) a scene with a full-screen capture source --
     "Display Capture" on Linux/Windows, "Screen Capture" on macOS -- and
     make it the currently active/program scene. This skill records
     whichever scene is active in OBS; it never builds one for you. If you
     keep several scenes around, set skills.tools_obs.scene_name above to
     that scene's exact name and Ainara will switch to it automatically
     before every recording, instead of trusting whatever's already active.
  5. Restart Ainara (so the my_skills venv picks up the new
     requirements.txt entry) and you're set -- try "start recording my
     screen", then later "stop recording".
  6. By default, when this skill has to launch OBS itself (start_recording
     with OBS not already open), it starts OBS minimized to the system
     tray instead of popping the window open on top of whatever you're
     doing -- see MINIMIZE_TO_TRAY below. Requires OBS's own "Show system
     tray icon" setting (Settings -> General -> System Tray) to stay
     enabled; it's on by default in OBS, nothing to change there normally.

IMPORTANT CAVEATS
  - This is pure remote-control: this skill never captures or encodes
    video itself, it only tells an already-running OBS what to do over
    the obs-websocket API. Where the recording is saved, its format and
    quality are whatever OBS's own Settings -> Output already has
    configured -- this skill doesn't touch any of that.
  - action="start_recording" deliberately waits (default 5s, see
    start_delay_seconds) after OBS is confirmed reachable before it
    actually starts recording, so you have a moment to switch to whatever
    you want on screen. That means this action normally takes 5+ seconds
    (plus longer the first time, while OBS itself is still launching) --
    that delay is expected, not a hang or an error.
  - If OBS isn't already running, action="start_recording" tries to
    launch it (see _launch_obs_app) and polls for its WebSocket server to
    come up before proceeding. action="stop_recording"/"pause_recording"/
    "resume_recording" deliberately do NOT auto-launch anything -- there
    is nothing to stop/pause if nothing was already recording. Set
    skills.tools_obs.auto_launch_app: false to disable auto-launch
    entirely and always require OBS to already be open.
  - Launching OBS only works if it's actually installed on this machine
    (tries the `obs` binary, then Flatpak/Snap on Linux, `open -a OBS` on
    macOS, or `obs64` on PATH on Windows) -- if none of those apply, open
    OBS yourself first, then retry.

MINIMIZE_TO_TRAY (start_recording's auto-launch only)
  When start_recording has to launch OBS itself (it wasn't already
  running), it passes OBS's own `--minimize-to-tray` startup flag by
  default, so the window starts minimized/in the system tray instead of
  popping open and grabbing focus. OBS still launches and initializes
  completely normally -- audio/video sources, the WebSocket server, all
  of it -- only the window's visibility is different. Set
  skills.tools_obs.minimize_to_tray: false to go back to a normal, visible
  launch. This only affects the auto-launch path inside start_recording;
  action="open_app" (explicitly asking to "open OBS") always launches it
  visibly, since that's presumably the point of asking for it by name.
  Note this only applies when this skill has to launch OBS itself -- if
  OBS is already open when you say "start recording", nothing about its
  window state changes either way.
"""

import logging
import os
import platform
import subprocess
import time
from pathlib import Path
from typing import Annotated, Any, Dict, List, Optional, Tuple

from ainara.framework.config import ConfigManager
from ainara.framework.skill import Skill

try:
    import obsws_python as obsws
    from obsws_python.error import OBSSDKError, OBSSDKRequestError

    OBSWS_AVAILABLE = True
except ImportError:
    OBSWS_AVAILABLE = False


class ToolsObs(Skill):
    """Start/stop/pause/resume a full-screen recording in OBS Studio, and
    check its recording status. Talks to OBS over its built-in
    obs-websocket API and launches the app if it isn't already running.
    """

    matcher_info = (
        "Use this skill for anything about recording the screen with OBS"
        " Studio. Actions: start_recording (launches OBS if needed, waits a"
        " few seconds so the user can get ready, then starts recording the"
        " currently active OBS scene -- no query needed), stop_recording"
        " (stops it and reports where the file was saved), pause_recording,"
        " resume_recording, recording_status (is it recording right now,"
        " for how long), open_app (just launch the local OBS Studio app"
        " without touching recording)."
        "\n\nExamples: 'start recording my screen'/'record my screen'/'start"
        " screen recording' (action=start_recording), 'stop recording'/'stop"
        " the screen recording'/'finish recording' (action=stop_recording),"
        " 'pause the recording' (action=pause_recording), 'resume"
        " recording' (action=resume_recording), 'am I recording?'/'how long"
        " have I been recording' (action=recording_status), 'open OBS'"
        " (action=open_app)."
        "\n\naction=start_recording intentionally takes several seconds"
        " (5+ by default, longer the first time while OBS itself launches)"
        " before it returns -- it's deliberately waiting so the user can"
        " switch to what they want recorded before capture starts. Don't"
        " treat that delay as a failure or retry the call because of it."
        "\n\nWhen start_recording has to launch OBS itself (it wasn't"
        " already open), it starts minimized/in the system tray by default"
        " rather than popping open on screen -- this is expected behavior,"
        " not a failure to launch; OBS is still running and will still"
        " start recording normally."
        "\n\nIf this returns an error about OBS not being reachable, a"
        " wrong password, or OBS not being installed, relay that error to"
        " the user as-is (it already explains the fix) rather than"
        " retrying or inventing a workaround."
        "\n\nKeywords: OBS, OBS Studio, screen recording, screen capture,"
        " record my screen, record the screen, stop recording, pause"
        " recording, resume recording, webcam, capture, video recording."
    )

    DEFAULT_HOST = "localhost"
    DEFAULT_PORT = 4455
    DEFAULT_START_DELAY = 5

    # Written on every successful stop_recording so other skills (see
    # tools/autoedit.py) can find "the last recording" without the user
    # having to repeat the file path.
    LAST_RECORDING_PATH = Path(
        os.path.expanduser("~/.config/ainara/obs_last_recording.txt")
    )

    def __init__(self):
        super().__init__()
        self.logger = logging.getLogger(__name__)
        self.config_manager = ConfigManager()

    # ---------------------------------------------
    # SETUP / CONNECTION HELPERS
    # ---------------------------------------------

    def _resolve(self, config_key: str, env_var: str, default=None):
        """Env var first, then ainara.yaml under skills.tools_obs.<key> --
        same env-then-config precedence football.py/spotify.py use for
        their own credentials."""
        val = os.environ.get(env_var)
        if val:
            return val
        try:
            resolved = self.config_manager.get(f"skills.tools_obs.{config_key}")
        except Exception:
            resolved = None
        return resolved if resolved is not None else default

    def _connect_once(
        self, host: str, port: int, password: str, timeout: float
    ) -> Tuple[Optional[Any], Optional[Dict[str, Any]], bool]:
        """One connection attempt. Returns (client, error, retryable).
        retryable=True means "OBS just isn't up yet, keep polling";
        retryable=False means a fatal error not worth retrying (e.g. a
        wrong password)."""
        try:
            client = obsws.ReqClient(
                host=host, port=port, password=password or "", timeout=timeout
            )
            return client, None, False
        except OBSSDKError as e:
            msg = str(e)
            if "identify" in msg.lower() or "authenticat" in msg.lower():
                return None, {
                    "success": False,
                    "error": (
                        "OBS WebSocket rejected the connection -- the"
                        " password doesn't match. Check"
                        " skills.tools_obs.password (or OBS_WS_PASSWORD)"
                        " against OBS's Tools > WebSocket Server Settings >"
                        " Server Password (or turn authentication off"
                        " there)."
                    ),
                }, False
            return None, {
                "success": False,
                "error": f"obs-websocket error: {msg}",
            }, False
        except (ConnectionRefusedError, TimeoutError, OSError) as e:
            return None, {
                "success": False,
                "error": "connection_failed",
                "details": str(e),
            }, True
        except Exception as e:
            self.logger.warning(f"TOOLS_OBS: unexpected connect error: {e}")
            return None, {
                "success": False,
                "error": "Unexpected error connecting to OBS.",
                "details": str(e),
            }, True

    def _disconnect(self, client) -> None:
        try:
            if hasattr(client, "disconnect"):
                client.disconnect()
            elif hasattr(client, "ws"):
                client.ws.close()
        except Exception:
            pass

    def _launch_obs_app(self, minimize_to_tray: bool = False) -> bool:
        """Best-effort launch of the local OBS Studio client, mirroring the
        OS-branching style orakle/skills/system/applauncher.py and
        spotify.py's _launch_spotify_app use for general app launches.
        Tries a few common install methods in order and gives up silently
        (the caller polls for the WebSocket server and reports its own
        error) if none are present.

        minimize_to_tray=True appends OBS's own '--minimize-to-tray'
        startup flag, so the window starts minimized/in the system tray
        instead of popping open and grabbing focus -- OBS still launches
        and initializes completely normally, only its window visibility
        differs. See the module docstring's MINIMIZE_TO_TRAY section."""
        system = platform.system()
        tray_arg = ["--minimize-to-tray"] if minimize_to_tray else []
        if system == "Linux":
            attempts = [
                ["obs", *tray_arg],
                ["flatpak", "run", "com.obsproject.Studio", *tray_arg],
                ["snap", "run", "obs-studio", *tray_arg],
            ]
        elif system == "Darwin":
            attempts = [
                ["open", "-a", "OBS", *(["--args", *tray_arg] if tray_arg else [])]
            ]
        elif system == "Windows":
            attempts = [["cmd", "/c", "start", "", "obs64", *tray_arg]]
        else:
            attempts = []

        for cmd in attempts:
            try:
                subprocess.Popen(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                self.logger.info(f"TOOLS_OBS: launched via {cmd[0]}")
                return True
            except (FileNotFoundError, OSError):
                continue
        return False

    def _ensure_reachable(
        self,
        host: str,
        port: int,
        password: str,
        launch_if_missing: bool,
        max_wait: float,
        poll_interval: float = 1.5,
    ) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
        """For action='start_recording' (launch_if_missing=True) -- if OBS's
        WebSocket server isn't reachable yet, tries launching the local app
        and polls briefly for it to come up before giving up. Other actions
        (stop/pause/resume/status) pass launch_if_missing=False -- there is
        nothing useful to stop/pause if nothing was already open."""
        client, err, retryable = self._connect_once(host, port, password, timeout=2)
        if client:
            return client, None
        if not retryable:
            return None, err

        if launch_if_missing:
            minimize = self.config_manager.get(
                "skills.tools_obs.minimize_to_tray", True
            )
            launched = self._launch_obs_app(minimize_to_tray=bool(minimize))
            if not launched:
                max_wait = min(max_wait, 6)

        deadline = time.monotonic() + max_wait
        while time.monotonic() < deadline:
            time.sleep(poll_interval)
            client, err, retryable = self._connect_once(host, port, password, timeout=2)
            if client:
                return client, None
            if not retryable:
                return None, err

        return None, {
            "success": False,
            "error": (
                "Could not reach OBS's WebSocket server in time. Make sure"
                " OBS Studio is installed, its WebSocket server is enabled"
                " (Tools > WebSocket Server Settings), and the port"
                f" ({port}) matches skills.tools_obs.port -- then try"
                " again."
            ),
        }

    def _get_conn_settings(self) -> Tuple[str, int, str]:
        host = self._resolve("host", "OBS_WS_HOST", self.DEFAULT_HOST)
        port = int(self._resolve("port", "OBS_WS_PORT", self.DEFAULT_PORT))
        password = self._resolve("password", "OBS_WS_PASSWORD", "")
        return host, port, password

    def _current_scene_name(self, client) -> Optional[str]:
        try:
            resp = client.get_scene_list()
            return getattr(resp, "current_program_scene_name", None)
        except Exception:
            return None

    def _remember_last_recording(self, output_path: str) -> None:
        """Best-effort -- lets tools/autoedit.py default to "the last
        recording" without the user repeating the file path. Never allowed
        to fail the stop_recording action itself."""
        try:
            self.LAST_RECORDING_PATH.parent.mkdir(parents=True, exist_ok=True)
            self.LAST_RECORDING_PATH.write_text(output_path.strip())
        except Exception as e:
            self.logger.warning(f"TOOLS_OBS: could not record last recording path: {e}")

    # ---------------------------------------------
    # MAIN ENTRY POINT
    # ---------------------------------------------

    async def run(
        self,
        action: Annotated[
            str,
            "Action: start_recording / stop_recording / pause_recording /"
            " resume_recording / recording_status / open_app",
        ],
        scene_name: Annotated[
            Optional[str],
            "Only for 'start_recording' -- OBS scene to switch to first."
            " Optional; overrides skills.tools_obs.scene_name for this call"
            " only. Leave unset to just record whatever scene is currently"
            " active in OBS.",
        ] = None,
    ) -> Dict[str, Any]:
        """Main entry point -- routes to the correct action. See
        matcher_info for full examples of natural-language phrasing.
        """
        if action == "open_app":
            launched = self._launch_obs_app()
            return (
                {"success": True, "action": "open_app", "message": "Launched OBS Studio."}
                if launched
                else {
                    "success": False,
                    "error": (
                        "Could not launch OBS Studio -- it doesn't appear"
                        " to be installed on this machine (tried the 'obs'"
                        " binary, Flatpak, and Snap)."
                    ),
                }
            )

        if not OBSWS_AVAILABLE:
            return {
                "success": False,
                "error": (
                    "obsws-python is not installed in the user-skills venv."
                    " Make sure 'obsws-python' is listed in"
                    " my_skills/requirements.txt and restart Orakle -- it"
                    " auto-installs user-skill dependencies into"
                    " my_skills/.venv on startup."
                ),
            }

        host, port, password = self._get_conn_settings()

        if action == "start_recording":
            auto_launch = self.config_manager.get(
                "skills.tools_obs.auto_launch_app", True
            )
            delay = self.config_manager.get(
                "skills.tools_obs.start_delay_seconds", self.DEFAULT_START_DELAY
            )
            client, err = self._ensure_reachable(
                host, port, password, launch_if_missing=auto_launch, max_wait=30
            )
            if err:
                return err

            resolved_scene = scene_name or self.config_manager.get(
                "skills.tools_obs.scene_name"
            )
            if resolved_scene:
                try:
                    client.set_current_program_scene(resolved_scene)
                except Exception as e:
                    scenes: List[str] = []
                    try:
                        resp = client.get_scene_list()
                        scenes = [
                            s.get("sceneName", s.get("scene_name", "?"))
                            for s in getattr(resp, "scenes", []) or []
                        ]
                    except Exception:
                        pass
                    self._disconnect(client)
                    return {
                        "success": False,
                        "error": f"Could not switch to scene '{resolved_scene}': {e}",
                        "available_scenes": scenes,
                    }

            try:
                status = client.get_record_status()
                already_recording = bool(getattr(status, "output_active", False))
            except Exception:
                already_recording = False

            if already_recording:
                scene = self._current_scene_name(client)
                self._disconnect(client)
                return {
                    "success": True,
                    "action": "start_recording",
                    "already_recording": True,
                    "message": "Already recording -- nothing to do.",
                    "scene": scene,
                }

            self.logger.info(f"TOOLS_OBS: waiting {delay}s before starting recording")
            time.sleep(max(0, float(delay)))

            try:
                client.start_record()
            except (OBSSDKRequestError, Exception) as e:
                self._disconnect(client)
                return {
                    "success": False,
                    "error": f"OBS refused to start recording: {e}",
                }

            scene = self._current_scene_name(client)
            self._disconnect(client)
            return {
                "success": True,
                "action": "start_recording",
                "message": (
                    f"Started recording (after a {delay}s delay so you"
                    " could get ready)."
                ),
                "scene": scene,
                "delay_seconds": delay,
            }

        elif action == "stop_recording":
            client, err = self._ensure_reachable(
                host, port, password, launch_if_missing=False, max_wait=6
            )
            if err:
                if err.get("error") == "connection_failed":
                    return {
                        "success": False,
                        "error": (
                            "OBS isn't running (or its WebSocket server"
                            " isn't reachable) -- there's nothing to stop."
                        ),
                    }
                return err

            try:
                status = client.get_record_status()
                active = bool(getattr(status, "output_active", False))
            except Exception as e:
                self._disconnect(client)
                return {
                    "success": False,
                    "error": "Could not check OBS's recording status.",
                    "details": str(e),
                }

            if not active:
                self._disconnect(client)
                return {
                    "success": True,
                    "action": "stop_recording",
                    "was_recording": False,
                    "message": "Nothing was being recorded.",
                }

            try:
                result = client.stop_record()
            except Exception as e:
                self._disconnect(client)
                return {
                    "success": False,
                    "error": "Unexpected error stopping the recording.",
                    "details": str(e),
                }

            output_path = getattr(result, "output_path", None)
            if output_path:
                self._remember_last_recording(output_path)
            self._disconnect(client)
            return {
                "success": True,
                "action": "stop_recording",
                "message": (
                    f"Recording stopped, saved to {output_path}."
                    if output_path
                    else "Recording stopped."
                ),
                "output_path": output_path,
            }

        elif action in ("pause_recording", "resume_recording"):
            client, err = self._ensure_reachable(
                host, port, password, launch_if_missing=False, max_wait=6
            )
            if err:
                if err.get("error") == "connection_failed":
                    return {
                        "success": False,
                        "error": "OBS isn't running -- there's nothing to pause/resume.",
                    }
                return err
            try:
                if action == "pause_recording":
                    client.pause_record()
                else:
                    client.resume_record()
            except Exception as e:
                self._disconnect(client)
                return {
                    "success": False,
                    "error": f"OBS refused to {action.split('_')[0]} the recording: {e}",
                }
            self._disconnect(client)
            return {"success": True, "action": action}

        elif action == "recording_status":
            client, err = self._ensure_reachable(
                host, port, password, launch_if_missing=False, max_wait=6
            )
            if err:
                if err.get("error") == "connection_failed":
                    return {
                        "success": True,
                        "action": "recording_status",
                        "is_recording": False,
                        "message": "OBS isn't running.",
                    }
                return err
            try:
                status = client.get_record_status()
            except Exception as e:
                self._disconnect(client)
                return {
                    "success": False,
                    "error": "Could not get OBS's recording status.",
                    "details": str(e),
                }
            scene = self._current_scene_name(client)
            self._disconnect(client)
            return {
                "success": True,
                "action": "recording_status",
                "is_recording": bool(getattr(status, "output_active", False)),
                "is_paused": bool(getattr(status, "output_paused", False)),
                "duration_ms": getattr(status, "output_duration", None),
                "scene": scene,
            }

        return {"success": False, "error": f"Unknown action '{action}'."}
