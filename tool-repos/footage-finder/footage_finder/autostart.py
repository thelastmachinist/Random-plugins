"""Start the cloud link (relay.py) when the user signs in, and right now.

Windows: a value under the user's Run key in the registry. Mac: a LaunchAgent. Linux: a systemd user service. All
per-user: nothing needs admin rights. Only one copy runs at a time (relay.py holds a lock), so starting it twice is
harmless.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

LABEL = "com.afedits.footage-finder"  # Mac
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIN_VALUE = "Footage Finder"
LINUX_UNIT = "footage-finder-relay.service"


def command() -> list[str]:
    """This environment's Python running the relay; on Windows its no-window twin, pythonw.exe."""
    exe = Path(sys.executable)
    if sys.platform == "win32" and exe.with_name("pythonw.exe").exists():
        exe = exe.with_name("pythonw.exe")
    return [str(exe), "-m", "footage_finder.relay"]


def install() -> str:
    """Set it to start at sign-in and start it now. Returns when it starts, for setup's summary. Raises OSError."""
    if sys.platform == "win32":
        return _install_windows()
    if sys.platform == "darwin":
        return _install_mac()
    return _install_linux()


def remove() -> None:
    """Stop starting it at sign-in (and stop it, where the system can)."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, WIN_VALUE)
        except OSError:
            pass
    elif sys.platform == "darwin":
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
        _mac_plist().unlink(missing_ok=True)
    elif shutil.which("systemctl"):
        subprocess.run(["systemctl", "--user", "disable", "--now", LINUX_UNIT], capture_output=True)
        _linux_unit().unlink(missing_ok=True)


# ---------------------------------------------------------------- Windows


def _install_windows() -> str:
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, WIN_VALUE, 0, winreg.REG_SZ, subprocess.list2cmdline(command()))
    _start_windows()
    return "It starts by itself when you sign in to Windows."


def _start_windows() -> None:
    """Start it in the background now, outliving this window."""
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
              cwd=str(Path.home()))
    try:  # (out of uv's job, so closing the installer window doesn't end it; the installer starts it too, to be sure)
        subprocess.Popen(command(), creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kw)
    except OSError:
        subprocess.Popen(command(), creationflags=flags, **kw)


# ---------------------------------------------------------------- Mac


def _mac_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _install_mac() -> str:
    plist = _mac_plist()
    plist.parent.mkdir(parents=True, exist_ok=True)
    with open(plist, "wb") as f:
        plistlib.dump({
            "Label": LABEL,
            "ProgramArguments": command(),
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},  # started again after a crash, not after a clean stop
            "ThrottleInterval": 30,
            "ProcessType": "Background",
            "WorkingDirectory": str(Path.home()),
            "StandardOutPath": "/dev/null",
            "StandardErrorPath": "/dev/null",  # (it keeps its own log)
        }, f)
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
    err = ""
    for _ in range(5):  # (bootout can take a moment to finish)
        r = subprocess.run(["launchctl", "bootstrap", domain, str(plist)], capture_output=True, text=True)
        if r.returncode == 0:
            return "It starts by itself when you log in to your Mac."
        err = (r.stderr or r.stdout).strip()
        time.sleep(1)
    r = subprocess.run(["launchctl", "load", "-w", str(plist)], capture_output=True, text=True)
    if r.returncode == 0:
        return "It starts by itself when you log in to your Mac."
    raise OSError(err or (r.stderr or r.stdout).strip() or "launchctl refused")


# ---------------------------------------------------------------- Linux


def _linux_unit() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / LINUX_UNIT


def _install_linux() -> str:
    if not shutil.which("systemctl"):
        raise OSError("no systemd here")
    unit = _linux_unit()
    unit.parent.mkdir(parents=True, exist_ok=True)
    exec_start = " ".join('"' + a.replace("\\", "\\\\").replace('"', '\\"') + '"' for a in command())
    unit.write_text("\n".join([
        "[Unit]",
        "Description=Footage Finder: link for cloud AI apps",
        "After=network-online.target",
        "",
        "[Service]",
        f"ExecStart={exec_start}",
        "Restart=on-failure",
        "RestartSec=30",
        "",
        "[Install]",
        "WantedBy=default.target",
        "",
    ]), encoding="utf-8")
    for args in (["daemon-reload"], ["enable", LINUX_UNIT], ["restart", LINUX_UNIT]):
        r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)
        if r.returncode != 0:
            raise OSError((r.stderr or r.stdout).strip() or f"systemctl {args[0]} failed")
    return "It starts by itself when you log in."
