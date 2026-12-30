"""Makes port/livearea, the pictures of the bubble and the LiveArea, from the 2019 Vita game's own. The bubble's colours are inverted, so that
the two games can be told apart. These pictures are the one exception to the rule that nothing of the game is kept here or shipped.
Usage: python -I port/livearea.py <copy of ur0:appmeta/PCSG01277> [out folder]"""
import sys
from pathlib import Path
from PIL import Image, ImageOps
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R/'references/radical/tools/web-builder'))
import livearea as la  # Radical's encoder and the console's rules for these pictures


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else R/'port/livearea'; c = src/'livearea/contents'
    p = {n: Image.open(f).convert('RGB') for n, f in {'icon0': src/'icon0.png', 'pic0': src/'pic0.png', 'bg0': c/'bg0.png', 'startup': c/'gnosia_startup.png'}.items()}
    p['icon0'] = ImageOps.invert(p['icon0']); p['bg0'] = la.cover_crop(p['bg0'], (840, 500)); p['startup'] = p['startup'].resize((280, 158), Image.LANCZOS)
    out.mkdir(parents=True, exist_ok=True)
    for n, im in p.items():  # 256 colours, dithered: without it the skies get bands
        (out/f'{n}.png').write_bytes(la.encode_png(im.quantize(palette=im.quantize(256, method=Image.Quantize.MEDIANCUT), dither=Image.Dither.FLOYDSTEINBERG)))
    (out/'template.xml').write_text(la.TEMPLATE_XML, encoding='utf-8', newline='\n')
    la.validate_livearea(la.collect_livearea_dir(out)); print(f'LiveArea pictures in {out}')


if __name__ == '__main__': main()
