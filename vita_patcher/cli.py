from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import PatcherError, __version__


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vita_patcher", description="Turns your own copy of Gnosia (PC) into a PS Vita package.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("gui", help="open the patcher window (the default with no command)")
    build = commands.add_parser("build", help="build the package")
    build.add_argument("--game", type=Path, required=True, help="the folder with Gnosia.exe")
    build.add_argument("--output", type=Path, help="VPK file to write (default: gnosia.vpk in the current folder); with --data-only, the folder to write in")
    kinds = build.add_mutually_exclusive_group()
    kinds.add_argument("--with-data-folder", action="store_true",
                       help="small VPK + data folder: the game goes to a gnosia_vita folder beside the VPK, to copy into ux0:data/ (default: all in the VPK)")
    kinds.add_argument("--data-only", action="store_true", help="only that folder, when the small VPK is installed already")
    build.add_argument("--work", type=Path, help="work folder; a short path without spaces, on a drive with 6 GB free")
    build.add_argument("--jobs", type=int, default=0, help="compilers to run at once (default: by memory and processors)")
    build.add_argument("--keep-work", action="store_true", help="keep the work folder (tools, converted data) when done")
    build.add_argument("--with-saves", action="store_true", help="also prepare the PC game's saves for the Vita, in a gnosia_saves folder beside the package")
    saves = commands.add_parser("saves", help="only prepare the PC game's saves for the Vita, without building anything")
    saves.add_argument("source", nargs="?", type=Path, help="the save folder, the one with slot0 (default: the installed game's)")
    saves.add_argument("--output", type=Path, default=Path("gnosia_saves"), help="folder to write (default: gnosia_saves in the current folder)")
    scan = commands.add_parser("scan", help="check an installation and what a build would use, without downloading anything")
    scan.add_argument("--game", type=Path, required=True)
    commands.add_parser("self-check", help="check that this copy of the patcher is whole")
    return parser


def _console_progress():
    last: list = [None, -1]

    def report(stage: str, done: int, total: int) -> None:
        step = 10 * done // total if total else 0
        if [stage, step] != last:
            print(f"  {stage}" + (f": {done}/{total}" if total else ""), file=sys.stderr, flush=True)
            last[:] = [stage, step]
    return report


def self_check() -> dict:
    import hashlib
    import zipfile
    from . import toolchain
    with zipfile.ZipFile(toolchain.kit_file()) as z:
        files = json.loads(z.read("kit.json"))["files"]
        for name, digest in files.items():
            if hashlib.sha256(z.read(name)).hexdigest() != digest:
                raise PatcherError(f"{name} in this patcher is damaged. Download it again.")
    toolchain._context()
    return {"version": __version__, "kit_files": len(files), "packages": len(toolchain.wheels()), "download_mb": toolchain.download_size() // 10**6}


def _saves(folder: Path | None = None) -> Path:
    from . import saves
    found = saves.pick(folder) if folder else saves.find()
    if not found:
        raise PatcherError("No saves of the PC game found. Name their folder with the saves command.")
    return found


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command in (None, "gui"):
        from .gui import run
        return run()
    from .build import DATA, ONE, SPLIT, Game, build_vpk, default_jobs, default_output, default_work, free_gb
    try:
        if args.command == "self-check":
            result = self_check()
        elif args.command == "saves":
            from . import saves
            whole = saves.convert(_saves(args.source), args.output, lambda line: print(line, file=sys.stderr))
            print(f"How to copy it to the Vita: {args.output / saves.NOTE}", file=sys.stderr)
            result = {"saves": str(args.output.resolve()), "complete": whole}
        else:
            game = Game(args.game)
            if args.command == "scan":
                work = default_work(game)
                result = {"game": str(game.data), "output": str(default_output(game)),
                          "work": str(work), "work_free_gb": round(free_gb(work)), "jobs": default_jobs()}
            else:
                saves = _saves() if args.with_saves else None  # not found: said now, not after the build
                result = build_vpk(game, args.output or (default_output(game).parent if args.data_only else default_output(game)), args.work or default_work(game),
                                   kind=DATA if args.data_only else SPLIT if args.with_data_folder else ONE, jobs=args.jobs, keep=args.keep_work, saves=saves,
                                   progress=_console_progress(), log=lambda line: print(line, file=sys.stderr, flush=True))
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except PatcherError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped. The same command goes on from the last finished step.", file=sys.stderr)
        return 130
