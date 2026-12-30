Gnosia - PS Vita patcher
========================

This tool turns YOUR OWN copy of Gnosia (PC, Steam) into a PS Vita package
(VPK). The tool comes without the game; only its bubble and LiveArea pictures
are included. It takes the pictures, sounds and code from the game folder you
choose, and converts and compiles them on your computer. Your game
folder is only read.

You need
  * Gnosia for PC, Steam build 20264817, installed.
  * 64-bit Windows with 8 GB of memory, about 6 GB of free space for the work
    folder, and an internet connection for the first build (about 355 MB).
  * A PS Vita with HENkaku/Enso and VitaShell, and on it
    ur0:data/libshacccg.suprx, the Vita's shader compiler (search for
    "extract libshacccg.suprx" or use the ShaRKBR33D app). Without it the
    game cannot draw.
  * For trophies, the NoTrpDrm plugin on the Vita. The game runs without it.

Use
  1. Run GnosiaVitaPatcher.
  2. Pick the game folder, the package type and where to save.
       - One file: one VPK with everything.
       - Small VPK + data folder: a VPK with only the engine, and beside it a
         gnosia_vita folder with the game, to copy into ux0:data/ (so that it
         becomes ux0:data/gnosia_vita).
       - Data folder only: just that folder, for when the small VPK is
         already installed.
  3. Build. The first build downloads its tools (Python, .NET, VitaSDK, Zig
     and Python packages, each from its own publisher and checked by hash).
     A build that was stopped goes on from its last finished step.
  4. Copy the VPK to the Vita and install it with VitaShell. If you made a
     gnosia_vita folder, copy it into ux0:data/, in place of any older one.
     It and the small VPK have to come from matching versions of the patcher;
     if they don't, the game says so when it starts.

Your PC saves
  Tick "Also prepare my saves for the Vita", or use the saves command below.
  Beside the VPK comes a gnosia_saves folder; its READ ME.txt says how to
  copy it. It replaces all three slots and the options on the Vita, so the
  old save folder there is renamed first. Your PC saves are only read.
  Key bindings don't come along.

Trophies
  The game's achievements become trophies, the same 26 and a platinum as in
  the 2019 Vita game. They are unofficial: don't sync them with PSN. Their
  names come from Steam's list on this PC: if the log says there is none,
  start the game once from Steam and build again. Loading a save from the PC
  unlocks what it proves: notes, skills and story, not how a loop was won.

The work folder needs a short path with plain letters and no spaces. It is
removed when the build is done, unless you choose to keep it.

Command line (same program):
  GnosiaVitaPatcher build --game "<game folder>" [--with-saves]
                          [--with-data-folder | --data-only]
  GnosiaVitaPatcher saves [<save folder>] [--output <folder>]
  GnosiaVitaPatcher --help

Legal
  An unofficial fan project, without any warranty. Don't share the VPK or the
  data folder: they contain the game. The licences and the full legal notice
  are in the licenses folder.
