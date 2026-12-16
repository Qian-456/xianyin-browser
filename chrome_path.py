"""Installed browser paths shared by the GUI and CLI."""
import os
from pathlib import Path


def executable(name):
    folder={'Chrome':'Google/Chrome/Application/chrome.exe',
            'Edge':'Microsoft/Edge/Application/msedge.exe'}[name]
    for k in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
        if os.environ.get(k):
            exe=Path(os.environ[k])/folder
            if exe.is_file():return str(exe)
