"""Makes the Vita's texture pack (Radical's docs/texture-subst.md): each texture as DXT at about the size it is seen at.
Usage: python -I port/textures.py <Gnosia_Data made by data.py> <out folder>    (UnityPy, NumPy, Pillow, etcpak)
The game draws for 1280x720 and the Vita shows 960x544, so SEEN of the pixels are enough; DXT needs sides that are powers of
two. Fonts (alpha only, distance fields) keep their format; one over 4096 is halved. Small textures, and the one with mipmaps (TextMeshPro's
emoji, DXT already), stay as they are. The controller pictures get the Vita's symbols (buttons.py), the options page its
choice of language (language.py)."""
import concurrent.futures, hashlib, os, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R/'port'), str(R/'references/radical/tools/texture-subst'), os.environ.get('GNOSIA_TOOLING', str(R.parent/'blasphemous_to_psvita/.tooling')) + '/pylib']
import buttons, language, subst
SEEN, SMALL = 0.7, 32768
ALPHA8, RGB24, RGBA32, DXT1, DXT5 = 1, 3, 4, 10, 12


def side(n):
    p = 4
    while p < n*SEEN: p *= 2
    return min(p, 4096)


def make(job):
    import numpy as np, UnityPy
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    path, wanted = job; out = []
    for o in UnityPy.load(str(path)).objects:
        if o.path_id not in wanted: continue
        v = o.read_typetree(); s, W, H, f = v['m_StreamData'], v['m_Width'], v['m_Height'], v['m_TextureFormat']
        if s['size']:
            with open(path.parent/s['path'].split('/')[-1], 'rb') as g: g.seek(s['offset']); data = g.read(s['size'])
        else: data = bytes(v['image data'])
        if v['m_MipCount'] > 1 or len(data) != v['m_CompleteImageSize']: raise ValueError(f'{path.name} {o.path_id} {v["m_Name"]}: {v["m_MipCount"]} mips, {len(data)} bytes of {v["m_CompleteImageSize"]}, stream {s["size"]}')
        info = subst.AssetInfo(name=v['m_Name'], width=W, height=H, texture_format=f, mip_count=1, complete_image_size=v['m_CompleteImageSize'],
                               data_kind=subst.STREAM if s['size'] else subst.INLINE, stream_path=s['path'].split('/')[-1] if s['size'] else None, data_offset=s['offset'] if s['size'] else 0,
                               data_size=len(data), source_sha256=hashlib.sha256(data).digest(), readable=bool(v['m_IsReadable']))
        if f == ALPHA8:
            a = np.frombuffer(data, np.uint8).reshape(H, W)
            while max(a.shape) > 4096: a = ((a[0::2, 0::2].astype(np.uint16) + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2] + 2) >> 2).astype(np.uint8)
            fmt, w, h, texels = subst.A8, a.shape[1], a.shape[0], a.tobytes()
        else:
            if f == RGBA32: im = Image.frombytes('RGBA', (W, H), data)
            elif f == RGB24: im = Image.frombytes('RGB', (W, H), data).convert('RGBA')
            elif f in (DXT1, DXT5):
                import texture2ddecoder
                bgra = (texture2ddecoder.decode_bc1 if f == DXT1 else texture2ddecoder.decode_bc3)(data, W, H); im = Image.frombytes('RGBA', (W, H), bgra, 'raw', 'BGRA')
            else: raise ValueError(f'{v["m_Name"]}: format {f}')
            if v['m_Name'] in buttons.WHERE: im = buttons.redraw(im.transpose(Image.FLIP_TOP_BOTTOM), v['m_Name'], path.name).transpose(Image.FLIP_TOP_BOTTOM)  # Unity's first row is the bottom one
            if v['m_Name'] == language.NAME: im = language.redraw(im.transpose(Image.FLIP_TOP_BOTTOM), path.name, path.parent).transpose(Image.FLIP_TOP_BOTTOM)
            opaque = im.getextrema()[3][0] == 255; w, h = side(W), side(H)
            if (w, h) != (W, H): im = im.convert('RGBa').resize((w, h), Image.LANCZOS).convert('RGBA')  # see-through pixels don't colour their neighbours
            fmt = subst.DXT1 if opaque else subst.DXT5; texels = subst.encode(np.asarray(im), fmt)
        out.append((path.name, o.path_id, info, fmt, w, h, texels, len(data)))
    return out


def main():
    import UnityPy
    root, dst = Path(sys.argv[1]).resolve(), Path(sys.argv[2]); jobs, left, t0 = [], [0, 0], time.time()
    for f in sorted(root.iterdir()):
        if not f.is_file() or f.suffix not in ('', '.assets') or f.name == 'globalgamemanagers': continue
        ids = []
        for o in UnityPy.load(str(f)).objects:
            if o.type.name != 'Texture2D': continue
            v = o.read_typetree(); n = v['m_CompleteImageSize']
            if n > SMALL and v['m_MipCount'] == 1: ids.append(o.path_id)
            else: left[0] += 1; left[1] += n
        jobs += [(f, set(ids[i:i + 12])) for i in range(0, len(ids), 12)]
    w, before, after, count = subst.Writer('gnosia', preswizzle_dxt=True), 0, 0, 0
    with concurrent.futures.ProcessPoolExecutor(3) as pool:
        for part in pool.map(make, jobs):
            for name, pid, info, fmt, W, H, texels, size in part:
                w.add(name, pid, info, fmt, W, H, 1, texels, approved_readable=info.readable); before += size; after += len(texels); count += 1
    w.write(dst)
    print(f'{count} textures, {before/2**20:.0f} MiB -> {after/2**20:.0f} MiB in memory, {sum(f.stat().st_size for f in dst.iterdir())/2**20:.0f} MiB on the card; '
          f'{left[0]} left as they are ({left[1]/2**20:.1f} MiB); {time.time() - t0:.0f} s')


if __name__ == '__main__': main()
