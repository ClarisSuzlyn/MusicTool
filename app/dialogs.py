"""Native folder/file pickers that also work when the UI runs in a browser.

pywebview can only open a dialog when it owns the window. In ``--web`` mode the
page is shown by Edge/Chrome instead, so there is no pywebview window at all and
the old code returned an empty path. Browsers are not allowed to reveal an
absolute local path either, which makes a pure HTML picker useless for a tool
that scans files in place.

The fallback below asks Windows itself for the dialog (PowerShell + WinForms),
so the browser page can still choose a real folder and send its absolute path to
the local backend.
"""
from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("musictool.dialogs")

_FOLDER_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = '选择音乐文件夹'
$dialog.ShowNewFolderButton = $true
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.WindowState = 'Minimized'
$owner.Show()
try {
  $result = $dialog.ShowDialog($owner)
  if ($result -eq [System.Windows.Forms.DialogResult]::OK) {
    [Console]::Write($dialog.SelectedPath)
  }
} finally {
  $owner.Close()
}
"""

_FILE_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = '选择文本歌单'
$dialog.Filter = '文本歌单 (*.txt;*.csv;*.m3u;*.m3u8)|*.txt;*.csv;*.m3u;*.m3u8|所有文件 (*.*)|*.*'
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.WindowState = 'Minimized'
$owner.Show()
try {
  $result = $dialog.ShowDialog($owner)
  if ($result -eq [System.Windows.Forms.DialogResult]::OK) {
    [Console]::Write($dialog.FileName)
  }
} finally {
  $owner.Close()
}
"""


def _windows_dialog(kind: str) -> str:
    script = _FILE_SCRIPT if kind == "file" else _FOLDER_SCRIPT
    try:
        result = subprocess.run(
            [
                "powershell.exe", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass",
                "-Command", script,
            ],
            capture_output=True,
            timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as error:  # pragma: no cover - depends on the desktop session
        log.warning("native dialog failed: %s", error)
        return ""
    if result.returncode != 0:
        log.warning("native dialog exit %s: %s", result.returncode, result.stderr[-500:])
        return ""
    for encoding in ("utf-8", "gb18030"):
        try:
            value = result.stdout.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
        if value:
            return str(Path(value))
    return ""


def _tk_dialog(kind: str) -> str:
    try:
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            if kind == "file":
                value = filedialog.askopenfilename(
                    title="选择文本歌单",
                    filetypes=[("文本歌单", "*.txt *.csv *.m3u *.m3u8"), ("所有文件", "*.*")],
                )
            else:
                value = filedialog.askdirectory(title="选择音乐文件夹")
        finally:
            root.destroy()
        return str(Path(value)) if value else ""
    except Exception as error:  # pragma: no cover - depends on Tk availability
        log.warning("tk dialog failed: %s", error)
        return ""


def pick(kind: str = "folder") -> str:
    """Show a native picker and return an absolute path (empty on cancel)."""
    if sys.platform == "win32":
        value = _windows_dialog(kind)
        if value:
            return value
        # A cancelled dialog also returns empty; only try Tk if PowerShell is
        # missing entirely. Calling both would show two dialogs on cancel.
        return ""
    return _tk_dialog(kind)
