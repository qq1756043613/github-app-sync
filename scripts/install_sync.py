#!/usr/bin/env python3
"""
Scaffold GitHub multi-PC publish & update scripts for lightweight Windows apps.
Zero third-party dependencies (Python 3 stdlib only).
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BASE_IGNORE_LINES = [
    "# === github-app-sync: local runtime caches & temp files ===",
    ".webview2-data/",
    ".app-window-profile/",
    "node_modules/",
    "__pycache__/",
    "*.pyc",
    ".venv/",
    "venv/",
    "*.tmp",
    "*.log",
    "Thumbs.db",
    ".DS_Store",
    "desktop.ini",
]


def ps_escape_single(value: str) -> str:
    return value.replace("'", "''")


def build_ps1_script(
    app_name: str,
    launch_target: str,
    process_name: str,
    stop_args: str,
    shutdown_url: str,
    branch: str,
) -> str:
    cfg_app = ps_escape_single(app_name)
    cfg_launch = ps_escape_single(launch_target)
    cfg_proc = ps_escape_single(process_name)
    cfg_stop_args = ps_escape_single(stop_args)
    cfg_shutdown_url = ps_escape_single(shutdown_url)
    cfg_branch = ps_escape_single(branch)

    return f"""param(
    [ValidateSet('publish', 'update')]
    [string]$Action = 'publish'
)

$ErrorActionPreference = 'Stop'
try {{
    [Console]::InputEncoding  = [System.Text.UTF8Encoding]::new($false)
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $OutputEncoding           = [System.Text.UTF8Encoding]::new($false)
}} catch {{}}

$RootDir     = Split-Path -Parent $PSScriptRoot
$AppName     = '{cfg_app}'
$LaunchRel   = '{cfg_launch}'
$ProcessName = '{cfg_proc}'
$StopArgs    = '{cfg_stop_args}'
$ShutdownUrl = '{cfg_shutdown_url}'
$Branch      = '{cfg_branch}'

Set-Location $RootDir

function Find-GitExe {{
    $candidates = @(
        'D:\\Git\\cmd\\git.exe',
        'C:\\Program Files\\Git\\cmd\\git.exe',
        'C:\\Program Files (x86)\\Git\\cmd\\git.exe'
    )
    foreach ($p in $candidates) {{
        if (Test-Path $p) {{ return $p }}
    }}
    $cmd = Get-Command git -ErrorAction SilentlyContinue
    if ($cmd) {{ return $cmd.Source }}
    return $null
}}

$GitExe = Find-GitExe
if (-not $GitExe) {{
    Write-Host '[错误] 未检测到 Git，请先安装 Git for Windows 后重试。' -ForegroundColor Red
    Read-Host '按回车键关闭窗口' | Out-Null
    exit 1
}}

function Invoke-GitCapture([string[]]$GitArgs) {{
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $GitExe
    $psi.WorkingDirectory = $RootDir
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.StandardOutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [System.Text.UTF8Encoding]::new($false)
    $escaped = $GitArgs | ForEach-Object {{
        if ($_ -match '[\\s"]') {{ '"' + ($_ -replace '"', '\\"') + '"' }} else {{ $_ }}
    }}
    $psi.Arguments = ($escaped -join ' ')
    $p = [System.Diagnostics.Process]::Start($psi)
    $stdout = $p.StandardOutput.ReadToEnd()
    $stderr = $p.StandardError.ReadToEnd()
    $p.WaitForExit()
    return [PSCustomObject]@{{
        ExitCode = $p.ExitCode
        Stdout   = $stdout.Trim()
        Stderr   = $stderr.Trim()
    }}
}}

function Invoke-GitLive([string[]]$GitArgs) {{
    & $GitExe @GitArgs
    return ($LASTEXITCODE -eq 0)
}}

function Stop-TargetApp {{
    $launchFull = Join-Path $RootDir $LaunchRel
    if ($StopArgs -and (Test-Path $launchFull) -and ($launchFull -match '\\.exe$')) {{
        try {{
            Start-Process -FilePath $launchFull -ArgumentList $StopArgs -Wait -NoNewWindow -ErrorAction SilentlyContinue
        }} catch {{}}
    }}
    if ($ShutdownUrl) {{
        try {{
            Invoke-WebRequest -Uri $ShutdownUrl -Method POST -TimeoutSec 2 -UseBasicParsing | Out-Null
        }} catch {{}}
    }}
    if ($ProcessName) {{
        $baseProc = $ProcessName -replace '\\.exe$', ''
        Start-Sleep -Milliseconds 500
        $running = Get-Process -Name $baseProc -ErrorAction SilentlyContinue
        if ($running) {{
            $running | Stop-Process -Force -ErrorAction SilentlyContinue
            Start-Sleep -Milliseconds 400
        }}
    }}
}}

function Start-TargetApp {{
    if (-not $LaunchRel) {{ return }}
    $launchFull = Join-Path $RootDir $LaunchRel
    if (-not (Test-Path $launchFull)) {{
        Write-Host "[提示] 未找到启动目标: $LaunchRel" -ForegroundColor Yellow
        return
    }}
    $ext = [System.IO.Path]::GetExtension($launchFull).ToLowerInvariant()
    if ($ext -eq '.py') {{
        $pyw = Get-Command pythonw -ErrorAction SilentlyContinue
        if ($pyw) {{
            Start-Process -FilePath $pyw.Source -ArgumentList "`"$launchFull`"" -WorkingDirectory $RootDir
        }} else {{
            Start-Process -FilePath 'python' -ArgumentList "`"$launchFull`"" -WorkingDirectory $RootDir
        }}
    }} elseif ($ext -eq '.vbs') {{
        Start-Process -FilePath 'wscript.exe' -ArgumentList "`"$launchFull`"" -WorkingDirectory $RootDir
    }} else {{
        Start-Process -FilePath $launchFull -WorkingDirectory $RootDir
    }}
}}

function Invoke-Publish {{
    Write-Host '========================================'
    Write-Host "   $AppName 程序发布更新（推送到 GitHub）"
    Write-Host '========================================'
    Write-Host ''

    if (-not (Test-Path (Join-Path $RootDir '.git'))) {{
        Write-Host '[错误] 当前目录尚未初始化 Git 仓库。' -ForegroundColor Red
        Read-Host '按回车键关闭窗口' | Out-Null
        exit 1
    }}

    $remoteRes = Invoke-GitCapture @('remote', 'get-url', 'origin')
    if ($remoteRes.ExitCode -ne 0 -or -not $remoteRes.Stdout) {{
        Write-Host '尚未绑定【程序仓库】的 GitHub 地址（建议与个人数据仓库分开）。'
        Write-Host '示例：https://github.com/你的用户名/my-app.git'
        Write-Host ''
        $url = (Read-Host '请粘贴程序仓库 HTTPS 地址后回车').Trim()
        if (-not $url) {{
            Write-Host ''
            Write-Host '已取消。'
            Read-Host '按回车键关闭窗口' | Out-Null
            exit 0
        }}
        $addRes = Invoke-GitCapture @('remote', 'add', 'origin', $url)
        if ($addRes.ExitCode -ne 0) {{
            Write-Host "[错误] 绑定远程仓库失败：$($addRes.Stderr)" -ForegroundColor Red
            Read-Host '按回车键关闭窗口' | Out-Null
            exit 1
        }}
        Write-Host "已绑定程序仓库：$url" -ForegroundColor Green
        Write-Host ''
    }} else {{
        Write-Host "当前程序仓库：$($remoteRes.Stdout)"
        Write-Host ''
    }}

    $statusRes = Invoke-GitCapture @('status', '--porcelain')
    if ($statusRes.ExitCode -eq 0 -and $statusRes.Stdout) {{
        Write-Host '检测到以下程序文件变更：'
        Invoke-GitLive @('status', '-s') | Out-Null
        Write-Host ''
        $note = (Read-Host '请输入本次更新说明（直接回车使用默认时间）').Trim()
        if (-not $note) {{
            $note = "update: $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
        }}
        if (-not (Invoke-GitLive @('add', '-A'))) {{
            Write-Host '[错误] 暂存文件失败。' -ForegroundColor Red
            Read-Host '按回车键关闭窗口' | Out-Null
            exit 1
        }}
        if (-not (Invoke-GitLive @('commit', '-m', $note))) {{
            Write-Host '[错误] 提交变更失败。' -ForegroundColor Red
            Read-Host '按回车键关闭窗口' | Out-Null
            exit 1
        }}
    }} else {{
        Write-Host '本地程序没有新的未提交改动，将直接推送到 GitHub...'
    }}

    Write-Host ''
    Write-Host '正在推送到 GitHub...'
    Invoke-GitCapture @('branch', '-M', $Branch) | Out-Null
    if (-not (Invoke-GitLive @('push', '-u', 'origin', $Branch))) {{
        Write-Host ''
        Write-Host '[提示] 推送失败，请检查网络连接或 GitHub 登录授权。' -ForegroundColor Yellow
        Read-Host '按回车键关闭窗口' | Out-Null
        exit 1
    }}

    Write-Host ''
    Write-Host "[完成] 最新版 $AppName 已发布到 GitHub！" -ForegroundColor Green
    Write-Host '在其他电脑上双击「更新程序.bat」即可自动同步升级。'
    Write-Host ''
    Read-Host '按回车键关闭窗口' | Out-Null
}}

function Invoke-Update {{
    Write-Host '========================================'
    Write-Host "     $AppName 自动同步升级程序"
    Write-Host '========================================'
    Write-Host ''

    if (-not (Test-Path (Join-Path $RootDir '.git'))) {{
        Write-Host '[错误] 当前目录不是通过 Git 管理的程序目录。' -ForegroundColor Red
        Read-Host '按回车键关闭窗口' | Out-Null
        exit 1
    }}

    Write-Host "[1/3] 正在安全关闭运行中的 $AppName（不会影响个人数据与本地配置）..."
    Stop-TargetApp

    Write-Host '[2/3] 正在从 GitHub 拉取最新版程序...'
    $pulled = Invoke-GitLive @('pull', '--ff-only', 'origin', $Branch)
    if (-not $pulled) {{
        Write-Host ''
        Write-Host '快速合并未命中，尝试 rebase 拉取...' -ForegroundColor Yellow
        $pulled = Invoke-GitLive @('pull', '--rebase', 'origin', $Branch)
    }}
    if (-not $pulled) {{
        Write-Host ''
        Write-Host '[错误] 拉取更新失败，请检查网络或本地是否有手动修改冲突。' -ForegroundColor Red
        Read-Host '按回车键关闭窗口' | Out-Null
        exit 1
    }}

    Write-Host ''
    Write-Host "[3/3] 更新完成，正在重新启动 $AppName..."
    Start-TargetApp

    Write-Host ''
    Write-Host '[完成] 已成功升级到最新版本！' -ForegroundColor Green
    Start-Sleep -Milliseconds 1500
}}

try {{
    if ($Action -eq 'update') {{
        Invoke-Update
    }} else {{
        Invoke-Publish
    }}
}} catch {{
    Write-Host ''
    Write-Host "[错误] $($_.Exception.Message)" -ForegroundColor Red
    Read-Host '按回车键关闭窗口' | Out-Null
    exit 1
}}
"""


def build_bat_wrapper(action: str) -> str:
    return (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        'cd /d "%~dp0"\r\n'
        f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync-scripts\\app-sync.ps1" -Action {action}\r\n'
    )


def vbs_unicode_expr(text: str) -> str:
    parts = []
    ascii_buf = []

    def flush_ascii():
        if ascii_buf:
            s = "".join(ascii_buf).replace('"', '""')
            parts.append(f'"{s}"')
            ascii_buf.clear()

    for ch in text:
        code = ord(ch)
        if 32 <= code <= 126:
            ascii_buf.append(ch)
        else:
            flush_ascii()
            parts.append(f"ChrW(&H{code:04X})")
    flush_ascii()
    return " & ".join(parts) if parts else '""'


def build_shortcut_vbs(app_name: str, launch_target: str, icon_rel: str) -> str:
    safe_name = app_name.replace('"', "")
    launch_rel = launch_target.replace("/", "\\")
    ext = Path(launch_rel).suffix.lower()

    if ext == ".vbs":
        target_expr = 'shell.ExpandEnvironmentStrings("%SystemRoot%\\System32\\wscript.exe")'
        args_line = 'shortcut.Arguments = """" & launchFull & """"\r\n'
    elif ext == ".py":
        target_expr = '"pythonw.exe"'
        args_line = 'shortcut.Arguments = """" & launchFull & """"\r\n'
    else:
        target_expr = "launchFull"
        args_line = ""

    if icon_rel:
        icon_clean = icon_rel.replace("/", "\\")
        if "," in icon_clean:
            file_part, idx_part = icon_clean.rsplit(",", 1)
            icon_line = f'shortcut.IconLocation = fso.BuildPath(baseDir, "{file_part}") & ",{idx_part}"\r\n'
        else:
            icon_line = f'shortcut.IconLocation = fso.BuildPath(baseDir, "{icon_clean}") & ",0"\r\n'
    elif ext == ".exe":
        icon_line = 'shortcut.IconLocation = launchFull & ",0"\r\n'
    else:
        icon_line = ""

    msg_expr = vbs_unicode_expr(f"已在桌面创建 {safe_name} 快捷方式！")
    title_expr = vbs_unicode_expr(safe_name)
    lnk_expr = vbs_unicode_expr(f"{safe_name}.lnk")

    return (
        'Set fso = CreateObject("Scripting.FileSystemObject")\r\n'
        'Set shell = CreateObject("WScript.Shell")\r\n'
        "\r\n"
        "baseDir = fso.GetParentFolderName(WScript.ScriptFullName)\r\n"
        f'launchFull = fso.BuildPath(baseDir, "{launch_rel}")\r\n'
        'desktopDir = shell.SpecialFolders("Desktop")\r\n'
        f"lnkPath = fso.BuildPath(desktopDir, {lnk_expr})\r\n"
        "\r\n"
        "Set shortcut = shell.CreateShortcut(lnkPath)\r\n"
        f"shortcut.TargetPath = {target_expr}\r\n"
        f"{args_line}"
        "shortcut.WorkingDirectory = baseDir\r\n"
        f"{icon_line}"
        f"shortcut.Description = {title_expr}\r\n"
        "shortcut.Save\r\n"
        "\r\n"
        f"MsgBox {msg_expr}, vbInformation, {title_expr}\r\n"
    )


def merge_gitignore(gitignore_path: Path, custom_ignores: list[str]) -> str:
    existing_lines: list[str] = []
    if gitignore_path.exists():
        existing_lines = gitignore_path.read_text(encoding="utf-8", errors="ignore").splitlines()

    existing_set = {line.strip() for line in existing_lines if line.strip()}
    additions: list[str] = []

    if custom_ignores:
        header = "# === github-app-sync: user data & local config (never mix into app repo) ==="
        custom_new = [item for item in custom_ignores if item and item not in existing_set]
        if custom_new:
            if header not in existing_set:
                additions.append(header)
            additions.extend(custom_new)
            existing_set.update(custom_new)

    base_new = [line for line in BASE_IGNORE_LINES if line not in existing_set]
    if base_new:
        if additions:
            additions.append("")
        additions.extend(base_new)

    if not additions:
        return "\n".join(existing_lines) + ("\n" if existing_lines else "")

    merged = list(existing_lines)
    if merged and merged[-1].strip() != "":
        merged.append("")
    merged.extend(additions)
    return "\n".join(merged) + "\n"


def find_git() -> str:
    for candidate in (
        r"D:\Git\cmd\git.exe",
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
    ):
        if os.path.exists(candidate):
            return candidate
    return "git"


def run_git(cwd: Path, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [find_git(), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scaffold GitHub multi-PC publish & update scripts for a Windows app."
    )
    parser.add_argument("--target", required=True, help="Absolute path to the target app directory")
    parser.add_argument("--app-name", required=True, help="Human-readable application name")
    parser.add_argument(
        "--launch-target",
        required=True,
        help="Relative path to executable/entry file (e.g. app\\MyApp.exe, index.html, main.py)",
    )
    parser.add_argument(
        "--process-name",
        default="",
        help="Process image name to stop before git pull (e.g. MyApp.exe)",
    )
    parser.add_argument(
        "--stop-args",
        default="",
        help="Optional graceful stop args passed to launch-target before pull (e.g. --stop)",
    )
    parser.add_argument(
        "--shutdown-url",
        default="",
        help="Optional local HTTP POST URL to shut down background server before pull",
    )
    parser.add_argument(
        "--icon",
        default="",
        help="Optional relative path to .ico or .exe,0 for the desktop shortcut",
    )
    parser.add_argument(
        "--ignore",
        default="",
        help="Comma-separated user data/config paths to exclude in .gitignore (e.g. records/,data/,config.json)",
    )
    parser.add_argument("--branch", default="main", help="Git branch name (default: main)")
    parser.add_argument("--remote-url", default="", help="Optional GitHub remote URL to bind as origin")
    parser.add_argument("--init-git", action="store_true", help="Initialize Git repo and create initial commit if needed")
    parser.add_argument("--no-shortcut", action="store_true", help="Skip generating 创建桌面快捷方式.vbs")
    parser.add_argument("--dry-run", action="store_true", help="Report planned files without writing")
    parser.add_argument("--output", default="", help="Optional path to write JSON execution report")

    args = parser.parse_args()
    target_dir = Path(args.target).resolve()
    if not target_dir.exists() or not target_dir.is_dir():
        print(f"Error: target directory does not exist: {target_dir}", file=sys.stderr)
        return 1

    launch_rel = args.launch_target.replace("/", "\\").lstrip("\\")
    process_name = args.process_name.strip()
    if not process_name and launch_rel.lower().endswith(".exe"):
        process_name = Path(launch_rel).name

    custom_ignores = [s.strip() for s in args.ignore.split(",") if s.strip()]

    scripts_dir = target_dir / "sync-scripts"
    ps1_path = scripts_dir / "app-sync.ps1"
    pub_bat_path = target_dir / "发布更新.bat"
    upd_bat_path = target_dir / "更新程序.bat"
    shortcut_vbs_path = target_dir / "创建桌面快捷方式.vbs"
    gitignore_path = target_dir / ".gitignore"

    planned_files = [
        str(gitignore_path),
        str(ps1_path),
        str(pub_bat_path),
        str(upd_bat_path),
    ]
    if not args.no_shortcut:
        planned_files.append(str(shortcut_vbs_path))

    report = {
        "target": str(target_dir),
        "appName": args.app_name,
        "launchTarget": launch_rel,
        "processName": process_name,
        "branch": args.branch,
        "dryRun": args.dry_run,
        "files": planned_files,
        "gitInitialized": False,
        "trackedFiles": [],
    }

    if not args.dry_run:
        scripts_dir.mkdir(parents=True, exist_ok=True)

        # 1. Merge .gitignore (UTF-8 without BOM)
        gi_content = merge_gitignore(gitignore_path, custom_ignores)
        gitignore_path.write_text(gi_content, encoding="utf-8", newline="\n")

        # 2. Write PowerShell core script (UTF-8 WITH BOM + CRLF for Windows PowerShell 5.1)
        ps1_content = build_ps1_script(
            app_name=args.app_name,
            launch_target=launch_rel,
            process_name=process_name,
            stop_args=args.stop_args.strip(),
            shutdown_url=args.shutdown_url.strip(),
            branch=args.branch.strip() or "main",
        )
        ps1_path.write_bytes(b"\xef\xbb\xbf" + ps1_content.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))

        # 3. Write pure ASCII CRLF .bat launchers (immune to cmd.exe UTF-8 parsing bugs)
        pub_bat_path.write_bytes(build_bat_wrapper("publish").encode("ascii"))
        upd_bat_path.write_bytes(build_bat_wrapper("update").encode("ascii"))

        # 4. Write pure ASCII + ChrW shortcut creator
        if not args.no_shortcut:
            vbs_content = build_shortcut_vbs(args.app_name, launch_rel, args.icon.strip())
            shortcut_vbs_path.write_bytes(vbs_content.encode("ascii"))

        # 5. Optional Git init & remote binding
        if args.init_git:
            git_dir = target_dir / ".git"
            if not git_dir.exists():
                res = run_git(target_dir, ["init", "-b", args.branch])
                if res.returncode != 0:
                    run_git(target_dir, ["init"])
                    run_git(target_dir, ["checkout", "-B", args.branch])
                report["gitInitialized"] = True

            if args.remote_url.strip():
                rem = run_git(target_dir, ["remote", "get-url", "origin"])
                if rem.returncode == 0:
                    run_git(target_dir, ["remote", "set-url", "origin", args.remote_url.strip()])
                else:
                    run_git(target_dir, ["remote", "add", "origin", args.remote_url.strip()])

            st = run_git(target_dir, ["status", "--porcelain"])
            if st.returncode == 0 and st.stdout.strip():
                run_git(target_dir, ["add", "-A"])
                run_git(target_dir, ["commit", "-m", f"chore: add GitHub publish/update scripts for {args.app_name}"])

            ls = run_git(target_dir, ["ls-files"])
            if ls.returncode == 0:
                report["trackedFiles"] = [line for line in ls.stdout.splitlines() if line.strip()]

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Success! Sync setup report written to: {out_path}")
    else:
        print(f"Success! GitHub publish/update scripts generated in: {target_dir}")
        for f in planned_files:
            print(f"  - {f}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
