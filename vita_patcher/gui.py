"""Patcher window (Tkinter, standard library only): pick the install, the output
layout and where to save, then build the VPK."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import traceback
from pathlib import Path

from . import Cancelled, PatcherError, __version__
from . import saves as pc_saves
from .build import (DATA, DATA_NAME, ONE, SPLIT, DEFAULT_NAME, DISK_GB, Game, data_folder, data_folder_problem, default_output, WORK_NAME, default_work, free_gb,
                    is_work_folder, saves_folder, work_problem)
from .toolchain import download_size

APP_TITLE = "Gnosia Vita Patcher"
GREY, GREEN, RED = "#555", "#2e6b1f", "#a32020"
STEAM_FOLDERS = [
    Path("C:/Program Files (x86)/Steam/steamapps/common"),
    Path("C:/Program Files/Steam/steamapps/common"),
    Path.home() / ".steam/steam/steamapps/common",
    Path.home() / ".local/share/Steam/steamapps/common",
    Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common",
]


def guess_game_folder() -> str:
    bases = [Path.cwd(), Path(sys.executable).resolve().parent, *STEAM_FOLDERS]
    for base in bases:
        for candidate in (base / "GNOSIA", base):
            try:
                return str(Game(candidate).root)
            except (PatcherError, OSError):
                continue
    return ""


def open_folder(path: Path) -> None:
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def run() -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print("Tkinter is not available; use the command line: GnosiaVitaPatcher build --help", file=sys.stderr)
        return 1

    if os.name == "nt":
        try:  # crisp text on scaled displays
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    try:
        root = tk.Tk()
    except tk.TclError as e:  # no screen: over SSH, or no desktop session
        name = os.path.basename(sys.argv[0]) or "GnosiaVitaPatcher"
        print(f"Can't open the patcher window ({e}).\nUse the command line instead: {name} build --game <folder>"
              f" (see {name} build --help)", file=sys.stderr)
        return 1
    root.title(APP_TITLE)
    root.minsize(680, 685)
    style = ttk.Style(root)
    if "clam" in style.theme_names() and os.name != "nt":
        style.theme_use("clam")

    game_var = tk.StringVar(value=guess_game_folder())
    kind_var = tk.StringVar(value=ONE)
    chosen_name = {"vpk": DEFAULT_NAME}
    found = Game(game_var.get()) if game_var.get() else None
    output_var = tk.StringVar(value=str(default_output(found)))
    work_var = tk.StringVar(value=str(default_work(found)))
    work_status = tk.StringVar()
    keep_var = tk.BooleanVar(value=False)
    saves_var = tk.BooleanVar(value=False)
    saves_status = tk.StringVar()
    saves_found: dict = {"folder": None}
    game_status = tk.StringVar()
    output_status = tk.StringVar()
    stage_var = tk.StringVar(value="Ready to build.")

    events: "queue.Queue[tuple]" = queue.Queue()
    cancel_flag = threading.Event()
    worker: dict = {"thread": None, "output": None}

    frame = ttk.Frame(root, padding=14)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)

    ttk.Label(frame, text="Gnosia for PS Vita", font=("TkDefaultFont", 14, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(
        frame, wraplength=640, justify="left", foreground=GREY,
        text="Turns your own PC copy of the game into a package for your PS Vita. "
             f"The first build downloads about {download_size() / 1e6:.0f} MB of tools.",
    ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 12))

    def status_line(parent, status: tk.StringVar, **place) -> None:
        """A line that is there only while it says something."""
        line = ttk.Label(parent, textvariable=status, wraplength=540)
        line.grid(column=1, columnspan=2, sticky="w", **place)

        def show(*_args) -> None:
            text = status.get()
            line.configure(foreground=GREEN if text.startswith("✓") else RED if text.startswith("✗") else GREY)
            if text:
                line.grid()
            else:
                line.grid_remove()

        status.trace_add("write", show)
        show()

    def row(parent, index: int, label: str, variable: tk.StringVar, browse, status: tk.StringVar):
        """A labelled path with its Browse button, and its status line."""
        ttk.Label(parent, text=label).grid(row=index, column=0, sticky="w", padx=(0, 8))
        ttk.Entry(parent, textvariable=variable).grid(row=index, column=1, sticky="ew")
        ttk.Button(parent, text="Browse...", command=browse).grid(row=index, column=2, padx=(8, 0))
        status_line(parent, status, row=index + 1)

    def browse_game() -> None:
        chosen = filedialog.askdirectory(title="Gnosia folder (the one with Gnosia.exe)",
                                         initialdir=game_var.get() or None)
        if chosen:
            game_var.set(chosen)

    def browse_output() -> None:
        current = Path(output_var.get()) if output_var.get() else None
        if kind_var.get() == DATA:
            chosen = filedialog.askdirectory(title=f"Folder to save {DATA_NAME} in", initialdir=str(current) if current else None)
            if chosen:
                output_var.set(chosen)
            return
        chosen = filedialog.asksaveasfilename(
            title="Save the VPK as", defaultextension=".vpk",
            initialdir=str(current.parent) if current else None,
            initialfile=current.name if current else DEFAULT_NAME,
            filetypes=[("Vita package", "*.vpk")],
        )
        if chosen:
            output_var.set(chosen)

    row(frame, 2, "Your game", game_var, browse_game, game_status)
    ttk.Label(frame, text="Package type").grid(row=4, column=0, sticky="nw", padx=(0, 8), pady=(10, 0))
    layouts = ttk.Frame(frame)
    layouts.grid(row=4, column=1, columnspan=2, sticky="w", pady=(10, 10))
    for text, about, kind in (
            ("One file (simplest)", "About 390 MB. Copy it over and install it.", ONE),
            ("Small VPK + data folder", "Quicker to install. You also copy a folder into ux0:data/.", SPLIT),
            ("Data folder only", "For when the small VPK is already installed.", DATA)):
        ttk.Radiobutton(layouts, text=text, variable=kind_var, value=kind).pack(anchor="w")
        ttk.Label(layouts, text=about, foreground=GREY).pack(anchor="w", padx=(20, 0))
    row(frame, 5, "Save to", output_var, browse_output, output_status)

    ttk.Label(frame, text="PC saves").grid(row=7, column=0, sticky="w", padx=(0, 8), pady=(10, 0))
    saves_box = ttk.Checkbutton(frame, text="Also prepare my saves for the Vita", variable=saves_var)
    saves_box.grid(row=7, column=1, columnspan=2, sticky="w", pady=(10, 0))
    status_line(frame, saves_status, row=8, padx=(20, 0))

    def browse_work() -> None:
        chosen = filedialog.askdirectory(title="Folder for the tools and the converted files", initialdir=str(Path(work_var.get()).parent) if work_var.get() else None)
        if chosen:
            folder = Path(chosen)
            # Never among somebody's files: a folder of its own inside the one picked.
            work_var.set(str(folder if is_work_folder(folder) or not any(folder.iterdir()) else folder / WORK_NAME))

    advanced_button = ttk.Button(frame, style="Toolbutton")
    advanced_button.grid(row=9, column=0, columnspan=3, sticky="w", pady=(10, 0))
    advanced = ttk.Frame(frame, padding=(16, 6, 0, 0))
    advanced.columnconfigure(1, weight=1)
    row(advanced, 0, "Work folder", work_var, browse_work, work_status)
    ttk.Checkbutton(advanced, text="Keep the work folder, so the next build is faster",
                    variable=keep_var).grid(row=2, column=1, columnspan=2, sticky="w", pady=(6, 0))

    def show_advanced(show: bool) -> None:
        advanced_button.configure(text=("▾" if show else "▸") + " Advanced options")
        if show:
            advanced.grid(row=10, column=0, columnspan=3, sticky="ew")
        else:
            advanced.grid_remove()

    advanced_button.configure(command=lambda: show_advanced(not advanced.winfo_manager()))
    show_advanced(False)

    buttons = ttk.Frame(frame)
    buttons.grid(row=11, column=0, columnspan=3, sticky="e", pady=(12, 6))
    build_button = ttk.Button(buttons, text="Build", default="active")
    build_button.pack(side="left")
    cancel_button = ttk.Button(buttons, text="Cancel", state="disabled")
    cancel_button.pack(side="left", padx=(8, 0))
    open_button = ttk.Button(buttons, text="Open folder", state="disabled")
    open_button.pack(side="left", padx=(8, 0))

    stage_label = ttk.Label(frame, textvariable=stage_var)
    stage_label.grid(row=12, column=0, columnspan=3, sticky="w")
    bar = ttk.Progressbar(frame, mode="determinate", maximum=1.0)
    bar.grid(row=13, column=0, columnspan=3, sticky="ew", pady=(4, 8))

    log_box = tk.Text(frame, height=7, wrap="word", state="disabled", relief="flat", highlightthickness=1, highlightbackground="#bbb", padx=8, pady=6,
                      font="TkDefaultFont", background=root.cget("background"))
    log_box.grid(row=14, column=0, columnspan=3, sticky="nsew")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=log_box.yview)
    scroll.grid(row=14, column=3, sticky="ns")
    log_box.configure(yscrollcommand=scroll.set)
    frame.rowconfigure(14, weight=1)
    ttk.Label(frame, text=f"v{__version__}", foreground="#888").grid(row=15, column=2, sticky="e")

    def log(line: str) -> None:
        log_box.configure(state="normal")
        log_box.insert("end", line + "\n")
        log_box.see("end")
        log_box.configure(state="disabled")

    log("Details appear here while it builds.")

    # --- validation --------------------------------------------------------------

    def check_game(*_args) -> bool:
        text = game_var.get().strip()
        if not text:
            game_status.set("Pick the folder that contains Gnosia.exe.")
            return False
        try:
            Game(text)
        except (PatcherError, OSError) as exc:
            game_status.set(f"✗ {exc}")
            return False
        game_status.set("✓ Gnosia found")
        return True

    def check_work(*_args) -> bool:
        text = work_var.get().strip()
        path = Path(text)
        problem = work_problem(path) if text and path.is_absolute() else "Pick a folder for the tools and the converted files."
        if not problem:
            try:
                free = free_gb(path)
            except OSError as exc:
                problem = str(exc)
            else:
                if is_work_folder(path):
                    work_status.set(f"✓ Goes on from an earlier build ({free:.0f} GB free)")
                    return True
                if free < DISK_GB:
                    problem = f"About {DISK_GB} GB needed there, {free:.0f} GB free"
        work_status.set(f"✗ {problem}" if problem else f"✓ {free:.0f} GB free, about {DISK_GB} GB needed")
        return not problem

    def check_output(*_args) -> bool:
        text = output_var.get().strip()
        if not text:
            output_status.set("Choose where to save.")
            return False
        if kind_var.get() == ONE:
            output_status.set("")
            return True
        folder = data_folder(Path(text))
        try:
            game = Game(game_var.get().strip())
        except (PatcherError, OSError):
            game = None
        problem = data_folder_problem(folder, game)
        output_status.set(f"✗ {problem}" if problem else f"The game goes to {folder}")
        return not problem

    def check_saves() -> None:
        try:
            folder = pc_saves.find()
            about, bad = pc_saves.read(folder)[1:] if folder else ([], [])
        except OSError as exc:
            folder, about, bad = None, [], [str(exc)]
        saves_found["folder"] = folder if about else None
        saves_box.configure(state="normal" if about else "disabled")
        lines = ["✓ " + "; ".join(about)] if about else []
        lines += [("" if lines else "✗ ") + "Damaged: " + "; ".join(bad)] if bad else []
        saves_status.set("\n".join(lines) or "No saves of the PC game found.")

    game_var.trace_add("write", check_game)
    game_var.trace_add("write", check_output)
    output_var.trace_add("write", check_output)

    def change_kind(*_args) -> None:
        """A VPK to save as, or only a folder to save in."""
        text = output_var.get().strip()
        if text and kind_var.get() == DATA and Path(text).suffix.lower() == ".vpk":
            chosen_name["vpk"] = Path(text).name
            output_var.set(str(Path(text).parent))
        elif text and kind_var.get() != DATA and Path(text).suffix.lower() != ".vpk":
            output_var.set(str(Path(text) / chosen_name["vpk"]))
        check_output()

    kind_var.trace_add("write", change_kind)
    work_var.trace_add("write", check_work)

    # --- build ------------------------------------------------------------------

    def set_busy(busy: bool) -> None:
        build_button.configure(state="disabled" if busy else "normal")
        cancel_button.configure(state="normal" if busy else "disabled")

    def progress(stage: str, done: int, total: int) -> None:
        if cancel_flag.is_set():
            raise Cancelled("Cancelled")
        events.put(("progress", stage, done, total))

    def work(game: str, output: Path, folder: Path, keep: bool, kind: str, saves: Path | None) -> None:
        from .build import build_vpk
        try:
            result = build_vpk(Game(game), output, folder, kind=kind, keep=keep, saves=saves, progress=progress,
                               log=lambda line: events.put(("log", line)), cancelled=cancel_flag.is_set)
            events.put(("done", result))
        except Cancelled:
            events.put(("cancelled",))
        except PatcherError as exc:
            events.put(("error", str(exc)))
        except Exception:
            events.put(("error", traceback.format_exc()))

    def start() -> None:
        if not check_game() or not check_output() or not check_work():
            if not check_work():
                show_advanced(True)
            messagebox.showerror(APP_TITLE, "Check the game folder, where to save and the work folder first.")
            return
        output_text = output_var.get().strip()
        if not output_text:
            messagebox.showerror(APP_TITLE, "Choose where to save.")
            return
        output = Path(output_text)
        kind = kind_var.get()
        if kind != DATA and output.suffix.lower() != ".vpk":
            output = output.with_name(output.name + ".vpk")
            output_var.set(str(output))
        saves = saves_found["folder"] if saves_var.get() else None
        if saves and (problem := pc_saves.problem(saves_folder(output))):
            messagebox.showerror(APP_TITLE, problem)
            return
        there = [p.name for p in (output if kind != DATA else None, data_folder(output) if kind != ONE else None, saves_folder(output) if saves else None) if p and p.exists()]
        if there and not messagebox.askyesno(APP_TITLE, f"{' and '.join(there)} exist{'s' if len(there) == 1 else ''}. Replace {'it' if len(there) == 1 else 'them'}?"):
            return
        cancel_flag.clear()
        stage_label.configure(foreground="")
        set_busy(True)
        open_button.configure(state="disabled")
        log_box.configure(state="normal")
        log_box.delete("1.0", "end")
        log_box.configure(state="disabled")
        worker["output"] = output
        thread = threading.Thread(
            target=work, daemon=True,
            args=(game_var.get().strip(), output, Path(work_var.get().strip()), keep_var.get(), kind, saves),
        )
        worker["thread"] = thread
        thread.start()

    def cancel() -> None:
        cancel_flag.set()
        stage_var.set("Cancelling...")

    build_button.configure(command=start)
    cancel_button.configure(command=cancel)
    open_button.configure(command=lambda: worker["output"] and open_folder(data_folder(worker["output"]).parent))

    def poll() -> None:
        try:
            while True:
                event = events.get_nowait()
                kind = event[0]
                if kind == "progress":
                    _, stage, done, total = event
                    stage_var.set(f"{stage}... {done}/{total}" if total > 1 else f"{stage}...")
                    bar.configure(value=(done / total) if total else 0)
                elif kind == "log":
                    log(event[1])
                elif kind == "done":
                    result = event[1]
                    set_busy(False)
                    bar.configure(value=1.0)
                    if result["vpk"]:
                        stage_var.set(f"Done: {Path(result['vpk']).name} ({result['vpk_bytes'] / (1024 * 1024):.0f} MB)")
                        log(f"VPK ready: {result['vpk']}")
                    else:
                        stage_var.set(f"Done: {DATA_NAME}")
                    if result.get("work"):
                        log(f"Work folder kept in {result['work']}")
                    if result.get("data_folder"):
                        log(f"Data folder ready: {result['data_folder']}")
                        log(f"Next: copy the {DATA_NAME} folder into ux0:data/ on your Vita (it becomes ux0:data/{DATA_NAME}), in place of any older one"
                            + (", then copy the VPK and install it with VitaShell." if result["vpk"] else "."))
                    else:
                        log("Next: copy the VPK to your Vita and install it with VitaShell.")
                    if result.get("saves"):
                        log(f"Saves ready: {result['saves']}. {pc_saves.NOTE} in it says how to copy them.")
                    if result.get("saves_problem"):
                        messagebox.showwarning(APP_TITLE, f"The package is ready, but the saves were not converted:\n{result['saves_problem']}")
                    log("The Vita needs ur0:data/libshacccg.suprx.")
                    open_button.configure(state="normal")
                elif kind == "cancelled":
                    set_busy(False)
                    bar.configure(value=0)
                    stage_var.set("Cancelled.")
                    log("Cancelled; nothing was written. Build goes on from the last finished step.")
                elif kind == "error":
                    set_busy(False)
                    stage_var.set("The build stopped.")
                    stage_label.configure(foreground=RED)
                    log(event[1])
                    log("Press Build to go on from the last finished step.")
                    messagebox.showerror(APP_TITLE, event[1].strip().splitlines()[-1][:400])
        except queue.Empty:
            pass
        root.after(100, poll)

    def on_close() -> None:
        thread = worker["thread"]
        if thread is not None and thread.is_alive():
            if not messagebox.askyesno(APP_TITLE, "A build is running. Stop it and quit?"):
                return
            cancel_flag.set()
            stage_var.set("Stopping...")
            root.update_idletasks()
            thread.join(20)  # so that no compiler is left running
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    check_game()
    check_saves()
    show_advanced(not check_work())  # a problem in there must not stay folded away
    check_output()
    root.after(100, poll)
    root.mainloop()
    return 0
