# For developers

How the port works, what is in the game, and what to know before you change something. To build it, see
[BUILDING.md](BUILDING.md).

## Contents

1. [The stack in one page](#1-the-stack-in-one-page)
2. [What is in the game](#2-what-is-in-the-game)
3. [Data](#3-data)
4. [Code](#4-code)
5. [Shaders](#5-shaders)
6. [Textures, fonts and sound](#6-textures-fonts-and-sound)
7. [Input and touch](#7-input-and-touch)
8. [Saves](#8-saves)
9. [Language](#9-language)
10. [Trophies](#10-trophies)
11. [LiveArea](#11-livearea)
12. [Performance on the Vita](#12-performance-on-the-vita)
13. [Testing](#13-testing)
14. [Known gaps](#14-known-gaps)
15. [Rules](#15-rules)
16. [Other ways to play it on a Vita](#16-other-ways-to-play-it-on-a-vita)

## 1. The stack in one page

```
Gnosia_Data (2019.4) ─► unpack bundles into Resources ─► texture pack, data folder ──┐
Managed/*.dll (Mono) ─► passes, stand-ins ─► dn2cpp ─► C++ ─► Clang, LLD ─► eboot.bin ├─► VPK
Direct3D 11 shaders ──► Cg, compiled on the console by libshacccg ───────────────────┘
```

- **[Radical](https://github.com/xob0t/radical)** loads Unity's own data files and reimplements the engine natively. It is not
  Unity, so a Unity behaviour the game relies on may be missing or slightly different.
- **[dn2cpp](https://github.com/takuma-komatsu/dn2cpp)** turns .NET code into C++. Nothing is compiled or interpreted on the
  console: what isn't compiled in doesn't exist.
- **The data and code stay Unity 2019.4.** Unity 2018.2 was the last version that could build for the Vita, but Radical reads the
  newer data directly. Where 2019.4 has another name for an engine call, `port/patches/` adds it to Radical.
- **Everything also runs on Windows**, in `radical.exe`. Most bugs are easier to find there.

| Part | Does |
|---|---|
| `port/data.py` | Copies the game data, unpacks the bundles, lists their 1,124 assets under Resources |
| `port/pack/` | What is changed, stubbed or replaced in the game's assemblies |
| `port/build.py` | Turns the game's code into C++, and compiles it for the PC |
| `port/shaders/` | Reads, translates and checks the shaders |
| `port/textures.py`, `buttons.py`, `language.py` | The texture pack, with the Vita's button symbols and the language option |
| `port/stage.py` | The Vita's data folder |
| `port/vita.py`, `port/vita/` | The Vita build: Clang and LLD for the game's code, GCC for the engine |
| `port/trophies.py`, `port/livearea.py` | Trophy pack, LiveArea pictures |
| `port/run.py`, `port/vita3k.py`, `port/console.py` | Run it on the PC, in Vita3K, on a Vita |
| `port/patches/` | Our changes to the pinned Radical (`port/engine-pin.json`) |
| `port/vita/split.py`, `split_*.c` | The program in two halves: the engine, and the game's code as a module |
| `port/patch.py`, `port/ready.py` | The build on the player's PC, and the engine compiled ahead for it |
| `vita_patcher/`, `packaging/` | The patcher, and what makes it |
| `tools/` | Inventory, memory, scenario and screenshot tools |

## 2. What is in the game

| Area | Finding | Meaning |
|---|---|---|
| Engine | Unity 2019.4.17f1, Mono | Real .NET code, nothing to recover |
| Scenes | One (`level0`), 69 GameObjects | The UI is mostly built from code |
| Game code | `Assembly-CSharp`, 347 top-level types; the story is C# (`gnosia.*Scenario`) | Much generated C++, no script language to port |
| Rendering | uGUI, TextMeshPro, 13 SpriteRenderers, 8 cameras, seven 1280x720 render textures | 2D only |
| Shaders | 9: two TMP SDF, TMP Sprite, a skybox, 5 small ones | Small job |
| Sound | Unity audio, Vorbis: 28 music tracks, 99 effects | No FMOD |
| Video | None | |
| Middleware | Rewired, Addressables 1.16.15, SharpZipLib, LitJson | Addressables and Rewired need stand-ins |
| Native calls | Steam (903 imports), GOG Galaxy (1,121), Rewired (620) | Stubbed |
| Size | 790 MB for three languages | |

`tools/inventory.py` reads every object to its last byte with the 2019.4.17f1 layouts, all 5,098 of them.

## 3. Data

The game's only use of Addressables is `LoadAssetsAsync`, for lists of `Texture2D` and `AudioClip`. So the bundles are unpacked when the
data is converted, each asset is listed as the Resources entry `aa/<label>/<name>`, and `compat/addressables` answers the call
with `Resources.LoadAll("aa/<label>")`. Addressables itself isn't ported.

`port/stage.py` then leaves out the .NET assemblies and the pictures that the texture pack holds.

## 4. Code

`port/pack/pack.json` lists each assembly with its passes (Mono.Cecil, on copies of the assemblies) or its replacement.

| Pass | Does |
|---|---|
| `Platform` | Steam and Galaxy do nothing, and "Steam is ready" is always true, as the game quits otherwise. Removes the game's finalizers: Unity ignores what they throw, here it would end the program |
| `Redirect` | Sends calls that dn2cpp has no equivalent for, such as LitJson's number and date conversions, to `GnosiaCompat` |
| `Saving` | Sends the slow steps of writing a save to `GnosiaCompat.SaveText` |
| `LanguageRow` | The language option |
| `Trophies` | Sends achievements to `GnosiaCompat.Trophies` |
| `Scenarios` | Starts chosen scenarios, for tests |

- `Rewired_Windows` is a one-method stand-in; Rewired reads Unity's input instead.
- Only reachable code is kept (`--dn2cpp-no-root-all`). **A type that is only found by name must be listed in
  `port/pack/preserve.txt`.**
- Clang and GCC objects are linked together, so both must lay out data the same way. `port/abi_pc.cpp` and `port/vita/abi.cpp`
  check that in each build.
- On the PC, Clang needs `-mllvm -profile-guided-section-prefix=false`, or the linker finds functions twice.
- LLD can't read the default linker script of VitaSDK's ld. `port/vita/vita-lld.ld` has the same sections and addresses.

**The two halves.** In a one-file package the engine and the game's code are one program. With a data folder they are linked apart:
`eboot.bin` in the VPK is the engine alone, and `game.suprx` in `ux0:data/gnosia_vita/` has the game's code and dn2cpp's runtime.
The engine loads the module before `main()`, and each half gives the other a table of functions, named in
`port/vita/split.json`. The module has no C library of its own: memory, threads and exceptions are the engine's.

What the patches add to Radical: names of 2019.4 engine calls, keyboard events (`UnityEngine.Event`, which the name field reads),
the Vita's own keyboard (`runtime/input/soft_keyboard.cpp`), Windows' AES calls (the saves are encrypted), type trees in the
package, textures from bundle files in the texture pack, and messages when the game's files or its module are missing.

## 5. Shaders

`extract.py` collects the Direct3D 11 programs of the game's own shaders and `translate.py` turns them into Cg. On Windows each is
checked: the Cg is compiled back to Direct3D code, and the original and the result run on the same random inputs. Colours are half
precision; anything tied to a texture coordinate, a position or the time stays float.

TextMeshPro's shaders are Radical's own. `Skybox/Procedural` has no Vita version.

No package has a shader cache, as making one takes Sony's compiler. The Vita compiles the shaders itself at the first start and
needs `ur0:data/libshacccg.suprx` for it.

## 6. Textures, fonts and sound

At the start the game asks for *every* texture of the chosen language and never lets go. For English, in MiB:

| Group | As shipped | DXT | DXT at 960x544 |
|---|---|---|---|
| Characters | 217 | 58 | 32 |
| Help pages | 211 | 53 | 30 |
| System UI | 141 | 40 | 22 |
| Event art (two groups) | 186 | 118 | 67 |
| Title, pre-load, backgrounds | 56 | 25 | 14 |
| **Total** | **811** | **294** | **165** |

The Vita has 128 MiB of video memory, so compression and scaling alone aren't enough: the pictures are in Radical's texture pack
and load when they are drawn.

- For all languages, 1,692 MiB become 446 MiB, or 167 MiB on the memory card.
- Each texture is stored as DXT at about the size it is seen at (the game draws for 1280x720, the Vita shows 960x544), with sides
  that are powers of two. Fonts and small textures keep their format.
- Each language has its own font atlas: English 512x512, Japanese 4096x4096, Chinese 8192x8192. The Vita's limit is 4096, so the
  Chinese one is halved.
- The game's large font is read in the background after the start (`radical-first-use.txt`, from `port/stage.py`), as its first use
  would otherwise stop the game in the first vote.
- Music streams. Effects stay compressed in memory (`RADICAL_AUDIO_KEEP_COMPRESSED`), as they take about 50 MiB decoded.

## 7. Input and touch

The pad is an Xbox One pad to the game (`RADICAL_VITA_PAD=xbox`), because Rewired doesn't know the Vita's on Windows. The game
always shows its controller pictures, and `port/buttons.py` paints the Vita's symbols over the Xbox letters, in 133 places listed in
`port/buttons.json`. Select is the message log, which is the left stick's click on a PC pad.

A touch is a mouse click. The name field opens the Vita's own keyboard; tests can answer it with `RADICAL_KEYBOARD_ANSWER=<text>`.

## 8. Saves

The port reads and writes the PC game's save format: same encryption, same fields in the same order. `vita_patcher/saves.py`
therefore only copies files, after opening each to leave out a damaged slot.

- On the Vita they are in `ux0:data/radical/Gnosia/save`.
- **A save folder must be replaced, not merged.** The game lists `slotN/past` from the files it finds, and would mix two
  playthroughs.
- Key bindings stay behind.
- `compat/net/SaveText.cs` writes the save's text directly, character for character what the game's own code writes.

A Vita save hasn't been tried in the Steam game, nor a PC save from late in the game on the Vita.

## 9. Language

"Language" stands in Options where "Display Mode" and "Screen Resolution" were, and applies after a restart. The choice is in
`language.txt` beside the saves (`GnosiaCompat.Choice`); without one the game follows the Vita's language.

The pass `LanguageRow` changes the screen, and `port/language.py` repaints the page's three pictures with the game's own fonts and
letters. The boxes' places are in `Choice.Place`, the pass and `language.py`: change them together.

## 10. Trophies

26 trophies and a platinum, with the numbers, grades, hidden ones and Japanese texts of the 2019 Vita game.

- `port/trophies.py` makes `TROPHY.TRP` on the player's PC: names and descriptions from Steam's cached list (`appcache/stats`),
  icons cut from the player's copy. Without that list the package has no trophies, and the log says so.
- **Never change the numbers.** The console keeps progress by them.
- Loading a save unlocks what it proves (1 to 20: notes, skills, story), but not how a loop was won (21 to 26).
- The console needs NoTrpDrm. Its own trophy setup runs behind the first seconds of every start.
- An unlocked trophy can't be undone on a console. On the PC it is only a line in the log.

## 11. LiveArea

`port/livearea/` holds the 2019 Vita game's pictures, with the bubble's colours inverted to tell the two games apart;
`port/livearea.py` made them. They are the one exception to the rule that nothing of the game is kept in this repository
(see the [legal notice](../DISCLAIMER.md)).

## 12. Performance on the Vita

Measured on a real console:

| What | Result |
|---|---|
| Average over a scripted new game of 21,000 frames | 56 frames a second |
| Free at the end of it | 178 MiB of main memory, 26 MiB of video memory |
| Work per frame, median | 15.2 ms |
| Launch to title | about 10 s; the first start is longer, as it compiles 15 shaders |
| The same with the engine-only VPK | about 3 s more, and no slower after that |
| Writing a save | about 0.15 s |
| Loading a save | about 0.6 s |

Next to the 2019 Vita game on the same console and at the same point of the story, the text runs at the same speed, the launch takes
about as long, and continuing a save is quicker. The layout is the same. The PC version's dialogue and title menu text is smaller, and its dialogue
text greyer.

## 13. Testing

- **Unit tests:** `python -m unittest discover tests`
- **On the PC:** `port/run.py` runs the game hidden and silent for a fixed number of frames, with scripted input
  (`--input`), screenshots (`--shots`) and the saves of an earlier run (`--saves`). `tools/sheet.py` puts a run's screenshots on one page.
- **Scenarios:** `tools/scenarios.py` starts the story scenarios one by one on the PC. Its results are numbers only.
- **In Vita3K:** `port/vita3k.py`. Screenshots there take about 200 MiB of memory and have crashed the emulator, so measure
  memory without them.
- **On a Vita:** `port/console.py` works through vitacompanion. It touches only `GNSA00001` and its own folders, and keeps test
  saves (`ux0:data/radical-test/GNSA00001`) apart from the player's.
- **Screenshots of anything on the console:** vitacompanion's
  `press ps;press start;wait 200ms;release start;release ps` is the console's own shortcut; the picture lands in
  `ux0:picture/SCREENSHOT`. **Don't use its `screenshot` command**, which has crashed consoles.

## 14. Known gaps

- Some help pages still speak of the left stick for the message log.
- Sound touches full scale in places; it hasn't been compared with the original.

## 15. Rules

- The patcher ships no game files, compiled game code or shaders, except the LiveArea pictures. Each player builds from their own copy.
- The engine VPK is the only package that is published. Of the game it holds the LiveArea pictures and the trophy pack, which the Vita
  reads only from the installed app, and nothing else. The trophy pack stays out of the repository.
- The game's folder is only ever read.
- Conversion fails loudly on anything unknown. Converted data is never fixed by hand.
- No story spoilers in commit messages, logs or the README's pictures.

## 16. Other ways to play it on a Vita

*Gnosia* first came out on the Vita, in Japan on 20 June 2019 (`PCSG01277`). By the README of its second patch below, that release runs
on its own C++ and Lua engine, so none of its code is of use here. Both fan patches need your own copy of the Japanese Vita
game and use the official English text:

- [gabew100/Gnosia-Vita-English-Patch](https://github.com/gabew100/Gnosia-Vita-English-Patch)
- [fiksr/gnosia-vita-english-patch](https://github.com/fiksr/gnosia-vita-english-patch)
