"""The Vita's button symbols in place of the Xbox letters in the game's controller pictures (textures.py uses it).
buttons.json says where the letters are: picture, end of the file's name (the language), and for each x, y, ring radius and letter."""
import json
from pathlib import Path
WHERE = json.loads(Path(__file__).with_suffix('.json').read_text('utf-8'))


def symbol(letter, dx, dy, r):
    """How far each point is from the symbol's line, in pixels: A cross, B circle, X square, Y triangle."""
    import numpy as np
    def line(ax, ay, bx, by):
        t = np.clip(((dx - ax)*(bx - ax) + (dy - ay)*(by - ay))/((bx - ax)**2 + (by - ay)**2), 0, 1); return np.hypot(dx - ax - t*(bx - ax), dy - ay - t*(by - ay))
    if letter == 'B': return abs(np.hypot(dx, dy) - .47*r)
    k = {'A': .40, 'X': .39, 'Y': .54}[letter]*r
    if letter == 'A': ends = [(-k, -k, k, k), (-k, k, k, -k)]
    elif letter == 'X': ends = [(-k, -k, k, -k), (k, -k, k, k), (k, k, -k, k), (-k, k, -k, -k)]
    else: a, b, c = (0, -k), (.87*k, .5*k), (-.87*k, .5*k); ends = [a + b, b + c, c + a]
    return np.minimum.reduce([line(*e) for e in ends])


def redraw(image, name, file):
    """image: RGBA, first row at the top. Takes each letter out (every row gets the colour beside the letter) and draws the symbol."""
    import numpy as np
    from PIL import Image
    spots = WHERE.get(name, {}).get(file[-6:], [])
    if not spots: return image
    a = np.asarray(image).astype(np.float32)/255
    for x, y, r, letter in spots:
        n = int(r) + 1; box = a[y - n:y + n + 1, x - n:x + n + 1]; dy, dx = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32); inside = np.hypot(dx, dy) < .78*r
        light = box[..., :3].min(2)*box[..., 3]
        for row in range(2*n + 1):
            i = np.nonzero(inside[row])[0]
            if not len(i): continue
            dark = i[np.argsort(light[row, i])[:max(2, len(i)//3)]]; back = box[row, dark].mean(0); box[row, i[light[row, i] > light[row, dark].mean() + .05]] = back
        c = np.clip(.075*r + .5 - symbol(letter, dx, dy, r), 0, 1)[..., None]; alpha = c + box[..., 3:]*(1 - c)
        box[..., :3] = (c + box[..., :3]*box[..., 3:]*(1 - c))/np.maximum(alpha, 1e-6); box[..., 3:] = alpha
    return Image.fromarray((a*255 + .5).astype(np.uint8), 'RGBA')
