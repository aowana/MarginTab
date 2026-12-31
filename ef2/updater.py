"""Update checking and in-app update for MarginTab.

The release information is read from GitHub's public Releases API
(``releases/latest``).  When a newer version is available the app can either
open the release page in the browser or download the portable zip and replace
the files of the current installation by itself (via a small batch script that
waits for the running process to exit).
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

API_BASE = "https://api.github.com"
DEFAULT_REPO = "aowana/MarginTab"


def version_tuple(text):
    """'v3.10.2' -> (3, 10, 2).  Non-numeric parts are ignored."""
    nums = re.findall(r"\d+", str(text or ""))
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums[:4])


def is_newer(latest, current):
    """True when version string `latest` is newer than `current`."""
    a = version_tuple(latest)
    b = version_tuple(current)
    n = max(len(a), len(b))
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return a > b


def fetch_latest(repo=None, timeout=8, version="0"):
    """Fetch the latest release info from GitHub.

    Returns a dict: version, tag, name, notes, page_url, zip_url, zip_name,
    zip_size.  Returns None when the repository has no published release yet.
    Raises on network / HTTP errors (e.g. offline, 404).
    """
    repo = (repo or DEFAULT_REPO).strip().strip("/")
    url = "%s/repos/%s/releases/latest" % (API_BASE.rstrip("/"), repo)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MarginTab/%s" % version,
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp)
    if not isinstance(data, dict) or not (data.get("tag_name") or data.get("name")):
        return None
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    assets = data.get("assets") or []
    zip_url = ""
    zip_name = ""
    zip_size = 0
    for a in assets:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name") or "")
        if name.lower().endswith(".zip"):
            zip_url = str(a.get("browser_download_url") or "")
            zip_name = name
            try:
                zip_size = int(a.get("size") or 0)
            except Exception:
                zip_size = 0
            break
    return {
        "version": ".".join(str(x) for x in version_tuple(tag)) or tag,
        "tag": tag,
        "name": str(data.get("name") or tag),
        "notes": str(data.get("body") or ""),
        "page_url": str(data.get("html_url") or "https://github.com/%s/releases" % repo),
        "zip_url": zip_url,
        "zip_name": zip_name,
        "zip_size": zip_size,
    }


def _download(url, dest, progress=None, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "MarginTab-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as f:
        total = 0
        try:
            total = int(resp.headers.get("Content-Length") or 0)
        except Exception:
            total = 0
        done = 0
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress is not None:
                try:
                    progress(done, total)
                except Exception:
                    pass
    return dest


def _find_exe_dir(root):
    for cur, _dirs, files in os.walk(root):
        for fn in files:
            if fn.lower().endswith(".exe"):
                return cur
    return None


def build_update_script(src_dir, app_dir, exe_path, wait_before=2, wait_after=1):
    """Batch script that waits for the app to exit, copies the new files over
    the installation directory and restarts the exe."""
    lines = [
        "@echo off",
        "timeout /t %d /nobreak >nul" % int(wait_before),
        'taskkill /IM "%s" /F >nul 2>nul' % os.path.basename(exe_path),
        "timeout /t %d /nobreak >nul" % int(wait_after),
        'xcopy "%s\\*" "%s\\" /E /I /Y /Q >nul' % (src_dir.rstrip("\\/"), app_dir.rstrip("\\/")),
        'start "" "%s"' % exe_path,
        "",
    ]
    return "\r\n".join(lines)


def download_and_apply(info, app_dir, exe_path, progress=None, extra_files=None):
    """Download the release zip, extract it and launch the update script.

    ``extra_files`` are copied next to the new exe before the update script
    runs (e.g. the saved state of docked windows, so the new version can
    restore them on first launch).  Returns the path of the generated batch
    script.  Raises on failure (the caller can then fall back to opening the
    release page)."""
    zip_url = (info or {}).get("zip_url") or ""
    if not zip_url:
        raise RuntimeError("no zip asset in the latest release")
    tmp = os.path.join(tempfile.gettempdir(), "margintab_update")
    if os.path.isdir(tmp):
        shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    zip_path = os.path.join(tmp, "update.zip")
    _download(zip_url, zip_path, progress=progress)
    ext = os.path.join(tmp, "new")
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(ext)
    src = _find_exe_dir(ext)
    if not src:
        raise RuntimeError("no exe found in the update package")
    for p in (extra_files or []):
        try:
            if p and os.path.isfile(p):
                shutil.copy2(p, os.path.join(src, os.path.basename(p)))
        except Exception:
            pass
    script = build_update_script(src, app_dir, exe_path)
    bat = os.path.join(tmp, "apply_update.bat")
    # cmd.exe reads batch files with the system ANSI code page
    try:
        with open(bat, "w", encoding="mbcs", errors="ignore", newline="") as f:
            f.write(script)
    except Exception:
        with open(bat, "w", encoding="utf-8", errors="ignore", newline="") as f:
            f.write(script)
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(["cmd", "/c", bat], cwd=tmp, creationflags=flags, close_fds=True)
    return bat
