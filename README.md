# Gnosia for PS Vita

Unofficial port of [Gnosia](https://store.steampowered.com/app/1608290/) (PC version, Steam build), running on [Radical](https://github.com/xob0t/radical).

The game's code and data are not included. **You need your own PC copy.**

Slopcoded with Claude, tested on a real Vita.

## Install

1. Download `GnosiaVitaPatcher-<version>-windows-x64.zip` from the [releases](../../releases), extract it and run `GnosiaVitaPatcher.exe` (64-bit Windows). It needs about 6 GB of free space, and downloads its tools (about 355 MB) on the first build.
2. Select the game folder.
3. Choose a package type and press **Build** (about 7 minutes, plus the first download):
   - **One file**: a VPK of about 390 MB with everything inside. Install it and play.
   - **Small VPK + data folder**: install the VPK (about 7 MB), copy the `gnosia_vita` folder to `ux0:data/`. The VPK holds only the engine; the game is in the folder.
   - **Data folder only**: for when the small VPK is already installed, such as the one from the releases.

The Vita needs `libshacccg.suprx` and about 550 MB of free space (more while it installs). Trophies need NoTrpDrm (optional).

## Director's Notes

Hey, the Director here.

This is a port of the Unity version of Gnosia. The only difference I could find from the original Vita game is the language, but there's also an English patch for it using the text from that same unity version.

It's a very redundant port, ngl.

Anyway, 60 fps most of the time: it's a visual novel.

Feel free to report any Issues.

And tips are appreciated.

## Tips

<div align="center">
  <a href="https://buymeacoffee.com/jrefill">
    <img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="48">
  </a>
</div>
<div><p></p></div>

| Coin | Address |
|---|---|
| Soylana (SOL) | `146DASjG8fNzrCv6f7tXJXppML5Wfu6GDfZGH8e4RJbb` |
| Bitcoin (BTC) | `bc1prfkvf3fr4t7uz46xzd9g3xsnpupe2ydtuxkj3fs6nkghyq6z0e8sga39l4` |
| Ethereum (ETH) | `0xA21d2955Ab19871aB09d75bd8168752b343d523C` |

## Controls

| | |
|---|---|
| D-pad or left stick | Move the selection |
| Cross | Select, next text, "Wait & See" |
| Circle | Back |
| Triangle | Speak in a discussion |
| Square | Data |
| L / R | Status / Settings |
| Start | Menu |
| Select | Message log |
| Touch | Tap anything you could click on the PC |

English, Japanese and Simplified Chinese: the game follows the Vita's language, or the one you choose in Options.

## PC saves

Tick **Also prepare my saves for the Vita** before you build. You get a `gnosia_saves` folder beside the VPK; your PC saves are only read.

With the game closed, open `ux0:data/radical/Gnosia/` in VitaShell (start the game once if it isn't there). **Rename the old `save` folder, don't copy over it**, then copy in the one from `gnosia_saves`.

## Trophies

26 trophies and a platinum, made from the PC achievements. A PC save unlocks the ones it proves; the six for winning a loop in a given role have to be earned on the Vita. They are unofficial, so **don't sync them with PlayStation Network**.

## For developers

- [FOR_DEVELOPERS.md](docs/FOR_DEVELOPERS.md): how the port works, what was measured and what is left.
- [BUILDING.md](docs/BUILDING.md): building the port and the patcher from source.

## Credits

Petit Depotto and PLAYISM (the game), [xob0t](https://github.com/xob0t) (Radical), Takuma Komatsu ([dn2cpp](https://github.com/takuma-komatsu/dn2cpp)), the VitaSDK, Vita3K, UnityPy, Zig and LLVM developers, and the authors of HENkaku/Enso, VitaShell and NoTrpDrm. Everyone else is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License and legal

- The port and the patcher are licensed under the [MIT License](LICENSE), without any warranty. Libraries and tools: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
- The bubble and LiveArea pictures come from the 2019 Vita game, and the trophies from the PC game. They are **not** under that license ([details](DISCLAIMER.md#what-is-and-isnt-distributed)).
- This is an unofficial fan project. All trademarks belong to their owners. See the [legal notice](DISCLAIMER.md).
- The one-file VPK and the data folder contain the game. They are for your own use, don't share them.
