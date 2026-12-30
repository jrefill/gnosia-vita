"""The options page's pictures with a choice of language in place of "Display Mode" and "Screen Resolution" (textures.py uses it).
The labels are written with the game's own fonts, read from the player's copy; the English page's with letters from the page itself. The boxes'
places are those of GnosiaCompat.Choice.Place and of port/pack/passes/LanguageRow.cs."""
import struct, sys
from pathlib import Path
NAME, BOXES, MIDDLE = 'menu_option', (671, 808, 922), 446.5
CINE, OPPO = ('cinecaption228 SDF', 'cinecaption228 SDF Atlas'), ('OPPOSans-R SDF', 'OPPOSans-R SDF Atlas')
PAGES = {'129390': (CINE, '言語', '再起動後に反映されます'), '3a24d8': (OPPO, '语言', '重启游戏后生效'), '9e8e14': (None, 'Language', 'Restart the game to apply')}  # by the end of the file's name
# On the English page: the left and right edge of a letter, its line's capitals' top and foot.
LETTERS = {'L': (145, 161, 274, 295), 'E': (768, 784, 199, 220), 'R': (785, 803, 489, 513), 'a': (744, 761, 143, 167), 'e': (781, 795, 143, 167), 'g': (762, 778, 143, 167),
           'h': (554, 567, 273, 294), 'i': (893, 900, 489, 513), 'l': (854, 861, 489, 513), 'm': (197, 218, 155, 179), 'n': (920, 938, 489, 513), 'o': (903, 919, 489, 513),
           'p': (844, 857, 97, 121), 'r': (691, 703, 97, 121), 's': (822, 834, 489, 513), 't': (880, 892, 489, 513), 'u': (865, 878, 489, 513), 'y': (757, 773, 385, 409)}
CLEAN = {145: (110, 143), 197: (240, 300), 554: (570, 605)}  # letters outside the right part: columns beside them without any
fonts = {}


def load(folder):
    """The two fonts: letter -> (its distance field, width, height, left, top, advance), sizes for letters 47 high."""
    import numpy as np, UnityPy
    raw, atlas = {}, {}
    for o in UnityPy.load(str(Path(folder)/'sharedassets0.assets')).objects:
        if o.type.name == 'Texture2D':
            v = o.read_typetree()
            if v['m_Name'] in (CINE[1], OPPO[1]): atlas[v['m_Name']] = np.frombuffer(bytes(v['image data']), np.uint8).reshape(v['m_Height'], v['m_Width'])
        elif o.type.name == 'MonoBehaviour':
            d = o.get_raw_data(); n = struct.unpack_from('<I', d, 28)[0] if len(d) > 100000 else 0
            if 0 < n < 60 and d[32:32 + n].decode('utf-8', 'replace') in (CINE[0], OPPO[0]): raw[d[32:32 + n].decode()] = d
    wanted = set('English日本語简体中文' + ''.join(a + b for _, a, b in PAGES.values()))
    for font in (CINE, OPPO):
        d, picture = raw[font[0]], atlas[font[1]]; a = struct.unpack(f'<{len(d)//4}I', d[:len(d)//4*4]); g = 40
        # The table of glyphs: a count, then 12 numbers each, the last two a scale of 1 and the atlas 0. The table of letters follows it.
        while not (100 < a[g] < 30000 and g + 1 + a[g]*12 < len(a) and all(a[g + 11 + j*12] == 0x3f800000 and a[g + 12 + j*12] == 0 for j in (0, 1, 2, a[g] - 1))): g += 1
        glyphs = {a[g + 1 + j*12]: struct.unpack_from('<5f4i', d, (g + 2 + j*12)*4) for j in range(a[g])}; k = g + 1 + a[g]*12; fonts[font] = {}
        for j in range(a[k]):
            c, index = a[k + 2 + j*4], a[k + 3 + j*4]
            if c < 0x110000 and chr(c) in wanted:
                w, h, left, top, step, x, y, gw, gh = glyphs[index]; fonts[font][chr(c)] = picture[y - 6:y + gh + 6, x - 6:x + gw + 6][::-1].copy(), left - 6, top + 6, step


def redraw(image, file, folder):
    """image: RGBA, first row at the top."""
    import numpy as np
    from PIL import Image
    if file[-6:] not in PAGES: raise ValueError(f'{file}: {NAME} of an unknown language')
    if not fonts: load(folder)
    font, title, note = PAGES[file[-6:]]; a = np.asarray(image).astype(np.float32)/255; old = a.copy()

    def cut(x0, x1, y0, y1):  # how white each point is, beside its row's own colour
        c0, c1 = CLEAN.get(x0 + 1, (640, 1060)); light = old[y0:y1, x0:x1, :3].min(2); back = np.median(old[y0:y1, c0:c1, :3].min(2), 1)[:, None]; return np.clip((light - back)/(1 - back)*1.08 - .08, 0, 1)

    def put(mask, x, y, w, h):  # white, at a place between pixels
        W, H = int(w) + 3, int(h) + 3; X, Y = int(x) - 1, int(y) - 1; n = 4
        big = Image.fromarray(mask.astype(np.float32)).resize((max(1, round(w*n)), max(1, round(h*n))), Image.BICUBIC); sheet = Image.new('F', (W*n, H*n)); sheet.paste(big, (round((x - X)*n), round((y - Y)*n)))
        c = np.clip(np.asarray(sheet).reshape(H, n, W, n).mean((1, 3)), 0, 1)[..., None]; box = a[Y:Y + H, X:X + W]; alpha = c + box[..., 3:]*(1 - c)
        box[..., :3] = (c + box[..., :3]*box[..., 3:]*(1 - c))/np.maximum(alpha, 1e-6); box[..., 3:] = alpha

    def write(text, x, foot, size, own=font):  # size: a square letter's side; the page's own capitals are .9 of it. Returns the right edge
        for c in text:
            if c == ' ': x += .42*size; continue
            if own is None:
                x0, x1, y0, y1 = LETTERS[c]; s = .9*size/(y1 - y0); put(cut(x0 - 1, x1 + 1, y0 - 1, y1 + 5), x - s, foot - (y1 - y0 + 1)*s, (x1 - x0 + 2)*s, (y1 - y0 + 6)*s); x += (x1 - x0 + 3)*s
            else:
                field, left, top, step = fonts[own][c]; s = size/47; h, w = field.shape; m = 4
                fine = np.asarray(Image.fromarray(field).resize((w*m, h*m), Image.BICUBIC), np.float32)/255  # the edge is at one half
                put(np.clip((fine - .47)*12 + .5, 0, 1), x + left*s, foot - top*s, w*s, h*s); x += step*s
        return x

    # Rows between the page's clean left and right parts
    t = np.linspace(0, 1, 420)[:, None]
    for y in range(378, 606):
        left, right = old[y, 626:636].mean(0), old[y, 1061:1069].mean(0); x = 664 if y < 412 else 640; a[y, x:1060] = (left*(1 - t) + right*t)[x - 640:]
    write(title, 671, 408, 27)
    box = cut(703, 735, 431, 463)
    for x, text, own in zip(BOXES, ('English', '日本語', '简体中文'), (font, CINE, OPPO)):
        put(box, x - 2, 431, 32, 32); end = write(text, x + 38, MIDDLE + 8, 20 if text != 'English' else 19 if own is None else 21, own)
        if end > 1048: raise ValueError(f'{text}: too wide')
    write(note, 671, 499, 20)
    return Image.fromarray((np.clip(a, 0, 1)*255 + .5).astype(np.uint8), 'RGBA')


if __name__ == '__main__':  # python -I port/language.py <Gnosia_Data> <picture.png> <end of the file's name> <out.png>
    from PIL import Image
    redraw(Image.open(sys.argv[2]).convert('RGBA'), sys.argv[3], sys.argv[1]).save(sys.argv[4])
