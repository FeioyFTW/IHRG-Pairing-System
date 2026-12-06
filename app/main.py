import json
import logging
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from app.engine.tiebreaks import Player, RoundRecord, BoardResult, Color, TiebreakEngine
from app.engine.dutch_swiss import DutchSwissPairingEngine

app = FastAPI(title="IHRG Team Swiss Tournament Engine")

APP_NAME = "IHRG Swiss Manager"
APP_ID = "ihrg-swiss-manager"
log = logging.getLogger(APP_ID)


# --- Where saved data lives ---
# Docker / development: next to this file, as before.
# Desktop app (PyInstaller build, or desktop/launcher.py with IHRG_DESKTOP=1): a per-user folder,
#   Windows %APPDATA%\IHRG Swiss Manager, macOS ~/Library/Application Support/IHRG Swiss Manager.
# IHRG_DATA_DIR overrides both.

def _user_data_dir() -> Path:
    """Per-user folder for the desktop app's data: a fixed, small set of files."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_NAME


def _user_local_dir() -> Path:
    """Per-user, per-computer folder for the desktop app's browser profile and lock file
    (Windows %LOCALAPPDATA%, which isn't copied between computers like %APPDATA%)."""
    override = os.environ.get("IHRG_LOCAL_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_NAME
    return _user_data_dir()


def _is_desktop_build() -> bool:
    return bool(getattr(sys, "frozen", False)) or os.environ.get("IHRG_DESKTOP") == "1"


def _data_dir() -> Path:
    override = os.environ.get("IHRG_DATA_DIR")
    if override:
        return Path(override)
    return _user_data_dir() if _is_desktop_build() else Path(__file__).parent


DATA_DIR = _data_dir()
DATA_DIR.mkdir(parents=True, exist_ok=True)

STATE_FILE = DATA_DIR / "tournament_state.json"

# Server copy of the tournament file used by the app/pages/ frontend (see /state/tournament).
# Kept apart from STATE_FILE, which belongs to the original index.html and has another shape.
TOURNAMENT_FILE = DATA_DIR / "saved_tournament.json"
TOURNAMENT_FORMAT = "ihrg-swiss-tournament"
TOURNAMENT_FORMAT_VERSION = 1


class BoardResultInput(BaseModel):
    board_num: int
    legs_won: int
    legs_lost: int
    raw_score: float = 0.0
    opponent_raw_score: float = 0.0


class RoundRecordInput(BaseModel):
    round_num: int
    opponent_id: Optional[str]
    outcome: str  # "WIN", "LOSS", "BYE"
    score_earned: float
    color: str
    is_forfeit: bool = False
    boards: List[BoardResultInput] = Field(default_factory=list)
    custom_data: Dict[str, Any] = Field(default_factory=dict)


class PlayerInput(BaseModel):
    id: str
    name: str
    rating: int = 1500
    title: str = ""
    tpn: int
    history: List[RoundRecordInput] = Field(default_factory=list)
    # Manual corrections from the Standings page (see Player in app/engine/tiebreaks.py).
    score_adjustment: float = 0.0
    tiebreak_adjustments: List[Any] = Field(default_factory=list)


class PairingsRequest(BaseModel):
    players: List[PlayerInput]
    tiebreak_configs: List[Dict[str, Any]] = Field(default_factory=list)
    is_last_round: bool = False


class StandingsRequest(BaseModel):
    players: List[PlayerInput]
    tiebreak_configs: List[Dict[str, Any]]


def _build_player(p: PlayerInput) -> Player:
    history_records = [
        RoundRecord(
            round_num=r.round_num,
            opponent_id=r.opponent_id,
            outcome=r.outcome,
            score_earned=r.score_earned,
            color=Color(r.color),
            is_forfeit=r.is_forfeit,
            boards=[BoardResult(**b.model_dump()) for b in r.boards],
            custom_data=dict(r.custom_data)
        ) for r in p.history
    ]
    return Player(id=p.id, name=p.name, rating=p.rating, title=p.title, tpn=p.tpn, history=history_records,
                  score_adjustment=p.score_adjustment,
                  tiebreak_adjustments=[_clean_adjustment(a) for a in p.tiebreak_adjustments])


def _as_number(v: Any) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def _clean_adjustment(a: Any) -> Any:
    """One tiebreak adjustment: a number, a list of numbers (per board), or None."""
    if isinstance(a, list):
        return [_as_number(v) or 0.0 for v in a]
    return _as_number(a)


def _max_allowed_rounds(num_players: int) -> int:
    if num_players < 2:
        return 0
    # Even N: N - 1 rounds for full round-robin without repeats.
    # Odd N: N rounds (each team plays N - 1 matches and sits out 1 BYE).
    return num_players - 1 if num_players % 2 == 0 else num_players


@app.get("/", include_in_schema=False)
def serve_landing_page():
    # The landing page is the Home page of the app/pages/ frontend.
    return RedirectResponse(url="/home", status_code=307)


# --- Frontend pages (app/pages/*.html) ---
PAGES_DIR = Path(__file__).parent / "pages"

@app.get("/home", include_in_schema=False)
def serve_home_page():
    return FileResponse(PAGES_DIR / "home.html")

@app.get("/setup", include_in_schema=False)
def serve_setup_page():
    return FileResponse(PAGES_DIR / "setup.html")

# Shared script for the tournament .json file (save, load, server copy), used by several pages.
@app.get("/tournament-file.js", include_in_schema=False)
def serve_tournament_file_script():
    return FileResponse(PAGES_DIR / "tournament-file.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})

# Desktop app only: tells the local server which pages are open (see /desktop/heartbeat).
@app.get("/desktop.js", include_in_schema=False)
def serve_desktop_script():
    return FileResponse(PAGES_DIR / "desktop.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})

@app.get("/pairing", include_in_schema=False)
def serve_pairing_page():
    return FileResponse(PAGES_DIR / "pairing.html")

@app.get("/results", include_in_schema=False)
def serve_results_page():
    return FileResponse(PAGES_DIR / "results.html")

# GET /standings serves the page; POST /standings (below) remains the standings API.
@app.get("/standings", include_in_schema=False)
def serve_standings_page():
    return FileResponse(PAGES_DIR / "standings.html")

def _read_json_file(path: Path) -> Optional[Any]:
    """The parsed contents of a saved JSON file, or None if it is missing or unreadable."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_json_file(path: Path, payload: Any) -> None:
    """Write JSON in one step: a temporary file first, then a rename over the old file, so a
    crash part-way through never leaves a half-written save."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


@app.get("/state")
def load_saved_state():
    data = _read_json_file(STATE_FILE)
    return data if data is not None else {"has_state": False}


@app.post("/state")
def save_tournament_state(payload: Dict[str, Any]):
    _write_json_file(STATE_FILE, payload)
    return {"status": "saved"}


@app.delete("/state")
def clear_tournament_state():
    if STATE_FILE.exists():
        STATE_FILE.unlink()
    return {"status": "cleared"}


# --- /state/tournament: the tournament file of the app/pages/ frontend ---
# The pages keep the whole tournament in one object (browser storage). They save it, wrapped as
#   {"format": "ihrg-swiss-tournament", "formatVersion": 1, "savedAt": ..., "reason": ...,
#    "tournament": {...}}
# to a .json file the organiser chooses, and POST the same object here as a server copy.

def _check_tournament_file(payload: Any) -> Dict[str, Any]:
    """Raise HTTP 400 unless payload is a tournament file this version can read."""
    if not isinstance(payload, dict) or payload.get("format") != TOURNAMENT_FORMAT:
        raise HTTPException(status_code=400, detail="Not an IHRG Swiss Manager tournament file.")
    version = payload.get("formatVersion")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise HTTPException(status_code=400, detail="The tournament file has no valid formatVersion.")
    if version > TOURNAMENT_FORMAT_VERSION:
        raise HTTPException(status_code=400, detail="The tournament file was saved by a newer version of the app.")
    tournament = payload.get("tournament")
    if not isinstance(tournament, dict):
        raise HTTPException(status_code=400, detail="The tournament file has no tournament in it.")
    if not isinstance(tournament.get("rounds", []), list):
        raise HTTPException(status_code=400, detail="The tournament file's rounds are damaged.")
    return payload


@app.get("/state/tournament")
def load_saved_tournament():
    """The last tournament file saved here, as {"has_state": true, "file": {...}}."""
    data = _read_json_file(TOURNAMENT_FILE)
    if not isinstance(data, dict) or data.get("format") != TOURNAMENT_FORMAT:
        return {"has_state": False}
    return {"has_state": True, "file": data}


@app.post("/state/tournament")
def save_tournament_file(payload: Dict[str, Any]):
    """Store the tournament file exactly as sent (after checking its format)."""
    _write_json_file(TOURNAMENT_FILE, _check_tournament_file(payload))
    rounds = payload["tournament"].get("rounds", [])
    return {
        "status": "saved",
        "serverTime": datetime.now(timezone.utc).isoformat(),
        "rounds": len(rounds),
        "committedRounds": sum(1 for r in rounds if isinstance(r, dict) and r.get("committed")),
    }


@app.delete("/state/tournament")
def clear_saved_tournament():
    if TOURNAMENT_FILE.exists():
        TOURNAMENT_FILE.unlink()
    return {"status": "cleared"}


@app.post("/pair")
def generate_pairings(payload: PairingsRequest):
    engine_players = [_build_player(p) for p in payload.players]
    n = len(engine_players)
    max_rounds = _max_allowed_rounds(n)
    rounds_played = max((len(p.history) for p in engine_players), default=0)

    if rounds_played >= max_rounds:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum non-repeat rounds ({max_rounds}) reached for {n} participating halls."
        )

    pairings, bye_player = DutchSwissPairingEngine.generate_pairings(
        engine_players,
        tiebreak_configs=payload.tiebreak_configs,
        is_last_round=payload.is_last_round
    )
    output_pairings = []
    for table_num, match in enumerate(pairings, 1):
        w, b = match["white"], match["black"]
        output_pairings.append({
            "board": table_num,
            "white": {"id": w.id, "name": w.name, "score": w.total_score, "bw": w.total_board_wins},
            "black": {"id": b.id, "name": b.name, "score": b.total_score, "bw": b.total_board_wins}
        })
    return {
        "pairings": output_pairings,
        "bye": {"id": bye_player.id, "name": bye_player.name} if bye_player else None
    }


@app.post("/standings")
def calculate_standings(payload: StandingsRequest):
    all_players_map = {p.id: _build_player(p) for p in payload.players}
    sorted_players = sorted(
        all_players_map.values(),
        key=lambda p: (
            p.total_score,
            *TiebreakEngine.calculate_sort_key(p, all_players_map, payload.tiebreak_configs),
            -p.tpn
        ),
        reverse=True
    )
    standings = []
    for rank, p in enumerate(sorted_players, 1):
        tb_values = TiebreakEngine.calculate_player_tiebreaks(p, all_players_map, payload.tiebreak_configs)
        standings.append({
            "rank": rank,
            "id": p.id,
            "name": p.name,
            "tpn": p.tpn,
            "score": p.total_score,
            "tiebreaks": tb_values
        })
    return standings


# =====================================================================================
# Desktop app (PyInstaller build): see desktop/launcher.py, which calls run_desktop().
# Docker and `uvicorn app.main:app` never call run_desktop(); there the /desktop/* routes
# answer {"desktop": false} and the pages stop asking.
# =====================================================================================

DESKTOP_DEFAULT_PORT = 8765
DESKTOP_SETTINGS_FILE = DATA_DIR / "desktop-settings.json"
DESKTOP_LOG_FILE = DATA_DIR / "desktop.log"
BUNDLE_MARKER = "ihrg-swiss-manager.marker"     # shipped inside the .exe, marks its unpack folders


class _DesktopSession:
    """Which app pages are open. The server stops once none are (the window was closed)."""

    HEARTBEAT_TIMEOUT = 150.0   # a page that hasn't checked in for this long is gone
                                # (Chrome slows timers in minimised windows to about once a minute)
    CLOSE_GRACE = 8.0           # after the last page closes, wait this long for the next one
                                # (moving between pages closes one page and opens another)
    STARTUP_GRACE = 120.0       # time allowed for the first page to open

    def __init__(self):
        self.enabled = False
        self.lock = threading.Lock()
        self.clients: Dict[str, float] = {}
        self.ever_connected = False
        self.started = time.monotonic()
        self.empty_since: Optional[float] = None

    def heartbeat(self, client_id: str) -> None:
        with self.lock:
            self.clients[client_id or "page"] = time.monotonic()
            self.ever_connected = True
            self.empty_since = None

    def closing(self, client_id: str) -> None:
        with self.lock:
            self.clients.pop(client_id or "page", None)
            if not self.clients and self.empty_since is None:
                self.empty_since = time.monotonic()

    def woke_from_sleep(self) -> None:
        """The computer slept: no page could check in meanwhile, so don't count that time."""
        with self.lock:
            now = time.monotonic()
            self.clients = {c: now for c in self.clients}
            self.started = now
            if self.empty_since is not None:
                self.empty_since = now

    def should_stop(self) -> Optional[str]:
        """A reason to stop the server now, or None."""
        with self.lock:
            now = time.monotonic()
            self.clients = {c: t for c, t in self.clients.items() if now - t < self.HEARTBEAT_TIMEOUT}
            if self.clients:
                self.empty_since = None
                return None
            if not self.ever_connected:
                return "no window opened" if now - self.started > self.STARTUP_GRACE else None
            if self.empty_since is None:
                self.empty_since = now
            return "all windows closed" if now - self.empty_since >= self.CLOSE_GRACE else None


_session = _DesktopSession()


async def _client_id(request: Request) -> str:
    try:
        data = json.loads((await request.body()) or b"{}")
        return str(data.get("client") or "")[:100] if isinstance(data, dict) else ""
    except Exception:
        return ""


@app.get("/desktop/info", include_in_schema=False)
def desktop_info():
    return {"app": APP_ID, "desktop": _session.enabled}


@app.post("/desktop/heartbeat", include_in_schema=False)
async def desktop_heartbeat(request: Request):
    if _session.enabled:
        _session.heartbeat(await _client_id(request))
    return {"desktop": _session.enabled}


@app.post("/desktop/closing", include_in_schema=False)
async def desktop_closing(request: Request):
    if _session.enabled:
        _session.closing(await _client_id(request))
    return {"desktop": _session.enabled}


# ----- desktop helpers -----

def _setup_desktop_logging(rotate: bool = True) -> None:
    """Log to one small file in the data folder: at most 2 x 256 KB (desktop.log, desktop.log.1).
    Only the running copy rotates it; a second copy that just hands over appends a line."""
    from logging.handlers import RotatingFileHandler
    # A windowed .exe has no console: give libraries somewhere harmless to print to.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if rotate:
        handler = RotatingFileHandler(DESKTOP_LOG_FILE, maxBytes=256 * 1024, backupCount=1, encoding="utf-8")
    else:
        handler = logging.FileHandler(DESKTOP_LOG_FILE, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)


def _read_settings() -> Dict[str, Any]:
    data = _read_json_file(DESKTOP_SETTINGS_FILE)
    return data if isinstance(data, dict) else {}


def _clean_desktop_folders() -> None:
    """Keep the data folders from growing: remove half-written saves left by a crash, and
    unpack folders that earlier runs of the one-file .exe left behind when they were killed
    (a normal exit removes its own)."""
    import tempfile
    for tmp in DATA_DIR.glob("*.tmp"):
        try:
            tmp.unlink()
        except OSError:
            pass
    current = getattr(sys, "_MEIPASS", None)
    parent = Path(current).parent if current else Path(tempfile.gettempdir())
    for folder in parent.glob("_MEI*"):
        try:
            if current and folder.resolve() == Path(current).resolve():
                continue
            if not (folder / BUNDLE_MARKER).exists():      # only this app's folders, never other programs'
                continue
            if time.time() - folder.stat().st_mtime < 120:
                continue                                    # may be another copy that is just starting
            # Windows won't rename a folder whose files are in use, so this also skips a copy
            # that is still running.
            doomed = folder.with_name(folder.name + "-old") if not folder.name.endswith("-old") else folder
            if doomed != folder:
                folder.rename(doomed)
            _remove_folder_marker_last(doomed)
            log.info("Removed an old unpack folder: %s", folder.name)
        except OSError:
            continue


def _remove_folder_marker_last(folder: Path) -> None:
    """Delete the folder, leaving the marker until last so a part-deleted folder is still
    recognised (and finished off) next time."""
    import shutil
    for child in folder.iterdir():
        if child.name == BUNDLE_MARKER:
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child, ignore_errors=True)
        else:
            try:
                child.unlink()
            except OSError:
                pass
    if [c.name for c in folder.iterdir()] in ([], [BUNDLE_MARKER]):
        (folder / BUNDLE_MARKER).unlink(missing_ok=True)
        folder.rmdir()


class _InstanceLock:
    """Only one copy of the desktop app runs at a time (the OS frees the lock if it crashes)."""

    def __init__(self, path: Path):
        self.path = path
        self.handle = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+")
        try:
            if sys.platform == "win32":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self.handle = handle
        return True

    def release(self) -> None:
        if not self.handle:
            return
        try:
            if sys.platform == "win32":
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        self.handle.close()
        self.handle = None


def _bind_port(preferred: List[Optional[int]]):
    """A listening socket on 127.0.0.1, on the first free port of `preferred`, else on any free
    port the system offers. Returns (socket, port)."""
    import socket
    tried = []
    for port in [p for p in preferred if isinstance(p, int) and 0 < p < 65536] + [0]:
        if port in tried:
            continue
        tried.append(port)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if sys.platform == "win32":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("127.0.0.1", port))
            sock.set_inheritable(False)
            return sock, sock.getsockname()[1]
        except OSError:
            sock.close()
            log.info("Port %s is in use, trying another", port or "(any)")
    raise RuntimeError("No free network port on this computer.")


def _is_our_server(port: int) -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/desktop/info", timeout=2) as res:
            return json.loads(res.read()).get("app") == APP_ID
    except Exception:
        return False


def _find_browser() -> Optional[str]:
    """Chrome or Edge (needed for the .json save file). Windows: Edge first (always installed),
    then Chrome. macOS: Chrome first, then Edge."""
    candidates: List[Path] = []
    if sys.platform == "win32":
        bases = [os.environ.get(v) for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        bases = [Path(b) for b in bases if b]
        candidates += [b / "Microsoft" / "Edge" / "Application" / "msedge.exe" for b in bases]
        candidates += [b / "Google" / "Chrome" / "Application" / "chrome.exe" for b in bases]
    elif sys.platform == "darwin":
        roots = [Path("/Applications"), Path.home() / "Applications"]
        candidates += [r / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome" for r in roots]
        candidates += [r / "Microsoft Edge.app" / "Contents" / "MacOS" / "Microsoft Edge" for r in roots]
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def _clean_browser_profile(profile: Path) -> None:
    """Empty the app window's caches before it starts, so its profile stays a few MB.
    The tournament kept in the browser (Local Storage, IndexedDB) is not touched."""
    import shutil
    caches = ["Cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache",
              "Service Worker/CacheStorage", "Service Worker/ScriptCache"]
    top = ["ShaderCache", "GrShaderCache", "GraphiteDawnCache", "Crashpad/reports", "BrowserMetrics"]
    for rel in [f"Default/{c}" for c in caches] + top:
        target = profile / rel
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)


def _open_window(url: str, profile: Path):
    """Open the app in its own Chrome/Edge window (no address bar) with the app's own profile.
    Returns the browser process, or None if the default browser was used instead."""
    import subprocess
    import webbrowser
    exe = _find_browser()
    if not exe:
        log.warning("Chrome/Edge not found: opening the default browser (no .json save file there)")
        webbrowser.open(url)
        return None
    args = [exe, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run",
            "--no-default-browser-check", "--disable-component-update",
            f"--disk-cache-size={32 * 1024 * 1024}", "--window-size=1280,860"]
    kwargs: Dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
                              "stderr": subprocess.DEVNULL, "close_fds": True}
    log.info("Opening %s", Path(exe).name)
    return subprocess.Popen(args, **kwargs)


def _stop_process(proc) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _show_message(text: str) -> None:
    """A plain dialog, since the desktop app has no console."""
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x30)   # MB_ICONWARNING
        elif sys.platform == "darwin":
            import subprocess
            script = f"display alert {json.dumps(APP_NAME)} message {json.dumps(text)}"
            subprocess.run(["osascript", "-e", script], timeout=300)
    except Exception:
        log.exception("Couldn't show a message")


def run_desktop() -> None:
    """Run the app as a desktop program.

    1. One copy at a time: a second launch just opens another window of the running app.
    2. Serve on 127.0.0.1, on the same port as last time if it is free.
    3. Open the app in its own Chrome/Edge window.
    4. Stop when that window is closed: the browser process ends, or (macOS, where Chrome keeps
       running with no windows, or the default browser) the pages stop checking in. Then close
       the browser process this app started, free the lock and exit.
    """
    import uvicorn

    local_dir = _user_local_dir()
    profile = local_dir / "browser-profile"
    lock = _InstanceLock(local_dir / "instance.lock")
    first_copy = lock.acquire()
    _setup_desktop_logging(rotate=first_copy)
    settings = _read_settings()

    if not first_copy:
        port = settings.get("port")
        if isinstance(port, int) and _is_our_server(port):
            log.info("Already running on port %s: opening another window", port)
            _open_window(f"http://127.0.0.1:{port}/home", profile)
        else:
            _show_message(f"{APP_NAME} is already starting or closing. Wait a few seconds and open it again.")
        return

    proc_box: Dict[str, Any] = {"proc": None}
    try:
        _clean_desktop_folders()
        _clean_browser_profile(profile)
        # Keep the port that was used last, so the browser finds its stored tournament again
        # (it keeps it per address, port included). If that port is taken, the next few in a
        # fixed order, then any free one; whichever is used becomes the port for next time, since
        # the newest work is stored under it.
        fallbacks = list(range(DESKTOP_DEFAULT_PORT, DESKTOP_DEFAULT_PORT + 10))
        sock, port = _bind_port([settings.get("port")] + fallbacks)
        if settings.get("port") != port:
            settings["port"] = port
            _write_json_file(DESKTOP_SETTINGS_FILE, settings)
        url = f"http://127.0.0.1:{port}/home"
        log.info("Starting on %s (data: %s)", url, DATA_DIR)

        _session.enabled = True
        server = uvicorn.Server(uvicorn.Config(app, loop="asyncio", http="h11", ws="none",
                                               log_config=None, access_log=False,
                                               timeout_graceful_shutdown=5))

        def stop(reason: str) -> None:
            if not server.should_exit:
                log.info("Stopping: %s", reason)
                server.should_exit = True

        def open_when_ready() -> None:
            deadline = time.monotonic() + 30
            while not server.started and not server.should_exit and time.monotonic() < deadline:
                time.sleep(0.1)
            if not server.started:
                return
            if os.environ.get("IHRG_NO_BROWSER") == "1":      # for testing: open the page yourself
                log.info("IHRG_NO_BROWSER=1: not opening a window; open %s", url)
                return
            try:
                proc = _open_window(url, profile)
            except Exception:
                log.exception("Couldn't open the browser")
                proc = None
            proc_box["proc"] = proc
            if proc is None:
                return
            launched = time.monotonic()
            proc.wait()
            if time.monotonic() - launched < 5:
                # Handed the window to a browser already running with this profile (e.g. left
                # over from a crash): its process isn't ours to watch, so rely on the pages.
                log.info("Browser handed off to a running copy; watching the pages instead")
                return
            stop("browser window closed")

        def watch_pages() -> None:
            last_wall = time.time()
            while not server.should_exit:
                time.sleep(2)
                now_wall = time.time()
                if now_wall - last_wall > 30:
                    _session.woke_from_sleep()
                last_wall = now_wall
                reason = _session.should_stop()
                if reason:
                    stop(reason)

        threading.Thread(target=open_when_ready, name="open-window", daemon=True).start()
        threading.Thread(target=watch_pages, name="watch-pages", daemon=True).start()
        server.run(sockets=[sock])
    except Exception as exc:
        log.exception("The app stopped with an error")
        _show_message(f"{APP_NAME} couldn't run: {exc}\n\nDetails are in {DESKTOP_LOG_FILE}")
    finally:
        _session.enabled = False
        _stop_process(proc_box["proc"])
        lock.release()
        log.info("Closed")
        logging.shutdown()
