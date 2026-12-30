"""Makes the Vita's data folder: the game's data without its .NET assemblies and without the pictures the texture pack holds.
Usage: python -I port/stage.py <Gnosia_Data made by data.py> <texture pack> <out Data folder>"""
import os, shutil, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R/'references/radical/tools/texture-subst'), os.environ.get('GNOSIA_TOOLING', str(R.parent/'blasphemous_to_psvita/.tooling')) + '/pylib']
import subst
# This game's data came out of bundles (CAB-... files), which the tool doesn't look for.
subst.serialized_files = lambda d: sorted(p.name for p in Path(d).iterdir() if p.is_file() and (p.name.startswith('globalgamemanagers') or p.suffix == '.assets' or p.name.startswith('CAB-') and not p.suffix))


# The pictures the engine reads and unpacks in the background after the start (Radical's docs/run-harness.md, first-use lists). The big font's
# first use, in the first vote, otherwise stops the game for 1.3 s.
EARLY = ('cinecaption228 SDF Atlas',)


def first_use(pack):
    found = [r for r in subst.read_manifest((pack/'manifest.bin').read_bytes()).textures if r.asset.name in EARLY]
    if len(found) != len(EARLY): raise SystemExit(f'{len(found)} of the pictures {EARLY} are in the pack')
    # Columns: scene, kind, file, path id, P (read ahead, not loaded during the start), class Texture2D, size (not checked), name.
    return ''.join(f'Game\ttex\t{r.file}\t{r.path_id}\tP\t28\t0\t{r.asset.name}\n' for r in found)


def main():
    src, pack, out = (Path(p).resolve() for p in sys.argv[1:4])
    if out.exists():
        if not (out/subst.REQUIRED_NAME).exists() and any(out.iterdir()): sys.exit(f'{out} is not a folder this made; not touching it')
        shutil.rmtree(out)
    inv = subst.inventory(src)
    for s in inv['streams']: s['path'] = s['path'].split('/')[-1]  # as in the pack
    drop = set(subst.skippable_streams(subst.read_manifest((pack/'manifest.bin').read_bytes()), inv)); total, left = 0, 0
    out.mkdir(parents=True); d = out/subst.DEFAULT_FOLDER; d.mkdir()
    subst.write_required(out, pack/'manifest.bin')  # first, so that a half-made folder is known as ours
    for p in sorted(src.rglob('*')):
        rel = p.relative_to(src)
        if not p.is_file() or rel.parts[0] in ('Managed', 'Plugins'): continue
        if len(rel.parts) == 1 and p.name.lower() in drop: left += p.stat().st_size; continue
        (out/rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, out/rel); total += p.stat().st_size
    for f in ('manifest.bin', subst.CONTAINER): shutil.copyfile(pack/f, d/f); total += (d/f).stat().st_size
    (out/'radical-first-use.txt').write_text(first_use(pack), encoding='utf-8', newline='\n')
    print(f'{len(drop)} picture files left out ({left/2**20:.0f} MiB); {total/2**20:.0f} MiB in {out}')


main()
