"""Makes the data folder Radical reads: the game's own files, its asset bundles unpacked beside them, and every bundled
texture and sound listed as a Resources entry ("aa/<label>/<name>"), so the game's code can load each by name.
Usage: python -I port/data.py <Gnosia_Data> <out Gnosia_Data>    (UnityPy; the game folder is only read)"""
import copy as copying, shutil, sys
from pathlib import Path
import UnityPy
from UnityPy.helpers.Tpk import get_typetree_node
from UnityPy.helpers.UnityVersion import UnityVersion

VERSION = '2019.4.17f1'
# Bundle name -> its Addressables label (the catalog gives every asset of a bundle the bundle's one label).
LABELS = {'background': 'BackGround', 'bgm': 'BGM', 'chara': 'Chara', 'event_c': 'Event_C', 'event_m': 'Event_M', 'precommon': 'PreCommon', 'se': 'SE',
          **{f'{b}_{l}': f'{n}_{l.upper()}' for b, n in (('help', 'Help'), ('pre', 'Pre'), ('systm', 'System'), ('title', 'Title')) for l in ('en', 'jp', 'zh')}}
WANTED = {'Texture2D', 'AudioClip'}


def copy(src, dst):
    if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
        dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, dst)


copy_of = copying.copy


def main():
    src, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if out == src or src in out.parents: sys.exit('the output must not be in the game folder')
    out.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        if f.is_file() and f.name != 'globalgamemanagers': copy(f, out/f.name)
    for d in ('Resources', 'Managed'):
        for f in (src/d).iterdir(): copy(f, out/d/f.name)
    entries, seen = [], set()  # (path, file name, path ID)
    bundles = sorted((src/'StreamingAssets/aa/StandaloneWindows64').glob('*.bundle'))
    for b in bundles:
        label = LABELS[b.name.split('_assets_')[0]]; seen.add(label)
        for name, f in next(iter(UnityPy.load(str(b)).files.values())).files.items():
            if hasattr(f, 'objects'):
                data = bytes(f.reader.bytes) if hasattr(f.reader, 'bytes') else None
                if f.externals: sys.exit(f'{b.name}: refers to other files')
                n = 0
                for pid, o in f.objects.items():
                    if o.type.name in WANTED: entries.append((f'aa/{label}/{o.peek_name()}'.lower(), name, pid)); n += 1
                print(f'{label}: {n}')
            else: data = bytes(f.bytes)
            if not data: sys.exit(f'{b.name}: cannot read {name}')
            if not (out/name).is_file() or (out/name).stat().st_size != len(data): (out/name).write_bytes(data)
    if seen != set(LABELS.values()): sys.exit(f'bundles missing: {set(LABELS.values()) - seen}')
    paths = [e[0] for e in entries]
    if len(set(paths)) != len(paths): sys.exit(f'names used twice: {sorted({p for p in paths if paths.count(p) > 1})[:8]}')
    env = UnityPy.load(str(src/'globalgamemanagers')); ggm = next(iter(env.files.values()))
    ids = {}
    for name in dict.fromkeys(e[1] for e in entries):
        x = copy_of(ggm.externals[-1]); x.path, x.guid, x.type = name, bytes(16), 0
        ggm.externals.append(x); ids[name] = len(ggm.externals)
    node = get_typetree_node(147, UnityVersion.from_str(VERSION))
    rm = next(o for o in ggm.objects.values() if o.type.name == 'ResourceManager')
    v = rm.read_typetree(node)
    v['m_Container'] = sorted([*v['m_Container'], *((p, {'m_FileID': ids[f], 'm_PathID': pid}) for p, f, pid in entries)], key=lambda e: e[0])
    rm.save_typetree(v, node)
    (out/'globalgamemanagers').write_bytes(ggm.save())
    # Read it back: every entry must lead to an object of a wanted class.
    back = next(iter(UnityPy.load(str(out/'globalgamemanagers')).files.values()))
    rv = next(o for o in back.objects.values() if o.type.name == 'ResourceManager').read_typetree(node)
    if len(back.objects) != len(ggm.objects) or rv['m_Container'] != v['m_Container']: sys.exit('globalgamemanagers does not read back')
    want = {(ids[f], pid) for _, f, pid in entries}
    got = {(p['m_FileID'], p['m_PathID']) for k, p in rv['m_Container'] if k.startswith('aa/')}
    if want != got or [e.path for e in back.externals][-len(ids):] != list(ids): sys.exit('Resources entries do not read back')
    print(f'{len(entries)} assets from {len(bundles)} bundles listed in Resources')


main()
