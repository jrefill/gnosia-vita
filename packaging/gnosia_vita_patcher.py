"""Entry point of the packaged patcher: the window with no arguments, the
command line (vita_patcher's commands) with them."""
import os
import sys


def _attach_console() -> None:
    # The Windows build is a windowed app; when started from a terminal with
    # arguments, write to that terminal instead of nowhere.
    if os.name != "nt" or sys.stdout is not None:
        return
    try:
        import ctypes
        if ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
            sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace")
            return
    except Exception:
        pass
    sys.stdout = open(os.devnull, "w")
    sys.stderr = open(os.devnull, "w")


def _restore_library_path() -> None:
    # On Linux the one-file build points LD_LIBRARY_PATH at its own libraries;
    # the system's FFmpeg, browser and file manager must not load those.
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if original:
            os.environ["LD_LIBRARY_PATH"] = original
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)


if __name__ == "__main__":
    _restore_library_path()
    if len(sys.argv) > 1:
        _attach_console()
    from vita_patcher.cli import main
    sys.exit(main())
