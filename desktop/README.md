# IHRG Swiss Manager: desktop app

The same app as the Docker version, packed with PyInstaller into something organisers can
double-click: no Docker, no Python, no terminal.

| | Windows | macOS |
|---|---|---|
| Build output | `desktop\dist\IHRG Swiss Manager.exe` (one file, about 16 MB) | `desktop/dist/IHRG Swiss Manager.app` |
| Build on | Windows | a Mac (an Apple-silicon Mac builds for Apple silicon, an Intel Mac for Intel) |
| Window | Microsoft Edge (always installed), else Chrome | Google Chrome, else Edge |

The app opens in its own browser window (no address bar or tabs). It needs Chrome or Edge: the
`.json` save file uses a browser feature only those have. Without either, it opens in the default
browser, and everything works except choosing a save file.

## Building

Windows (Python 3.10 to 3.12 from python.org):

```powershell
powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
```

The script looks for Python 3.12, 3.11 or 3.10 through the `py` launcher, then `python` on PATH,
and skips the Microsoft Store `python` shortcut. If it can't find one, it says what it checked.
To use a particular Python: add `-Python "C:\path\to\python.exe"`. A build environment left
half-made by an earlier failed run is removed and made again.

macOS (Python 3.10 to 3.12, `python3` on PATH):

```sh
sh desktop/build-mac.sh
```

The scripts create a build environment (`desktop/.venv` or `desktop/.venv-mac`), install
`requirements-desktop.txt` and run PyInstaller with `ihrg-swiss-manager.spec`. `build/` and
`dist/` are build output and are not committed.

The app icon is the two-rectangle logo from the pages' header: `icon.ico` (Windows, 16 to 256 px)
and `icon.icns` (macOS), drawn by `make_icon.py` from the same shapes and colour (`#2F4A6D`).
The 16 px size keeps its outline at least 1.25 px wide so it stays visible. If the logo changes,
redraw them (needs Pillow: `python -m pip install pillow`, then `python desktop/make_icon.py`) and
rebuild. Windows Explorer may keep showing an old icon for a while (icon cache); renaming or
moving the `.exe` shows the new one.

To try the desktop mode without building: `python desktop/launcher.py` from the repository root,
with the packages in `requirements-desktop.txt` installed.

## Handing it to organisers

- **Windows:** send the `.exe`. It isn't code-signed, so the first run shows "Windows protected
  your PC": click *More info*, then *Run anyway*. Some antivirus programs are wary of unsigned
  one-file programs; a code-signing certificate fixes both.
- **macOS:** zip the `.app` (right-click, Compress) and send the zip. It isn't signed or
  notarised, so the first time: right-click the app, choose *Open*, then *Open* again (on recent
  macOS: try to open it once, then System Settings, Privacy & Security, *Open Anyway*).

## Where things are kept

| What | Windows | macOS |
|---|---|---|
| Server copy of the tournament, settings (port), log | `%APPDATA%\IHRG Swiss Manager` | `~/Library/Application Support/IHRG Swiss Manager` |
| The app window's browser profile (the tournament in progress, the chosen save file) | `%LOCALAPPDATA%\IHRG Swiss Manager\browser-profile` | same folder as above, `browser-profile` |
| The organiser's `.json` save file | wherever they chose | wherever they chose |

Nothing keeps growing:

- The data folder holds one copy of the tournament (overwritten on each save), a small settings
  file and a log capped at 2 x 256 KB. Half-written files from a crash are removed at the next start.
- The browser profile's caches are emptied at every start, and its disk cache is capped at 32 MB.
- The Windows `.exe` unpacks itself to `%TEMP%\_MEI…` while it runs and removes that folder when it
  closes. If it was killed instead (Task Manager, power cut), the next start removes the leftover
  folder (only ones marked as this app's, and not in use).

Uninstalling: delete the `.exe` / `.app` and the folders above.

## Port

The app serves itself on `127.0.0.1` only (not reachable from other computers), port 8765. The
browser keeps the tournament in progress per address, port included, so the app keeps using the
same port. If 8765 is taken by another program, it tries 8766 to 8774, then any free port, and
then keeps that port for next time. After a port change, the new address starts with empty
browser storage: Home offers the server copy ("Resume it"), and the save file has to be chosen
again in Setup.

## Opening and closing

- Opening it again while it runs just opens another window of the same app (only one copy runs).
- Closing the last app window stops the app. Windows and Chrome on Mac: the browser process the
  app started ends, and the app stops right away. As a backup, every page checks in with the app
  every 15 seconds: a page that is closed says so, and the app stops 8 seconds after the last one
  goes (moving between pages doesn't count). A page that stops checking in, for example because
  the browser crashed, is dropped after 150 seconds.
- On a Mac, Chrome keeps running after its last window closes; the app then closes the Chrome it
  started itself. Cmd+Q in that Chrome also stops the app.
- If the app stops while a window is still open (it crashed, or was ended in Task Manager), the
  page says so after about 30 seconds. Open the app again: the tournament is still there.
- Sleep is fine: time asleep isn't counted against the pages.

The log (`desktop.log` in the data folder) records starts, stops and errors.

## Test switches (environment variables)

| Variable | Effect |
|---|---|
| `IHRG_NO_BROWSER=1` | Don't open a window; open the address in the log yourself |
| `IHRG_DATA_DIR` | Use this data folder instead |
| `IHRG_LOCAL_DIR` | Use this folder for the browser profile and the single-copy lock |
| `IHRG_DESKTOP=1` | Desktop data folder when running `app.main` from source (set by `launcher.py`) |
