# Building

To only play the game, take the patcher from the [releases](../../../releases); nothing here is needed. How the port works is in
[FOR_DEVELOPERS.md](FOR_DEVELOPERS.md).

There are two builds:

- **[The patcher](#the-patcher)**, which players run. It makes the package from their copy of the game with tools it downloads itself.
- **[The development build](#the-development-build)**, step by step, for working on the port. It also runs on the PC.

Both need 64-bit Windows, the game (Steam build 20264817) and the setup below. Commands are for PowerShell, from the repository's
folder.

## Setup

### Engine source

The commit is pinned in `port/engine-pin.json`:

```powershell
git clone https://github.com/xob0t/radical.git references/radical
git -C references/radical checkout d149b7dff9545c026ebb72fc88f02559af8bdb39
git -C references/radical apply --whitespace=nowarn ../../port/patches/radical-pc-build.patch
git -C references/radical apply --whitespace=nowarn ../../port/patches/radical-unity-2019.4-calls.patch

git clone https://github.com/takuma-komatsu/dn2cpp references/radical/work/dn2cpp
git -C references/radical/work/dn2cpp checkout 8c1bb5ac8ea9f3ff2e1105a7b20361c97f513c78
git -C references/radical/work/dn2cpp apply --whitespace=nowarn ../../tools/dn2cpp-radical/dn2cpp-radical.patch

# Only its licence is used, by packaging/build_kit.py
git clone https://github.com/xob0t/superhot-radical.git references/superhot-radical
```

### Tools

The C# compiler of the .NET Framework 4, which comes with Windows, is used too.

The scripts look for these in one folder. Name it in `GNOSIA_TOOLING`; without it they use the `.tooling` folder of a
`blasphemous_to_psvita` checkout beside this one.

| In the tools folder | What |
|---|---|
| `gcc/mingw64` | MinGW-w64 GCC 15.2.0 (WinLibs, UCRT), with Ninja and ccache |
| `vitasdk` | VitaSDK, the snapshot that `vita_patcher/toolchain.py` pins |
| `dotnet11` | .NET 11 SDK |
| `kit/mono.cecil-0.11.6-net40`, `kit/mono.cecil-0.11.6` | `Mono.Cecil.dll` 0.11.6: the .NET Framework 4.0 one, and the one the patcher's kit carries |
| `kit/nuget-local` | `mono.cecil.0.11.6.nupkg` |
| `venv` | Python 3.11 with `unitypy` 1.25.4, `tpk_ar` 0.2.4, `etcpak`, `texture2ddecoder`, `lz4`, `pillow`, `cmake` and `ninja` |
| `pylib` | NumPy |
| `cache/fetch` | The libraries Radical's CMake files fetch, as `<name>-<hash>` folders. Configuring the PC engine puts them in `%LOCALAPPDATA%\radical\fetch`; copy them from there |

In this repository's own `.tooling` (ignored by git):

| Folder | What |
|---|---|
| `.tooling/zig` | The contents of the `ziglang` 0.17.1 Python package: its Clang and LLD compile the game's code |
| `.tooling/vita3k` | Vita3K, for the shader cache and test runs. In its `config.yml`, `pref-path` is this repository's `work/vita3k-fs`; it needs the firmware, and `libshacccg.suprx` in `ur0/data` there |

```powershell
$env:GNOSIA_TOOLING = "<tools folder>"
$py = "$env:GNOSIA_TOOLING\venv\Scripts\python.exe"
```

## The development build

Results go to `work/`, which git ignores. Each script's options are at the top of its file.

### On the PC

```powershell
# Type data for this Unity version
& $py -I references/radical/tools/typetrees/gen_schema.py 2019.4.17f1 --out references/radical/work/typetrees

# The engine: configure once, then build
$env:PATH = "$env:GNOSIA_TOOLING\gcc\mingw64\bin;$env:GNOSIA_TOOLING\venv\Scripts;$env:PATH"
cmake -S references/radical -B references/radical/build -G Ninja -DCMAKE_BUILD_TYPE=Release
& $py -I port/engine.py

# The game's data and code
& $py -I port/data.py "<game folder>\Gnosia_Data" work/player/Gnosia_Data
& $py -I port/build.py --game "<game folder>"

# Run it, hidden and silent, for a fixed number of frames
& $py -I port/run.py first --frames 600 --shots 599
```

The log, screenshots and saves of a run are in `work/runs/<name>`.

### For the Vita

It needs the data and engine from the steps above.

```powershell
# Shaders
& $py -I port/shaders/extract.py work/player/Gnosia_Data work/shaders
& $py -I port/shaders/translate.py work/shaders work/shaders/cg

# Optional: a shader cache, compiled in Vita3K. It is for your own tests only and is never shipped
& $py -I port/vita.py probe
& $py -I port/vita3k.py shaders

# The game's code as C++, then the package
& $py -I port/build.py --game "<game folder>" --arch armv7 repair link il2cpp package
& $py -I port/vita.py game

# Textures and the data folder
& $py -I port/textures.py work/player/Gnosia_Data work/textures
& $py -I port/stage.py work/player/Gnosia_Data work/textures work/vita3k-fs/ux0/radical-data/gnosia/Data
```

The package is `work/vita-game/radical_vita_game.vpk`. It has no LiveArea pictures or trophies; the patcher adds those. The number of
compilers at once is `RADICAL_BUILD_JOBS` for `port/build.py` and `-j` for `port/vita.py`.

Run it in Vita3K:

```powershell
& $py -I port/vita3k.py game first --frames 600
```

Or on a Vita with vitacompanion running:

```powershell
& $py -I port/console.py <address> install
& $py -I port/console.py <address> data
& $py -I port/console.py <address> game first --frames 1200
```

Installing needs room on the card for a second copy of the package.

To test an engine-only package, name it after `install`, and send its folder with `card <gnosia_vita folder>` in place of `data`.

## The patcher

`vita_patcher/` is the window and command line, in plain Python. It carries `vita_patcher/kit.zip`: Radical's source with our
changes, the engine compiled for the Vita, our scripts, and the .NET tools with our passes. The kit isn't in the repository, so it
is made first.

On the player's PC it unpacks the kit into a work folder, downloads Python, .NET, VitaSDK, Zig and the Python packages (each pinned by
size and hash), and runs `port/patch.py` there. Each finished step leaves a stamp, so a stopped build goes on where it was.

### The kit

`packaging/build_kit.py` compiles the stand-ins against the game's libraries, which `port/build.py` leaves in
`work/recovered/rewind`. So run the PC build's code step first. Then:

```powershell
& $py -I -X utf8 packaging/build_kit.py
```

It refuses to finish if a file of the game's (but the LiveArea pictures), Unity's or Sony's got in. It also writes
`THIRD_PARTY_LICENSES.txt`. **Make the kit again after a change to `port/` or to the engine.**

With the kit made, the patcher runs from source with Python 3.11.4 or newer:

```powershell
python -m vita_patcher
python -m vita_patcher scan --game "<game folder>"
python -m vita_patcher build --game "<game folder>" [--output <file.vpk>] [--with-data-folder | --data-only] [--with-saves]
python -m vita_patcher saves [<save folder>] [--output <folder>]
```

`--work <folder> --keep-work` keeps the tools and converted data for the next build. The work folder needs a short path without spaces,
and about 6 GB.

### The engine-only package

`--with-data-folder` makes a VPK without the game's code, shaders or data, which are all in the `gnosia_vita` folder. `port/patch.py`
refuses to write it with anything else inside. `--data-only` makes just the folder, for players who have that VPK already.

Both halves carry a number made from the engine's headers and `port/vita/split.json`. If it differs, the game shows a message and
ends. **Raise `FORMAT` in `port/vita/split.py` when a change leaves an older half unusable without touching a header.** Every new number
means that players need a new VPK and a new data folder, so mention it in the release.

After a change to the engine or dn2cpp that a link of the two halves complains about, write the list of shared functions again from
a finished one-file build:

```powershell
python port/vita/split.py lists <build folder> <VitaSDK folder>
```

### The program and the release archive

This needs Python 3.11.4 or newer with Tkinter (python.org's installer includes it). The script makes a virtual environment and
installs PyInstaller in it:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

`-Python <python.exe>` picks another Python, `-Venv <folder>` another environment. The results are in `packaging/dist/`:
`GnosiaVitaPatcher.exe` and `GnosiaVitaPatcher-<version>-windows-x64.zip`, which is what goes on the releases page. Raise
`__version__` in `vita_patcher/__init__.py` for each release.

`packaging/lock_wheels.py` renews the list of pinned Python packages.

## Tests

```powershell
python -m unittest discover tests
```
