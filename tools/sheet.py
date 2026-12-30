"""One picture of a run's screenshots. Usage: sheet.py <run name> [columns]    (Pillow)"""
import re, sys
from pathlib import Path
from PIL import Image, ImageDraw
w = Path(__file__).resolve().parents[1]/'work/runs'/sys.argv[1]; cols = int(sys.argv[2]) if len(sys.argv) > 2 else 4
shots = sorted(w.glob('render/shot-*-backbuffer.png'), key=lambda p: int(p.name.split('-')[1]))
o = Image.new('RGB', (cols*480, -(-len(shots)//cols)*270))
for i, p in enumerate(shots):
    im = Image.open(p).convert('RGB').resize((480, 270)); ImageDraw.Draw(im).text((4, 4), p.name.split('-')[1], fill='red'); o.paste(im, (i % cols*480, i//cols*270))
o.save(w/'sheet.png'); print(w/'sheet.png')
