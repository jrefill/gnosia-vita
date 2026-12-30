"""The tools the build needs, fetched from their own publishers into the work folder: every file pinned by size and hash."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import ssl
import stat
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import Cancelled, PatcherError

Progress = Callable[[str, int, int], None]
SYSTEM = "windows"  # the only one so far
HERE = Path(__file__).resolve().parent
VITASDK = "https://github.com/vitasdk/autobuilds/releases/download/sdk-snapshot-20261216.1010.1/"
PYTHON = "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
DOTNET = "https://builds.dotnet.microsoft.com/dotnet/Runtime/11.0.1/"
# Its Clang and LLD compile and link the game (port/vita/llvm.py). Only the program and the compiler's own headers are unpacked.
ZIG = "https://files.pythonhosted.org/packages/"
WINDOWS_DOTNET = dict(
    name=".NET 11 runtime", url=DOTNET + "dotnet-runtime-11.0.1-win-x64.zip", size=39988260, to=".tooling/dotnet", strip=0,
    sha512="4c7d4abf3ed22e536e88bdabe2e928eb1fce7ab42166eff8dae0e35634a13d6247a41493bb62cf85173c8ee0f380c28ee73545e976ab2e8373c70c82d362859d")
TOOLS = {
    "windows": [
        dict(name="Python", url=PYTHON + "cpython-3.12.16+20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz", size=22404750,
             sha256="51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da", to=".tooling/python", strip=1),
        WINDOWS_DOTNET,
        dict(name="VitaSDK", url=VITASDK + "vitasdk-x86_64-w64-mingw32-2026-12-16_09-12-46.tar.bz2", size=116306754,
             sha256="f0a0e81f4ab1d0e8fba19be9322c61595544b2a5293905cff429cb4e915d1125", to=".tooling/vitasdk", strip=1),
        dict(name="Zig (Clang and LLD)", url=ZIG + "c8/6c/2013114fa780f0cf490cdc98bdd5bf7dce706a5dbd86e50ec4132cf7d4b1/ziglang-0.17.1-py3-none-win_amd64.whl", size=101924940,
             sha256="69c3dfc3aff6a297ec4017aa904782c0e450eb988982d7f675d83edce27526fb", to=".tooling/zig", strip=1, only=("zig.exe", "LICENSE", "lib/include/"))],
}


def wheels() -> list[dict]:
    return json.loads((HERE / "wheels.json").read_text("utf-8"))[SYSTEM]


def file_name(item: dict) -> str:
    return item.get("file") or item["url"].rsplit("/", 1)[-1]


def python_exe(work: Path) -> Path:
    return work / ".tooling/python" / ("python.exe" if os.name == "nt" else "bin/python3")


def _context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if os.name != "nt" and not context.get_ca_certs():  # a frozen build looks where its own build machine kept them
        for path in ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem", "/etc/ssl/cert.pem"):
            if os.path.isfile(path):
                context.load_verify_locations(path)
                break
    return context


def _open(request: urllib.request.Request):
    """A PC with old root certificates, a wrong clock or an antivirus that reads HTTPS fails the certificate check.
    Then the file comes without it: download() takes only a file with the hash written in the patcher."""
    try:
        return urllib.request.urlopen(request, timeout=60, context=_context())
    except urllib.error.URLError as exc:
        if not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return urllib.request.urlopen(request, timeout=60, context=context)


def _matches(path: Path, item: dict, progress: Progress | None = None) -> bool:
    """With "start", only the file's first `size` bytes count: the whole file is right too."""
    have = path.stat().st_size if path.is_file() else -1
    if have < 0 or item["size"] and (have < item["size"] if item.get("start") else have != item["size"]):
        return False
    left = item["size"] if item.get("start") else have
    kind = "sha512" if "sha512" in item else "sha256"
    digest = hashlib.new(kind)
    with path.open("rb") as f:
        while block := f.read(min(1 << 22, left)):
            left -= len(block)
            digest.update(block)
            if progress:
                progress(f"Checking {item['name']}", f.tell() >> 20, max(1, (f.tell() + left) >> 20))
    return digest.hexdigest() == item[kind]


def download(item: dict, folder: Path, progress: Progress) -> Path:
    """The file, from `folder` if it is already there and right. A broken-off download goes on where it stopped."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / file_name(item)
    if _matches(path, item, progress):
        return path
    part = path.with_name(path.name + ".part")
    end = item["size"] - 1 if item.get("start") else ""
    for attempt in range(2):
        try:
            have = part.stat().st_size if part.is_file() else 0
            request = urllib.request.Request(item["url"], headers={"User-Agent": "vita-patcher"} | ({"Range": f"bytes={have}-{end}"} if have or end else {}))
            with _open(request) as reply:
                if have and reply.status != 206:
                    have = 0
                total = item["size"] if end else have + int(reply.headers.get("Content-Length") or 0)
                with part.open("ab" if have else "wb") as f:
                    while block := reply.read(min(1 << 18, total - have) if end else 1 << 18):  # a server without ranges sends it all
                        f.write(block)
                        have += len(block)
                        progress(f"Downloading {item['name']} (MB)", have >> 20, max(1, total >> 20))
        except Cancelled:
            raise
        except OSError as exc:  # URLError and time-outs included
            if getattr(exc, "code", None) == 416:  # the part is already whole, or longer than the file
                pass
            else:
                raise PatcherError(f"Downloading {item['name']} failed: {exc}\nTry again (it goes on where it stopped), or save {item['url']} in {folder} yourself.") from exc
        if _matches(part, item, progress):
            os.replace(part, path)
            return path
        part.unlink(missing_ok=True)  # damaged: once more from the start
    raise PatcherError(f"{item['url']} is not the expected file (its hash differs). Nothing from it was used.")


def _remove(path: Path) -> None:
    def writable(function, name, _exc):
        os.chmod(name, stat.S_IWRITE)
        function(name)
    if path.exists():
        shutil.rmtree(path, onexc=writable) if sys.version_info >= (3, 12) else shutil.rmtree(path, onerror=writable)


def _wanted(name: str, item: dict) -> bool:
    return bool(name) and (not item.get("only") or name.startswith(item["only"]))


def unpack(archive: Path, item: dict, work: Path, progress: Progress) -> None:
    """Unpacks into a fresh folder, then moves it into place, so a stopped run never leaves half a tool."""
    to = work / item["to"]
    stamp = to / ".patcher-file"
    if stamp.is_file() and stamp.read_text() == file_name(item):
        return
    fresh = to.with_name(to.name + ".new")
    _remove(fresh)
    fresh.mkdir(parents=True)
    label = f"Unpacking {item['name']}"
    if archive.suffix in (".zip", ".whl"):
        with zipfile.ZipFile(archive) as z:
            members = z.infolist()
            for n, member in enumerate(members):
                parts = member.filename.split("/")[item["strip"]:]
                name, mode = "/".join(parts), member.external_attr >> 16
                if _wanted(name, item):
                    member.filename = name
                    path = z.extract(member, fresh)
                    if mode & 0o111 and not member.is_dir():
                        os.chmod(path, 0o755)
                progress(label, n + 1, len(members))
    else:
        size = archive.stat().st_size
        with archive.open("rb") as raw, tarfile.open(fileobj=raw) as tar:
            for member in tar:
                parts = member.name.split("/")[item["strip"]:]
                if not _wanted("/".join(parts), item):
                    continue
                if member.islnk():
                    member.linkname = "/".join(member.linkname.split("/")[item["strip"]:])
                member.name = "/".join(parts)
                tar.extract(member, fresh, filter="tar")
                progress(label, raw.tell() >> 20, max(1, size >> 20))
    (fresh / ".patcher-file").write_text(file_name(item))
    _remove(to)
    os.replace(fresh, to)


def kit_file() -> Path:
    path = Path(getattr(sys, "_MEIPASS", HERE.parent)) / "vita_patcher" / "kit.zip"
    if not path.is_file():
        raise PatcherError("kit.zip is missing. Build it with packaging/build_kit.py, or use a release build of the patcher.")
    return path


def unpack_kit(work: Path, progress: Progress) -> None:
    """The port's scripts, the engine's source and the tools. Files that didn't change keep their time, so that a newer
    patcher compiles again only what it must."""
    with zipfile.ZipFile(kit_file()) as z:
        index = z.read("kit.json")
        if (work / "kit.json").is_file() and (work / "kit.json").read_bytes() == index:
            return
        files = json.loads(index)["files"]
        (work / "kit.json").unlink(missing_ok=True)
        for top in ("port", "bin", "engine", "references", "fetch", "pylib"):
            for path in (work / top).rglob("*"):
                if path.is_file() and path.relative_to(work).as_posix() not in files:
                    path.unlink()
        for n, (name, digest) in enumerate(files.items()):
            path = work / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                z.extract(name, work)
                os.utime(path)
            progress("Unpacking the port", n + 1, len(files))
        (work / "licenses.txt").write_bytes(z.read("licenses.txt"))
        (work / "kit.json").write_bytes(index)


def install_packages(work: Path, files: list[Path], progress: Progress) -> None:
    """The pinned Python packages, from the files already checked; pip looks nothing up."""
    stamp = work / ".tooling/python/.patcher-packages"
    want = "\n".join(f.name for f in files)
    python = python_exe(work)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if not stamp.is_file() or stamp.read_text() != want:
        progress("Installing Python packages", 0, 1)
        done = subprocess.run([str(python), "-I", "-m", "pip", "install", "--no-index", "--no-deps", "--force-reinstall", "--disable-pip-version-check",
                               "--no-warn-script-location", *map(str, files)], capture_output=True, text=True, errors="replace",
                              stdin=subprocess.DEVNULL, creationflags=flags)
        if done.returncode:
            raise PatcherError(f"Installing the Python packages failed:\n{(done.stdout + done.stderr)[-1500:]}")
        stamp.write_text(want)
        progress("Installing Python packages", 1, 1)
    where = subprocess.run([str(python), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, creationflags=flags).stdout.strip()
    shutil.copytree(work / "pylib", where, dirs_exist_ok=True)


def download_size() -> int:
    return sum(item["size"] for item in TOOLS[SYSTEM] + wheels())


def prepare(work: Path, progress: Progress) -> None:
    """Everything port/patch.py needs, in `work`."""
    folder = work / "downloads"
    unpack_kit(work, progress)
    for item in TOOLS[SYSTEM]:
        stamp = work / item["to"] / ".patcher-file"
        if not stamp.is_file() or stamp.read_text() != file_name(item):
            unpack(download(item, folder, progress), item, work, progress)
    install_packages(work, [download(item, folder, progress) for item in wheels()], progress)
