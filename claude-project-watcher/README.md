# Claude Project Watcher

Watches a folder on your computer. When a **new file** appears, it opens your
[Claude Project](https://claude.ai) in the browser and pops a desktop
notification — so the only thing left for you to do is **drag the file in**.

It runs on your own machine, needs **no extra Python packages**, and remembers
which files it has already seen (so you're never nagged twice, even after a
restart).

## Why isn't it fully automatic?

claude.ai Projects don't have an official API for uploading files — you can only
add them through the "+" button in the web app. So no script can put a file into
a Project for you. This tool automates everything *around* the upload (spotting
the file, checking it's a valid type and size, notifying you, and opening the
right page) and leaves you the one manual step that can't be automated: the
drag-and-drop. There's an open request asking Anthropic to add a real sync API —
if that ships, this tool can be upgraded to a true one-click sync.

## Setup (Windows)

1. **Install Python** (if you don't have it): download from
   <https://www.python.org/downloads/> and during install **tick "Add Python to
   PATH."**

2. **Edit `config.json`** — open it in Notepad and fill in the two required values:

   - `watch_folder` — the folder to watch. Use **double backslashes**, e.g.

     ```json
     "watch_folder": "C:\\Users\\YourName\\Downloads\\ClaudeInbox"
     ```

     A tip: make a dedicated folder (like `ClaudeInbox`) and drop files there
     when you want them added.

   - `project_url` — open your Project in the browser and copy the address. It
     looks like:

     ```json
     "project_url": "https://claude.ai/project/0198abc-your-project-id"
     ```

3. **Start it** — double-click **`run-watcher.bat`**. A window opens and stays
   open while it watches. (Or from a terminal: `python watcher.py`.)

4. **Test it** — drop any PDF or text file into your watched folder. Within a
   few seconds you should get a notification and the browser should open your
   Project. Drag the file into the Project's knowledge to finish.

To stop it, close the window or press **Ctrl+C**.

## Optional settings (in `config.json`)

| Setting | Default | What it does |
|---|---|---|
| `max_size_mb` | `30` | Skip files bigger than this (the Project limit). |
| `recursive` | `false` | Also watch sub-folders. |
| `open_browser` | `true` | Open the Project page when new files arrive. |
| `notify` | `true` | Show a desktop notification. |
| `poll_seconds` | `3` | How often to check the folder. |
| `settle_seconds` | `4` | Wait this long after a file stops changing before reacting (avoids half-copied files). |
| `browser_cooldown_seconds` | `30` | If many files arrive at once, open at most one tab per this many seconds. |
| `supported_extensions` | see file | File types to accept. |

## Files in this folder

| File | Purpose |
|---|---|
| `watcher.py` | The watcher program. |
| `config.json` | Your settings (edit this). |
| `run-watcher.bat` | Double-click launcher for Windows. |
| `watcher.log` | A log of what it did (created on first run). |
| `.watcher_state.json` | Remembers which files were already seen (created on first run). |

## Notes

- On the **first run**, all files already in the folder are silently recorded as
  "seen" so you don't get a flood of notifications. Only files added *after* that
  will trigger anything.
- If you added files while the watcher was off, it will notice them as new the
  next time it starts (because it remembers what it saw last time).
- The log and state files are local only and are not committed to git.
