"""Install -> VPK: prepares the work folder, then runs the kit's port/patch.py in it and passes on what it reports."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
from collections import deque
from pathlib import Path
from typing import Callable

from . import Cancelled, PatcherError
from . import saves as pc_saves
from . import toolchain
from .toolchain import Progress

DEFAULT_NAME = "gnosia.vpk"
WORK_NAME = "gnosia-vita-work"
DISK_GB = 6  # measured: about 4.6 at the most (the unpacked data, beside 1.4 of tools), and the VPK
MARK = ".gnosia-vita-patcher"
DATA_NAME = "gnosia_vita"  # the data folder: it goes in ux0:data/ (port/patch.py CARD_DATA)
ONE, SPLIT, DATA = "one", "split", "data"  # one VPK; a small VPK and the data folder; the data folder alone
MAX_WORK_PATH = 70  # GCC and CMake on Windows still trip over paths beyond 260 characters


class Game:
    """The player's install: the folder holding Gnosia.exe, or its Gnosia_Data."""

    def __init__(self, folder: str | os.PathLike) -> None:
        folder = Path(folder)
        for data in (folder, folder / "Gnosia_Data"):
            if (data / "globalgamemanagers").is_file() and (data / "Managed/Assembly-CSharp.dll").is_file():
                self.data = data.resolve()
                self.root = self.data.parent if self.data.name == "Gnosia_Data" else self.data
                break
        else:
            raise PatcherError("This folder has no Gnosia_Data in it.")
        lacking = [n for n in ("Managed/Unity.TextMeshPro.dll", "sharedassets0.assets", "level0", "StreamingAssets/aa/settings.json") if not (self.data / n).is_file()]
        if lacking:
            raise PatcherError(f"The game is incomplete ({', '.join(lacking)} missing). Verify its files in Steam.")

    def holds(self, path: Path) -> bool:
        return self.root == path or self.root in path.parents


def _base(game: Game | None) -> Path:
    folder = Path.cwd().resolve()
    return game.root.parent if game and game.holds(folder) else folder


def default_output(game: Game | None = None) -> Path:
    """gnosia.vpk in the current folder; beside the game when the patcher was started from inside it."""
    return _base(game) / DEFAULT_NAME


def _beside(output: Path) -> Path:
    """The folder an output is in: `output` is a VPK, or already a folder when no VPK is made."""
    return output.parent if output.suffix.lower() == ".vpk" else output


def data_folder(output: Path) -> Path:
    """Where the data folder goes: beside the VPK, or in the chosen folder."""
    return _beside(output) / DATA_NAME


def saves_folder(output: Path) -> Path:
    """Where the PC saves for the Vita go: beside the VPK, or in the chosen folder."""
    return _beside(output) / pc_saves.FOLDER


def data_folder_problem(folder: Path, game: Game | None = None) -> str:
    if game and (game.holds(folder) or folder in game.root.parents):
        return "The data folder can't be in or around the game's folder."
    if folder.exists() and not (folder / "radical-first-use.txt").is_file():
        return f"{folder} exists and isn't a data folder made by this patcher. Save somewhere else."
    return ""


def work_problem(path: Path, game: Game | None = None) -> str:
    """Why the compiler could not work in this folder, or nothing."""
    text = str(path)
    if game and game.holds(path):
        return "The work folder can't be inside the game's folder."
    if not re.fullmatch(r"[A-Za-z0-9_.:/\\+-]+", text):
        return "The work folder's path may only have plain letters, digits, - and _: the compiler stumbles over spaces and accents."
    if os.name == "nt" and len(text) > MAX_WORK_PATH:
        return f"The work folder's path is too long ({len(text)} characters, at most {MAX_WORK_PATH})."
    return ""


def default_work(game: Game | None = None) -> Path:
    home = Path.home()
    places = [_base(game), home, Path(home.anchor or "/")]
    for place in places:
        if not work_problem(place / WORK_NAME, game):
            return place / WORK_NAME
    return places[-1] / WORK_NAME


def is_work_folder(path: Path) -> bool:
    """Made by this patcher: only such a folder is used, and later removed."""
    if not (path / MARK).is_file():
        return False
    try:
        return "port/patch.py" in json.loads((path / "kit.json").read_text("utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError):
        return False


def free_gb(path: Path) -> float:
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free / 1e9


def memory_gb() -> float:
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in "total free page_total page_free virtual virtual_free extended".split()]
            status = Status(length=ctypes.sizeof(Status))
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return status.total / 2**30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except (OSError, ValueError, AttributeError):
        return 8.0


def default_jobs() -> int:
    """Compilers at once: one per 0.7 GB of memory beyond 2 for the system and 0.9 for the precompiled header
    they share (measured: 0.4-0.6 GB each beside it), and one processor left free."""
    return max(1, min((os.cpu_count() or 2) - 1, int((memory_gb() - 2.9) / 0.7)))


def build_vpk(game: Game, output: Path, work: Path, *, kind: str = ONE, jobs: int = 0, keep: bool = False, saves: Path | None = None, progress: Progress, log: Callable[[str], None],
              cancelled: Callable[[], bool] = lambda: False, extra: tuple[str, ...] = ()) -> dict:
    if kind != DATA and output.suffix.lower() != ".vpk":
        output = output.with_name(output.name + ".vpk")
    output, work = output.resolve(), work.resolve()
    if game.holds(output):
        raise PatcherError("The package can't be saved inside the game's folder.")
    vpk = output if kind != DATA else None
    data = data_folder(output) if kind != ONE else None
    if data and (problem := data_folder_problem(data, game)):
        raise PatcherError(problem)
    if saves and (problem := pc_saves.problem(saves_folder(output))):
        raise PatcherError(problem)
    if problem := work_problem(work, game):
        raise PatcherError(problem)
    if not is_work_folder(work):
        if work.is_dir() and any(work.iterdir()) and not (work / MARK).is_file():
            raise PatcherError(f"{work} is not empty and not a work folder of this patcher. Choose another, or an empty one.")
        if (free := free_gb(work)) < DISK_GB:
            raise PatcherError(f"The build needs about {DISK_GB} GB of free space for its work folder; {work.anchor} has {free:.0f} GB.")
    work.mkdir(parents=True, exist_ok=True)
    (work / MARK).touch()  # ours, even if the kit's unpacking is stopped half-way

    def report(stage: str, done: int, total: int) -> None:
        if cancelled():
            raise Cancelled("Cancelled")
        progress(stage, done, total)

    log(f"Work folder: {work}")
    toolchain.prepare(work, report)
    command = [str(toolchain.python_exe(work)), "-I", "-X", "utf8", "-u", str(work / "port/patch.py"), "--game", str(game.data),
               *(["--out", str(vpk)] if vpk else []), *(["--data-folder", str(data)] if data else []), "--jobs", str(jobs or default_jobs()), *extra]
    _run(command, report, log, cancelled)
    if not keep and not extra and (vpk is None or vpk.is_file()) and (data is None or data.is_dir()):
        toolchain._remove(work)
        log("Work folder removed.")
    saves_problem = ""
    if saves:
        try:
            pc_saves.convert(saves, saves_folder(output), log)
        except (PatcherError, OSError) as exc:  # the package is done: that must not be lost
            saves_problem = str(exc)
            log(f"The saves were not converted: {exc}")
    return {"vpk": str(vpk) if vpk else "", "vpk_bytes": vpk.stat().st_size if vpk and vpk.is_file() else 0, "work": str(work) if work.exists() else "",
            "data_folder": str(data) if data else "",
            "saves": str(saves_folder(output)) if saves and not saves_problem else "", "saves_problem": saves_problem}


def _stop(process: subprocess.Popen) -> None:
    """Ends the build and the compilers under it: only what this patcher started."""
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(process.pid, signal.SIGTERM)
        process.wait()


def _run(command: list[str], report: Progress, log: Callable[[str], None], cancelled: Callable[[], bool]) -> None:
    options = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **options)
    import threading
    finished = threading.Event()

    def watch() -> None:  # a compiler can be silent for a while: Cancel must not wait for its next line
        while not finished.wait(0.3):
            if cancelled():
                _stop(process)
                return
    threading.Thread(target=watch, daemon=True).start()
    stage, error, last = "", [], deque(maxlen=12)
    try:
        for line in process.stdout:
            line = line.rstrip()
            if line.startswith("@step "):
                _, n, of, title = line.split(" ", 3)
                stage = f"Step {n} of {of}: {title}"
                report(stage, 0, 0)
            elif line.startswith("@progress "):
                _, done, total = line.split()
                report(stage, int(done), int(total))
            elif line.startswith("@error ") or error:
                error.append(line.removeprefix("@error "))
            elif line:
                last.append(line)
                log(line)
        process.wait()
    finally:
        finished.set()
        _stop(process)
    if cancelled():
        raise Cancelled("Cancelled")
    if process.returncode:
        raise PatcherError("\n".join(error or ["The build stopped:", *last]))
