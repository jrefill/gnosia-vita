"""Texture and audio memory of each asset group, as shipped and compressed. Usage: python -I tools/memory.py (reads work/inventory.json)"""
import json,collections
inv=json.load(open('work/inventory.json'))
bpp={1:1,2:2,3:3,4:4,10:.5,12:1}
def px(ts,f=lambda t:bpp[t[3]]): return sum(t[1]*t[2]*f(t) for t in ts)/2**20
# opaque -> DXT1, alpha -> DXT5, scaled to 960/1280 per side
dxt=lambda t:.5 if t[3] in(3,10) else 1
print(f"{'file':16}{'tex':>5}{'as shipped':>12}{'DXT':>8}{'DXT 0.75x':>11}  MiB")
for r in inv['files']:
    if r['textures']:
        t=r['textures']; print(f"{r['file'].split('_assets')[0][:16]:16}{len(t):5}{px(t):12.1f}{px(t,dxt):8.1f}{px(t,dxt)*.5625:11.1f}  readable={sum(x[6] for x in t)}")
for r in inv['files']:
    if r['audio']:
        a=r['audio']; print(r['file'][:12],len(a),'clips',round(sum(x[6] for x in a)/2**20,1),'MiB compressed;',round(sum(x[3]*x[1]*48000*2 for x in a)/2**20),'MiB as PCM; load types',collections.Counter(x[4] for x in a))
for r in inv['files']:
    if r['containers']: print(r['file'].split('_assets')[0], [c[0] for c in r['containers'][:2]])
