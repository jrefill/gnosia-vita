"""Collects the Direct3D 11 programs of the game's own shaders, with their keywords and bindings, for translate.py.
Usage: python -I port/shaders/extract.py <Gnosia_Data> <out folder>    writes <out>/shaders.json and <out>/dxbc/<sha>.dxbc"""
import hashlib, json, struct, sys
from pathlib import Path
import lz4.block, UnityPy
D3D11 = 4
WANTED = ('UI/Unlit/', 'Unlit/Alpha')  # Radical has Vita versions of the others the game draws with


def main():
    root, out = Path(sys.argv[1]), Path(sys.argv[2]); (out/'dxbc').mkdir(parents=True, exist_ok=True); found = {}
    first = lambda x: x[0] if isinstance(x, list) else x
    for o in UnityPy.load(str(root/'sharedassets0.assets')).objects:
        if o.type.name != 'Shader': continue
        v = o.read_typetree(); pf = v['m_ParsedForm']
        if not pf['m_Name'].startswith(WANTED): continue
        k = v['platforms'].index(D3D11); at, size, full = (first(v[n][k]) for n in ('offsets', 'compressedLengths', 'decompressedLengths'))
        raw = lz4.block.decompress(bytes(v['compressedBlob'])[at:at + size], uncompressed_size=full)
        n, a = struct.unpack_from('<ii', raw); step = (a - 4)//n  # the table's rows: offset, length (and a third number since 2019.3)
        if step not in (8, 12): raise SystemExit(f'{pf["m_Name"]}: unknown program table')
        passes = []
        for p in pf['m_SubShaders'][0]['m_Passes']:
            name = {i: s for s, i in p['m_NameIndices']}; row = {'vertex': [], 'fragment': []}; passes.append(row)
            for key, to in (('progVertex', 'vertex'), ('progFragment', 'fragment')):
                for sp in p[key]['m_SubPrograms']:
                    off, length = struct.unpack_from('<ii', raw, 4 + step*sp['m_BlobIndex']); e = raw[off:off + length]; d = e.find(b'DXBC')
                    if d < 0: raise SystemExit(f'{pf["m_Name"]}: a program without Direct3D code')
                    code = e[d:d + struct.unpack_from('<I', e, d + 24)[0]]; h = hashlib.sha256(code).hexdigest()[:16]; (out/'dxbc'/f'{h}.dxbc').write_bytes(code)
                    slot = {b['m_NameIndex']: b['m_Index'] for b in sp['m_ConstantBufferBindings']}
                    row[to].append({
                        'keywords': sorted(name[i] for i in [*sp.get('m_GlobalKeywordIndices', []), *sp.get('m_LocalKeywordIndices', [])]), 'dxbc': h,
                        'buffers': [{'name': name[b['m_NameIndex']], 'size': b['m_Size'], 'slot': slot[b['m_NameIndex']], 'members': [
                            {'name': name[m['m_NameIndex']], 'type': m['m_Type'], 'rows': m['m_Dim'] if q == 'm_VectorParams' else m['m_RowCount'], 'cols': 1 if q == 'm_VectorParams' else 4,
                             'matrix': int(q == 'm_MatrixParams'), 'array': m['m_ArraySize'], 'offset': m['m_Index']} for q in ('m_VectorParams', 'm_MatrixParams') for m in b[q]]} for b in sp['m_ConstantBuffers']],
                        'textures': [{'name': name[t['m_NameIndex']], 'index': t['m_Index'], 'sampler': t['m_SamplerIndex'], 'dim': t['m_Dim']} for t in sp['m_TextureParams']]})
        found[pf['m_Name']] = {'passes': passes}
    (out/'shaders.json').write_text(json.dumps(found, indent=1))
    print(len(found), 'shaders', {n: [(len(p['vertex']), len(p['fragment'])) for p in d['passes']] for n, d in found.items()})


main()
