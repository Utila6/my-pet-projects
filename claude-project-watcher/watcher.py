#!/usr/bin/env python3
"""
Claude Project Watcher
======================

Watches a folder on your computer. When a new file appears, it:
  1. checks the file is a type Claude Projects accepts and is under the size limit,
  2. records it so you're never notified about the same file twice,
  3. pops a desktop notification, and
  4. opens your Claude Project in the browser.

All that's left for you to do is drag-and-drop the file into the Project.

Why not fully automatic? claude.ai Projects have no official API for uploading
files, so a script can't add them for you. This tool removes everything *around*
the upload instead. See README.md for the details.

No third-party packages required -- this uses only the Python standard library.
Run it with:  python watcher.py
"""

import json
import os
import platform
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

# --- Locations -------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "config.json"
STATE_PATH = SCRIPT_DIR / ".watcher_state.json"   # remembers files already seen
LOG_PATH = SCRIPT_DIR / "watcher.log"

# --- Defaults (overridable in config.json) ---------------------------------

DEFAULTS = {
    # File types Claude Projects accepts. Add/remove as you like (no dot).
    "supported_extensions": [
        "pdf", "doc", "docx", "txt", "md", "rtf", "csv", "tsv",
        "html", "htm", "json", "xml", "xlsx", "pptx", "epub",
        "png", "jpg", "jpeg", "gif", "webp",
    ],
    # Claude Projects reject files larger than 30 MB.
    "max_size_mb": 30,
    # How often to check the folder, in seconds.
    "poll_seconds": 3,
    # A file must stop changing size for this long before we treat it as "done
    # copying" (avoids reacting to a half-written file).
    "settle_seconds": 4,
    # Watch sub-folders too?
    "recursive": False,
    # Open the Project page in the browser when new files arrive?
    "open_browser": True,
    # Show a desktop notification?
    "notify": True,
    # If several files arrive at once, don't open a new browser tab more often
    # than this (seconds).
    "browser_cooldown_seconds": 30,
}

PLACEHOLDERS = {"PASTE_YOUR_FOLDER_PATH_HERE", "PASTE_YOUR_CLAUDE_PROJECT_URL_HERE"}


# --- Small helpers ---------------------------------------------------------

def log(message: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}"
    print(line, flush=True)
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass  # logging is best-effort; never crash the watcher over it


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        sys.exit(f"Config file not found: {CONFIG_PATH}\n"
                 "Copy the provided config.json and fill it in.")
    try:
        user_cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.exit(f"config.json is not valid JSON: {exc}")

    cfg = {**DEFAULTS, **user_cfg}

    folder = str(cfg.get("watch_folder", "")).strip()
    project_url = str(cfg.get("project_url", "")).strip()

    if not folder or folder in PLACEHOLDERS:
        sys.exit('Please set "watch_folder" in config.json to the folder you want to watch.')
    if not project_url or project_url in PLACEHOLDERS:
        sys.exit('Please set "project_url" in config.json to your Claude Project URL '
                 '(open the Project in your browser and copy the address).')

    cfg["watch_folder"] = str(Path(folder).expanduser())
    if not Path(cfg["watch_folder"]).is_dir():
        sys.exit(f'watch_folder does not exist or is not a folder: {cfg["watch_folder"]}')

    cfg["supported_extensions"] = {e.lower().lstrip(".") for e in cfg["supported_extensions"]}
    return cfg


def load_state() -> set:
    if STATE_PATH.exists():
        try:
            return set(json.loads(STATE_PATH.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, ValueError):
            log("Warning: state file was unreadable; starting fresh.")
    return set()


def save_state(seen: set) -> None:
    try:
        STATE_PATH.write_text(json.dumps(sorted(seen)), encoding="utf-8")
    except OSError as exc:
        log(f"Warning: could not save state: {exc}")


def iter_files(folder: str, recursive: bool):
    root = Path(folder)
    walker = root.rglob("*") if recursive else root.glob("*")
    for path in walker:
        if path.is_file():
            yield path


def notify(title: str, message: str) -> None:
    """Best-effort desktop notification. Never raises."""
    system = platform.system()
    try:
        if system == "Windows":
            # Modern Windows toast via PowerShell + WinRT. No installs needed.
            ps = (
                '[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, '
                'ContentType=WindowsRuntime] > $null; '
                '[Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, '
                'ContentType=WindowsRuntime] > $null; '
                '[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, '
                'ContentType=WindowsRuntime] > $null; '
                '$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent('
                '[Windows.UI.Notifications.ToastTemplateType]::ToastText02); '
                '$n=$t.GetElementsByTagName("text"); '
                f'$n.Item(0).AppendChild($t.CreateTextNode({json.dumps(title)})) > $null; '
                f'$n.Item(1).AppendChild($t.CreateTextNode({json.dumps(message)})) > $null; '
                '$toast=[Windows.UI.Notifications.ToastNotification]::new($t); '
                '[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('
                '"Claude Project Watcher").Show($toast);'
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           check=False, capture_output=True, timeout=15)
        elif system == "Darwin":
            script = f'display notification {json.dumps(message)} with title {json.dumps(title)}'
            subprocess.run(["osascript", "-e", script],
                           check=False, capture_output=True, timeout=15)
        else:  # Linux and others
            subprocess.run(["notify-send", title, message],
                           check=False, capture_output=True, timeout=15)
    except Exception as exc:  # noqa: BLE001 - notifications must never crash us
        log(f"(notification unavailable: {exc})")


# --- Main watch loop -------------------------------------------------------

def main() -> None:
    cfg = load_config()
    seen = load_state()
    max_bytes = cfg["max_size_mb"] * 1024 * 1024
    pending = {}          # path -> last observed (size, mtime)
    stable_since = {}     # path -> timestamp when size last stopped changing
    last_browser_open = 0.0

    log("=" * 60)
    log(f"Watching: {cfg['watch_folder']}"
        + ("  (including sub-folders)" if cfg["recursive"] else ""))
    log(f"Project : {cfg['project_url']}")

    # Baseline: on the very first run, silently remember everything already in
    # the folder so we don't spam a notification for pre-existing files.
    if not STATE_PATH.exists():
        for path in iter_files(cfg["watch_folder"], cfg["recursive"]):
            seen.add(str(path))
        save_state(seen)
        log(f"First run: baselined {len(seen)} existing file(s) "
            "(these won't trigger notifications).")

    log("Ready. Drop a new file into the folder to test it. Press Ctrl+C to stop.")

    try:
        while True:
            now = time.time()
            new_ready = []

            current = {str(p): p for p in iter_files(cfg["watch_folder"], cfg["recursive"])}

            for key, path in current.items():
                if key in seen:
                    continue
                try:
                    st = path.stat()
                except OSError:
                    continue  # file vanished mid-scan
                sig = (st.st_size, int(st.st_mtime))
                if pending.get(key) != sig:
                    pending[key] = sig          # still changing -> keep waiting
                    stable_since[key] = now
                elif now - stable_since.get(key, now) >= cfg["settle_seconds"]:
                    new_ready.append(path)      # size held steady -> done copying

            # Forget pending entries for files that disappeared.
            for gone in set(pending) - set(current):
                pending.pop(gone, None)
                stable_since.pop(gone, None)

            accepted = []
            for path in new_ready:
                key = str(path)
                seen.add(key)
                pending.pop(key, None)
                stable_since.pop(key, None)

                ext = path.suffix.lower().lstrip(".")
                try:
                    size = path.stat().st_size
                except OSError:
                    continue

                if ext not in cfg["supported_extensions"]:
                    log(f"Skipped (unsupported type .{ext}): {path.name}")
                    continue
                if size > max_bytes:
                    log(f"Skipped (too big, {size / 1e6:.1f} MB > {cfg['max_size_mb']} MB): {path.name}")
                    continue

                accepted.append(path)
                log(f"NEW FILE: {path.name}  ({size / 1e6:.2f} MB)  -> ready for your Project")

            if accepted:
                save_state(seen)
                names = ", ".join(p.name for p in accepted[:3])
                if len(accepted) > 3:
                    names += f", +{len(accepted) - 3} more"
                if cfg["notify"]:
                    notify("Claude Project Watcher",
                           f"{len(accepted)} new file(s) ready to add: {names}")
                if cfg["open_browser"] and (now - last_browser_open >= cfg["browser_cooldown_seconds"]):
                    webbrowser.open(cfg["project_url"])
                    last_browser_open = now
                    log("Opened your Project in the browser. Drag the file(s) in to finish.")

            time.sleep(cfg["poll_seconds"])
    except KeyboardInterrupt:
        log("Stopped. Bye!")


if __name__ == "__main__":
    main()
