---
name: github-app-sync
description: >-
  Configures cross-PC GitHub publish & auto-update workflows for lightweight
  Windows desktop or local web apps (Node, Python, standalone EXE, or HTML).
  Use whenever the user asks to add GitHub sync/upgrade support, create
  "发布更新" / "更新程序" scripts, keep a personal tool synced across multiple
  computers, or separate app code from personal user data via GitHub.
---

# GitHub App Sync (Multi-PC Publish & Update)

## Overview

Packages any lightweight Windows app directory into a clean, portable **GitHub program repository** with one-click **publish** (`发布更新.bat`), **pull-and-restart update** (`更新程序.bat`), **new-PC desktop shortcut** (`创建桌面快捷方式.vbs`), and strict `.gitignore` isolation so personal data and local runtime caches never leak into the app repo.

## Core Design Rules

1. **Separate App Code from User Data**:
   - Inspect the target project first and identify every user-data folder, local config file, database, or runtime cache (e.g. `records/`, `data/`, `db.sqlite`, `config.json`, `.webview2-data/`, `node_modules/`, `.venv/`).
   - Pass all of those to `--ignore` so `.gitignore` strictly excludes them from the app repo.
   - If the app also needs cross-device **user data sync**, keep the data directory as its own **separate private GitHub repo** (see *Optional Dual-Repo Data Sync* below) so code upgrades and daily data writes never interfere.
2. **Never Put Chinese Text Inside `.bat` Files**:
   - Windows `cmd.exe` corrupts multi-byte UTF-8 Chinese characters inside `.bat` control blocks (especially with LF line endings), breaking commands mid-word.
   - Always keep `发布更新.bat` and `更新程序.bat` as **pure ASCII + CRLF** wrappers invoking the **UTF-8 with BOM + CRLF** PowerShell core script (`sync-scripts/app-sync.ps1`).
   - Always encode Chinese text inside `.vbs` files using `ChrW(&H...)` so Windows Script Host never displays garbled text on GBK/CP936 locales.
3. **Always Stop Running Binaries Before `git pull`**:
   - Windows locks running `.exe` and `.dll` files. `更新程序.bat` gracefully stops the app (`--stop` / local shutdown URL / `Stop-Process`), pulls updates (`git pull --ff-only`, fallback `--rebase`), and automatically relaunches the app.

## Workflow

### 1. Inspect the Target Project
Determine these facts by inspecting the project directory (only ask the user if genuinely ambiguous):
- **App name** (`--app-name`): short display name (e.g. `DailyLog`, `ClipNote`).
- **Launch target** (`--launch-target`): relative path to the main entry file (e.g. `app\DailyLog.exe`, `index.html`, `main.py`, `启动.vbs`).
- **Process to stop before update** (`--process-name`, `--stop-args`, `--shutdown-url`): executable name if applicable, plus any graceful shutdown flag or localhost endpoint.
- **Icon** (`--icon`): relative path to `.ico` or `.exe,0` if present.
- **User data & local configs to exclude** (`--ignore`): comma-separated paths that must stay out of the app repo.

### 2. Run the Scaffolder Script
Run [install_sync.py](./scripts/install_sync.py) with explicit arguments:

```powershell
python "$env:USERPROFILE\.gemini\config\skills\github-app-sync\scripts\install_sync.py" `
  --target "E:\MyTool" `
  --app-name "MyTool" `
  --launch-target "app\MyTool.exe" `
  --process-name "MyTool.exe" `
  --stop-args "--stop" `
  --shutdown-url "http://127.0.0.1:37215/api/shutdown" `
  --icon "app\mytool.ico" `
  --ignore "data/,config.json,.webview2-data/" `
  --init-git
```

For a pure HTML or Python app without an `.exe`, omit `--process-name` / `--stop-args` / `--shutdown-url` (for example `--launch-target "index.html"` or `--launch-target "app\main.py"`).

Generated files in `<target>`:
- `.gitignore` — merges user data & cache exclusions without overwriting existing rules.
- `sync-scripts\app-sync.ps1` — UTF-8 BOM PowerShell implementation for `publish` and `update` (zero Node/Python dependency on target PCs).
- `发布更新.bat` — pure ASCII CRLF launcher; prompts for GitHub repo URL on first run if `origin` is not bound, commits changes, and pushes to `main`.
- `更新程序.bat` — pure ASCII CRLF launcher; stops app safely, pulls latest code, and relaunches the app.
- `创建桌面快捷方式.vbs` — cross-drive shortcut creator for newly cloned PCs (omit with `--no-shortcut` if not needed).

### 3. Verify Isolation & Encoding (Mandatory)
Before finishing, always run two quick checks:
1. **Verify Git isolation**: run `git -C "<target>" ls-files` and confirm zero user-data, credential, or cache files are tracked.
2. **Smoke-test `发布更新.bat` encoding**: pipe empty input (`cmd /c "echo. | <target>\发布更新.bat"`) when `origin` is unbound (or inspect `sync-scripts\app-sync.ps1` syntax) to verify crisp Chinese output and zero `cmd.exe` parsing errors.

### 4. Hand Off Concise Usage Steps to the User
Remind the user of the 3 everyday actions:
- **First publish (source PC)**: create a private empty GitHub repo → double-click `发布更新.bat` → paste the HTTPS URL.
- **New PC setup**: `git clone <repo-url>` → double-click `创建桌面快捷方式.vbs`.
- **Subsequent upgrades**: double-click `发布更新.bat` on the updated PC → double-click `更新程序.bat` on other PCs.

## Optional: Dual-Repo Data Sync Pattern

When the user ALSO wants personal app data (notes, JSON/Markdown records, bookmarks) synced across devices independently of program updates:
- Keep the data folder (e.g. `records/` or `data/`) listed in the root `.gitignore`, and initialize it as a **second independent private GitHub repository**.
- Provide an in-app sync action (`commit local → fetch → merge/pull → push`) and, for structured append-only logs (like daily Markdown), auto-resolve same-day merge conflicts by taking the deduplicated union of entries sorted by timestamp.

## Common Mistakes

- **Writing Chinese directly into `.bat` files**: Causes `cmd.exe` byte-offset corruption (`'cho' is not recognized`) on Windows. Always use the pure ASCII wrapper + UTF-8 BOM `.ps1` generated by `install_sync.py`.
- **Forgetting to ignore local config/cache**: Committing `.webview2-data/`, `config.json`, or `records/` causes merge conflicts and bloats the app repo across machines.
- **Pulling while `.exe` is running**: Fails with permission denied on Windows; always pass `--process-name` (and `--stop-args` / `--shutdown-url` if supported).
