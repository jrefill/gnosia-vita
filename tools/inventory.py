"""Inventory the installed Gnosia, read-only: does every object read to its last byte with the 2019.4 layouts?

Usage: python -I tools/inventory.py <Gnosia_Data> <out.json>
Each data file is read in its own process. Exits 1 if any engine object doesn't fit its layout.
"""
import collections, json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

SOURCE = '2019.4.17f1'
DATA_FILES = ['globalgamemanagers', 'globalgamemanagers.assets', 'level0', 'resources.assets', 'sharedassets0.assets',
              'Resources/unity default resources', 'Resources/unity_builtin_extra']


def one(path):
    import UnityPy
    from UnityPy.helpers.Tpk import get_typetree_node
    from UnityPy.helpers.UnityVersion import UnityVersion
    from UnityPy.helpers.TypeTreeHelper import TypeTreeConfig, read_value
    from UnityPy.streams import EndianBinaryReader
    UnityPy.config.FALLBACK_UNITY_VERSION = SOURCE
    cfg, nodes = TypeTreeConfig(True, None, False), {}
    env = UnityPy.load(path)
    r = dict(file=Path(path).name, versions=[], classes={}, errors={}, textures=[], audio=[], scripts={}, uses=collections.Counter(), containers=[])
    seen = set()
    for o in env.objects:
        f = o.assets_file
        if id(f) not in seen:
            seen.add(id(f)); r['versions'].append([f.header.version, f.unity_version, bool(f._enable_type_tree)])
        c = r['classes'].setdefault(o.type.name, dict(id=o.class_id, n=0, bytes=0, ok=0, bad=0))
        c['n'] += 1; c['bytes'] += o.byte_size
        if o.class_id not in nodes:
            try: nodes[o.class_id] = get_typetree_node(o.class_id, UnityVersion.from_str(SOURCE))
            except Exception: nodes[o.class_id] = None
        nd, raw = nodes[o.class_id], o.get_raw_data()
        if nd is None: c['bad'] += 1; r['errors'].setdefault(o.type.name, 'no layout'); continue
        rd = EndianBinaryReader(raw, endian='<')
        try: v = read_value(nd, rd, cfg)
        except Exception as e:
            c['bad'] += 1; r['errors'].setdefault(o.type.name, f'{o.path_id} {type(e).__name__} {e}'[:200]); continue
        if o.class_id == 114:  # only the 2019.4 header: the script's own fields follow
            p = v['m_Script']; i = p['m_FileID']; t = r['file'] if i == 0 else f.externals[i - 1].path.split('/')[-1]
            r['uses'][f"{t}|{p['m_PathID']}"] += 1; c['ok'] += 1; continue
        left = len(raw) - rd.Position
        c['ok' if left == 0 else 'bad'] += 1
        if left: r['errors'].setdefault(o.type.name, f'{o.path_id}: {left} of {len(raw)} bytes left')
        if o.class_id == 115: r['scripts'][f"{r['file']}|{o.path_id}"] = f"{v['m_AssemblyName']}:{v['m_Namespace']}.{v['m_ClassName']}"
        elif o.class_id == 28:
            r['textures'].append([v['m_Name'], v['m_Width'], v['m_Height'], v['m_TextureFormat'], v['m_MipCount'], v['m_CompleteImageSize'], bool(v['m_IsReadable'])])
        elif o.class_id == 83:
            r['audio'].append([v['m_Name'], v['m_Channels'], v['m_Frequency'], round(v['m_Length'], 1), v['m_LoadType'], v['m_CompressionFormat'], v['m_Resource']['m_Size']])
        elif o.class_id == 142: r['containers'] = [[k, x['asset']['m_PathID']] for k, x in v['m_Container']]
    return r


if __name__ == '__main__':
    data, out, t0 = Path(sys.argv[1]), Path(sys.argv[2]), time.time()
    paths = [data / n for n in DATA_FILES] + sorted((data / 'StreamingAssets/aa').rglob('*.bundle'))
    with ProcessPoolExecutor(4) as pool: rs = list(pool.map(one, map(str, paths)))
    total, bad = {}, 0
    for r in rs:
        for k, c in r['classes'].items():
            t = total.setdefault(k, dict(id=c['id'], n=0, bytes=0, ok=0, bad=0))
            for x in ('n', 'bytes', 'ok', 'bad'): t[x] += c[x]
            bad += c['bad']
        for k, e in r['errors'].items(): print('ERR', r['file'][:40], k, e)
    scripts = {k.lower(): v for r in rs for k, v in r['scripts'].items()}
    use = collections.Counter()
    for r in rs:
        for k, n in r['uses'].items(): use[scripts.get(k.lower(), '?' + k)] += n
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(classes=total, files=rs, script_use=use.most_common()), indent=1))
    print('versions', sorted({json.dumps(v) for r in rs for v in r['versions']}))
    print(f"{sum(c['n'] for c in total.values())} objects, {bad} not fitting, {time.time() - t0:.0f} s")
    for k, n in use.most_common(60): print(f'{n:5} {k}')
    sys.exit(1 if bad else 0)
