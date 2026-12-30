"""The trophy pack (TROPHY.TRP), made from what the player has: Steam's own list of the game's achievements (names and descriptions, in the
folder where Steam keeps them) and pictures cut from the game's art. Nothing of either is kept here.
Usage: python -I port/trophies.py <Gnosia_Data> <out folder> [--list <UserGameStatsSchema_1608290.bin>] [--pictures <folder>]
Without Steam's list no pack is made, and the game runs without trophies.

A trophy's number is the game's own for the achievement (GameLogManager.achievementID); 0, the platinum, comes by itself. Never change
the numbers: the console keeps progress by them. A console needs the NoTrpDrm plugin, because the pack can't carry Sony's signature."""
import argparse, os, struct, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R/'references/radical/tools/web-builder'), os.environ.get('GNOSIA_TOOLING', str(R.parent/'blasphemous_to_psvita/.tooling')) + '/pylib']
COMM_ID, LIST = 'GNSA00001_00', 'UserGameStatsSchema_1608290.bin'  # COMM_ID: <title id>_00, where the Vita host looks by itself
IDS = ['ACHI_' + n for n in ('GINA SQ RAQIO STELLA SHIGEMICHI CIPI REMNANT COMMET YURIKO JONAS SETSU OTOME SHAMIN KUKUL GNOSIA_0 NOMALEND TRUEEND ALLPEOPLE TUTOLIALEND '
                             'ALLSKILL HUMANPLAY SHUGOPLAY ENGINEERPLAY ACPLAY GNOSIAPLAY BUGPLAY').split()]  # numbers 1 to 26
GRADES = 'SSSSSSSSSSSSSS' 'GGG' 'SSG' 'SSSSSS'  # as in the 2019 Vita game, whose 26 trophies are these, with the same numbers and texts: 1020 points
# Steam's name of a language, the Vita's codes for it, and the platinum's name and description, which Steam lacks (the 2019 game's). Others get English.
LANGUAGES = [('english', (1, 18), ('Saw Everything Through', 'All trophies earned')), ('japanese', (0,), ('全てを見届けた', '全てのトロフィーを獲得した')), ('schinese', (10, 11), ('见证了一切', '获得了所有的奖杯'))]
# The crew: where the face is on the portrait (left, top, side), and the colour its achievement is named after.
CREW = [((110, 0, 420), '#6b3fa0'), ((40, 30, 440), '#c8202f'), ((260, 0, 440), '#2a62c9'), ((150, 0, 440), '#1f8a4c'), ((180, 0, 430), '#8fc31f'), ((190, 0, 430), '#e8791c'), ((0, 10, 430), '#e4e4e4'),
        ((60, 10, 440), '#f0cb1c'), ((10, 10, 420), '#9aa3ad'), ((140, 0, 440), '#7a4a26'), ((30, 10, 440), '#35b8c9'), ((30, 0, 450), '#f3a08c'), ((200, 20, 430), '#26262b'), ((128, 10, 405), '#b3121f')]
HEADS = {'crew': (266, 34, 350, 134), 'guard': (364, 34, 448, 134), 'follower': (460, 34, 548, 134), 'gnosia': (560, 34, 645, 134), 'bug': (655, 34, 749, 134), 'angel': (753, 34, 844, 134),
         'engineer': (858, 34, 942, 134), 'doctor': (950, 34, 1035, 134)}  # the roles' heads on data_all_GP, from 1800 down


def steam_list(data):
    """Steam's copy of the achievement list, or None."""
    roots = [p.parent for p in Path(data).resolve().parents if p.name.lower() == 'steamapps']
    if os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k: roots.append(Path(winreg.QueryValueEx(k, 'SteamPath')[0]))
        except OSError: pass
        roots += [Path('C:/Program Files (x86)/Steam'), Path('C:/Program Files/Steam')]
    else: roots += [Path.home()/n for n in ('.steam/steam', '.local/share/Steam', '.var/app/com.valvesoftware.Steam/.local/share/Steam')]
    return next((f for r in roots if (f := r/'appcache/stats'/LIST).is_file()), None)


def read_list(raw):
    """{achievement: (hidden, {language: (name, description)})}, from Valve's binary KeyValues."""
    at = 0

    def text():
        nonlocal at
        end = raw.index(b'\0', at); s = raw[at:end].decode('utf-8'); at = end + 1; return s

    def table():
        nonlocal at
        out = {}
        while at < len(raw):
            kind = raw[at]; at += 1
            if kind == 8: break
            key = text()
            if kind == 0: out[key] = table()
            elif kind == 1: out[key] = text()
            elif kind in (2, 3, 4, 6): out[key] = struct.unpack_from('<i', raw, at)[0]; at += 4
            elif kind in (7, 10): out[key] = struct.unpack_from('<q', raw, at)[0]; at += 8
            else: raise ValueError(f'kind {kind}')
        return out
    out = {}
    try:
        for game in table().values():
            for group in game['stats'].values():
                for a in (group.get('bits') or {}).values():
                    d = a['display']; out[a['name']] = (str(d.get('hidden', 0)) == '1', {l: (d['name'][l].strip(), d['desc'][l].strip()) for l, _, _ in LANGUAGES if d['name'].get(l) and d['desc'].get(l)})
    except (ValueError, KeyError, AttributeError, TypeError, struct.error) as e: raise ValueError(f"Steam's achievement list can't be read ({type(e).__name__}: {e})")
    if sorted(out) != sorted(IDS) or any('english' not in t for _, t in out.values()): raise ValueError(f"Steam's achievement list is not the one this port knows ({len(out)} achievements)")
    return out


def art(data):
    """{name: picture} of the game's textures the trophies are cut from."""
    import UnityPy
    want = {'chara_assets_all_': {f'p{n:02d}' for n in range(1, 15)}, 'systm_en_assets_all_': {'data_all_GP'}, 'title_en_assets_all_': {'title0', 'title1', 'title2'}}; out = {}
    for start, names in want.items():
        for o in UnityPy.load(str(next((Path(data)/'StreamingAssets/aa').rglob(start + '*.bundle')))).objects:
            if o.type.name == 'Texture2D' and (n := o.peek_name()) in names: out[n] = o.read().image.convert('RGBA')
    if lost := set().union(*want.values()) - set(out): raise ValueError(f'The game lacks the pictures {sorted(lost)}')
    return out


def pictures(data):
    """The banner (ICON0) and {number: picture}."""
    import trp
    from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageOps
    a = art(data); S = trp.TROPHY_ICON_SIZE[0]; heads = {n: a['data_all_GP'].crop((x0, 1800 + y0, x1, 1800 + y1)) for n, (x0, y0, x1, y1) in HEADS.items()}

    def ground(colour):  # lit from above, with the fine lines the game's own panels have
        c = ImageColor.getrgb(colour); im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
        for y in range(S): k = (1.18 - .68*y/S)*(.94 if y % 4 > 1 else 1); d.line([(0, y), (S, y)], fill=tuple(min(255, int(v*k)) for v in c) + (255,))
        return im

    def put(im, top, x, y):  # with a soft shadow
        shade = Image.new('RGBA', im.size); shade.paste((0, 0, 0, 150), (x + 3, y + 4), top.getchannel('A')); im.alpha_composite(shade.filter(ImageFilter.GaussianBlur(5))); layer = Image.new('RGBA', im.size); layer.paste(top, (x, y)); im.alpha_composite(layer)

    def frame(im):  # the game's own panels have one corner cut
        d = ImageDraw.Draw(im); e = S - 7; d.line([(6, 6), (e, 6), (e, e - 30), (e - 30, e), (6, e), (6, 6)], fill=(255, 255, 255, 235), width=3, joint='curve'); return im.convert('RGB')

    def fit(im, w, h): k = min(w/im.width, h/im.height); return im.resize((round(im.width*k), round(im.height*k)), Image.LANCZOS)

    def head(name, colour, im=None):
        im = im or ground(colour); h = fit(heads[name], 176, 176); put(im, h, (S - h.width)//2, (S - h.height)//2); return frame(im)

    def crop(name, x, y, w): return a[name].crop((x, y, x + w, y + w)).resize((S, S), Image.LANCZOS)
    out = {}
    for n, ((x, y, w), colour) in enumerate(CREW, 1):
        im = ground(colour); face = a[f'p{n:02d}'].crop((x, y, x + w, y + w)).convert('RGBa').resize((S - 14, S - 14), Image.LANCZOS).convert('RGBA'); put(im, face, 7, 7); out[n] = frame(im)
    # The three stories: the title's sky and its ring, which give nothing away.
    ring = a['title1'].crop((560, 232, 640, 312)).convert('L').resize((S, S), Image.BICUBIC); night, day = crop('title1', 30, 325, 350).convert('RGB'), crop('title0', 380, 40, 500).convert('RGB')
    mask = Image.new('L', (S, S)); ImageDraw.Draw(mask).ellipse((44, 40, 196, 200), fill=255); ring = ImageChops.multiply(ring, mask.filter(ImageFilter.GaussianBlur(8)))
    out[15] = frame(Image.composite(ImageOps.autocontrast(ring).convert('RGB'), Image.new('RGB', (S, S), '#1a0306'), ring).convert('RGBA'))
    night = ImageOps.autocontrast(night, cutoff=1).point(lambda v: v*6//10); out[16] = frame(ImageChops.screen(night, Image.merge('RGB', [ring.point(lambda v, k=k: int(v*k)) for k in (.55, .8, 1)])).convert('RGBA'))
    dark = ring.point(lambda v: v*9//10); out[17] = frame(Image.composite(Image.new('RGB', (S, S), '#0b4fc4'), day, dark).convert('RGBA'))
    out[18] = frame(crop('title2', 0, 0, 716).convert('RGBA'))
    im = ground('#3f4650')
    for i, n in enumerate(('crew', 'guard', 'doctor', 'engineer', 'angel', 'follower', 'gnosia', 'bug')):
        h = fit(heads[n], 58, 64); row = i//3; put(im, h, [21, 91, 161][i % 3] + (58 - h.width)//2 + (35 if row == 2 else 0), 18 + row*69 + (64 - h.height)//2)
    out[19] = frame(im)
    im = ground('#2c3038').resize((S*2, S*2)); d = ImageDraw.Draw(im); import math  # the ability graph, full
    at = lambda r: [(S + r*math.sin(i*math.pi/3), S - r*math.cos(i*math.pi/3)) for i in range(6)]
    d.polygon(at(164), fill='#f0b04c'); [d.line([(S, S), p], fill='#8d7a5c', width=3) for p in at(172)]; [d.ellipse((S - r, S - r, S + r, S + r), outline='#8d7a5c' if r < 170 else 'white', width=3) for r in (43, 86, 129, 172)]
    out[20] = frame(im.resize((S, S), Image.LANCZOS))
    for n, (name, colour) in enumerate((('crew', '#2f6b1c'), ('angel', '#8a5a1a'), ('engineer', '#123f6b'), ('follower', '#5c0c44'), ('gnosia', '#5a0a14'), ('bug', '#8a8f96')), 21): out[n] = head(name, colour)
    # The platinum: the bubble's own picture in silver.
    im = Image.open(R/'port/livearea/icon0.png').convert('L').resize((S, S), Image.LANCZOS); out[0] = frame(ImageOps.colorize(ImageOps.autocontrast(im, cutoff=1), '#10151f', '#f4f8ff', '#8494aa').convert('RGBA'))
    banner = ImageOps.fit(a['title1'].crop((0, 0, 1280, 640)), trp.ICON0_SIZE, Image.LANCZOS).convert('RGB').point(lambda v: min(255, v*13//10)); return banner, out


def rows(known, language, last):
    out = [{'id': 0, 'ttype': 'P', 'hidden': False, 'name': last[0], 'detail': last[1]}]
    for n, (name, grade) in enumerate(zip(IDS, GRADES, strict=True), 1): hidden, texts = known[name]; title, detail = texts.get(language, texts['english']); out.append({'id': n, 'ttype': grade, 'hidden': hidden, 'name': title, 'detail': detail})
    return out


def pack(known, icon0, icons):
    """TROPHY.TRP; icon0 and icons are PNG files' bytes."""
    import trp
    local = {f'{code:02d}': {'title': 'GNOSIA', 'detail': 'GNOSIA', 'trophies': rows(known, l, last)} for l, codes, last in LANGUAGES for code in codes}
    out = trp.build_trp_pack(COMM_ID, 'GNOSIA', 'GNOSIA', rows(known, *LANGUAGES[0][::2]), icon0, icons, localized=local); trp.verify_trp_comm_id(out, COMM_ID); return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('data', type=Path); ap.add_argument('out', type=Path); ap.add_argument('--list', type=Path); ap.add_argument('--pictures', type=Path); a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True); file = a.out/'TROPHY.TRP'; file.unlink(missing_ok=True); source = a.list or steam_list(a.data)
    try:
        if not source: raise ValueError("Steam has no list of the game's achievements on this PC")
        known = read_list(source.read_bytes())
    except (OSError, ValueError) as e: print(f'No trophies: {e}. Start the game once from Steam, then build again to have them'); return
    import livearea
    banner, icons = pictures(a.data)
    if a.pictures: a.pictures.mkdir(parents=True, exist_ok=True); banner.save(a.pictures/'ICON0.png'); [im.save(a.pictures/f'{n:02d}.png') for n, im in icons.items()]
    file.write_bytes(pack(known, livearea.encode_png(banner), {n: livearea.encode_png(im) for n, im in icons.items()})); print(f'{len(icons)} trophies, {file.stat().st_size >> 10} KB')


if __name__ == '__main__': main()
