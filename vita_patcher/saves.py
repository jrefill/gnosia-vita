"""Puts the PC game's saves in a folder ready to copy to the Vita. The PC saves are only read, never changed.

The port reads the PC game's files as they are, so they are copied; each is opened first, so that a damaged one is noticed here.
The keyboard's bindings stay behind. The Vita's own save folder has to be moved away, not merged: the game lists the older
points of a slot (slotN/past) from the files it finds, and would mix two playthroughs."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Callable

from . import PatcherError

SLOTS = 3
FOLDER = "gnosia_saves"  # beside the VPK; it holds the save folder for the Vita
NOTE = "READ ME.txt"  # also tells that the folder is ours to replace
VITA = "ux0:data/radical/Gnosia/"
WINDOWS = "AppData/LocalLow/PLAYISM/Gnosia/save"
HOW = f"""With the game closed on the Vita, in VitaShell:
1. Open {VITA}
   (Start the game once if that folder isn't there yet.)
2. If it has a folder named save, rename it, for example to save_old.
   Don't copy over it: two playthroughs would get mixed.
3. Copy the save folder from here into {VITA}
To go back, delete save there and rename save_old to save.
"""


def _tables():
    box, p, q = [0] * 256, 1, 1
    while True:
        p = p ^ (p << 1) & 255 ^ (27 if p & 128 else 0)
        for s in (1, 2, 4):
            q ^= q << s & 255
        if q & 128:
            q ^= 9
        x = q | q << 8
        box[p] = (q ^ x >> 7 ^ x >> 6 ^ x >> 5 ^ x >> 4) & 255 ^ 99
        if p == 1:
            break
    box[0] = 99

    def times(a: int, b: int) -> int:
        r = 0
        while b:
            r ^= a if b & 1 else 0
            a, b = a << 1 ^ (283 if a & 128 else 0), b >> 1
        return r
    return box, [box.index(i) for i in range(256)], [[times(i, k) for i in range(256)] for k in (14, 11, 13, 9)]


def _aes_cbc(data: bytes, key: bytes, start: bytes) -> bytes:
    """AES-128 decryption; Python itself has none."""
    box, unbox, (m14, m11, m13, m9) = _tables()
    keys, c = list(key), 1
    while len(keys) < 176:
        t = keys[-4:]
        if len(keys) % 16 == 0:
            t = [box[t[1]] ^ c, box[t[2]], box[t[3]], box[t[0]]]
            c = c << 1 ^ (283 if c & 128 else 0)
        keys += [a ^ b for a, b in zip(keys[-16:-12], t)]
    out, last = bytearray(), start
    for at in range(0, len(data), 16):
        block = data[at:at + 16]
        s = [a ^ b for a, b in zip(block, keys[160:])]
        for n in range(144, -1, -16):
            s = [unbox[s[(i - 4 * (i % 4)) % 16]] ^ keys[n + i] for i in range(16)]
            if n:
                s = [x for i in (0, 4, 8, 12) for a, b, c, d in (s[i:i + 4],) for x in (
                    m14[a] ^ m11[b] ^ m13[c] ^ m9[d], m9[a] ^ m14[b] ^ m11[c] ^ m13[d], m13[a] ^ m9[b] ^ m14[c] ^ m11[d], m11[a] ^ m13[b] ^ m9[c] ^ m14[d])]
        out += bytes(a ^ b for a, b in zip(s, last))
        last = block
    return bytes(out)


def decode(data: bytes) -> dict:
    """A save file's values; ValueError if it is damaged. The game encrypts a zipped .NET string of JSON."""
    if not data or len(data) % 16:
        raise ValueError("wrong length")
    made = hashlib.pbkdf2_hmac("sha1", b"Playyyism", b"Re65zxBa", 1000, 32)
    plain = _aes_cbc(data, made[:16], made[16:])
    if not 1 <= plain[-1] <= 16 or plain[-plain[-1]:] != plain[-1:] * plain[-1]:
        raise ValueError("wrong end")
    try:
        text = gzip.decompress(plain[:-plain[-1]])
    except Exception as e:  # zlib.error, EOFError, OSError
        raise ValueError(f"it can't be unpacked ({e})") from None
    at, size, shift = 22, 0, 0
    if text[:22] != bytes.fromhex("0001000000ffffffff01000000000000000601000000"):
        raise ValueError("not a save of this game")
    while True:
        size |= (text[at] & 127) << shift
        shift, at = shift + 7, at + 1
        if text[at - 1] < 128:
            break
    if len(text) != at + size + 1:
        raise ValueError("cut short")
    value = json.loads(text[at:-1].decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("not a save of this game")
    return value


def find() -> Path | None:
    """The installed game's save folder, if it has a used slot."""
    folder = Path(os.environ.get("USERPROFILE") or Path.home()) / WINDOWS
    return folder if used(folder) else None


def used(folder: Path) -> list[int]:
    return [n for n in range(SLOTS) if (folder / f"slot{n}/auto.data").is_file()]


def pick(folder: Path) -> Path:
    """The save folder at, or just below, one the player named."""
    for f in (folder, folder / "save"):
        if used(f):
            return f.resolve()
    raise PatcherError(f"No Gnosia saves in {folder}. Name the folder that holds slot0.")


def read(folder: Path) -> tuple[dict[str, bytes], list[str], list[str]]:
    """(the files to copy, a line on each slot, what is damaged and left out). Everything is opened before anything is written."""
    files, about, bad = {}, [], []

    def load(name: str) -> dict | None:
        try:
            data = (folder / name).read_bytes()
            value = decode(data)
        except FileNotFoundError:
            return None
        except (ValueError, IndexError, OSError) as e:
            bad.append(f"{name}: {e}")
            return None
        files[name] = data
        return value

    for n in used(folder):
        before = len(bad)
        now = load(f"slot{n}/auto.data")
        load(f"slot{n}/0100.data")  # the loop's start, for Restart
        if len(bad) > before or now is None:  # half a slot is worse than none
            files = {k: v for k, v in files.items() if not k.startswith(f"slot{n}/")}
            bad.append(f"slot {n + 1} is left out")
            continue
        about.append(f"Slot {n + 1}: {now.get('takashiName', '')}, loop {now.get('loop', '?')}, day {now.get('day', '?')}")
        for f in sorted((folder / f"slot{n}/past").glob("*.data")):
            load(f"slot{n}/past/{f.name}")
    # The options and the list of used slots. The list must fit the slots; without the file the game makes a new one from them.
    setting = load("setting/setting.data")
    if setting is not None:
        listed = setting.get("usedSlot")
        if listed != [any(k.startswith(f"slot{n}/") for k in files) for n in range(SLOTS)]:
            del files["setting/setting.data"]
            bad.append("setting/setting.data doesn't fit the slots and is left out: the Vita starts with its own options")
    return files, about, bad


def problem(out: Path) -> str:
    if out.exists() and not (out / NOTE).is_file() and (not out.is_dir() or any(out.iterdir())):
        return f"{out} exists and wasn't made by this patcher. Save somewhere else."
    return ""


def convert(source: Path, out: Path, log: Callable[[str], None] = print) -> bool:
    """Writes `out`/save and how to copy it; False if something damaged was left out."""
    source, out = source.resolve(), out.resolve()
    if source == out or source in out.parents or out in source.parents:
        raise PatcherError("The folder for the Vita's saves can't be in or around the PC game's own.")
    if text := problem(out):
        raise PatcherError(text)
    files, about, bad = read(source)
    if not about:
        raise PatcherError("\n".join(["There is no usable save.", *bad]))
    log(f"Reading the saves in {source}")
    for line in [*about, *(f"Damaged: {b}" for b in bad)]:
        log(f"  {line}")
    out.mkdir(parents=True, exist_ok=True)
    (out / NOTE).write_text(HOW, "utf-8", newline="\r\n")
    if (out / "save").exists():
        shutil.rmtree(out / "save")
    for name, data in files.items():
        path = out / "save" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for n in used(out / "save"):
        (out / f"save/slot{n}/past").mkdir(exist_ok=True)
    return not bad
