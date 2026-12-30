"""Installs and runs the port on a real Vita through vitacompanion (FTP 1337, commands 1338), with Radical's console tools and their lock.
  python -I port/console.py <address> install [vpk]      a package (the one from work/vita-game)
  python -I port/console.py <address> data [folder]      the data folder made by stage.py; only files that changed are sent
  python -I port/console.py <address> card [folder]      the gnosia_vita folder that goes with the engine-only package, to ux0:data/gnosia_vita
  python -I port/console.py <address> look               what is installed and in our folders; changes nothing
  python -I port/console.py <address> game <run name> [--frames N] [--seconds S] [--shots a,b] [--input script] [--saves run] [--press 20:cross,25:start] [NAME=VALUE ...]
Only GNSA00001 and its own folders are touched, and nothing starts while another app is known to be open. Test saves are kept apart from
the player's (ux0:data/radical/Gnosia). --press pushes the console's own buttons, at seconds after the start
(ps leaves the game, and the word launch goes back to it). The log and shots go to work/runs/<run name>."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time, zipfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]; W = R/'work'; TOOLS = R/'references/radical/tools/vita-console'; sys.path.insert(0, str(TOOLS))
T = 'GNSA00001'; O = f'ux0:data/radical-game/{T}'; S = f'ux0:data/radical-test/{T}'; D = 'ux0:radical-data/gnosia/Data'; CARD = 'ux0:data/gnosia_vita'
STAGED = W/'vita3k-fs/ux0/radical-data/gnosia/Data'; LOCK = '%LOCALAPPDATA%/vita-port-kit/vita-device.lock'  # the one lock of every port's tools
ap = argparse.ArgumentParser(); ap.add_argument('host'); ap.add_argument('what', choices=['install', 'data', 'card', 'look', 'game']); ap.add_argument('name', nargs='?')
ap.add_argument('--frames', type=int, default=1200); ap.add_argument('--seconds', type=int, default=120); ap.add_argument('--shots'); ap.add_argument('--input'); ap.add_argument('--saves'); ap.add_argument('--press', default=''); ap.add_argument('env', nargs='*')
a = ap.parse_intermixed_args()
if 'GNOSIA_CONSOLE' not in os.environ:  # start again under the lock
    conf = W/'console.json'; conf.write_text(json.dumps({'consoles': {a.host: {'lock': LOCK}}})); os.environ['RADICAL_LOCAL_CONFIG'] = str(conf)
    import device
    env = dict(device.wrapper_env(a.host), GNOSIA_CONSOLE='1', PYTHONDONTWRITEBYTECODE='1')
    sys.exit(subprocess.call([sys.executable, '-I', str(TOOLS/'lock.py'), 'run', 'vita-device', 'gnosia: ' + a.what, '--wait', '60', '--', sys.executable, '-I', *sys.argv], env=env))
import device, run


def idle(c):
    """Our own game closed, and no other app known to be open. Older versions of vitacompanion can't tell (no "perf")."""
    c.awake(); time.sleep(1); print('quit:', c.cmd(f'quit {T}', timeout=4)); time.sleep(1); app = device.app_status(c)
    if app is None: print('this vitacompanion does not say whether another app is open')
    elif app != 'none': sys.exit(f'{app} is open on the Vita; close it first')


def install(c):
    vpk = Path(a.name).resolve() if a.name else W/'vita-game/radical_vita_game.vpk'; P = f'ux0:data/radical-console/pkg-{T}'; idle(c); t = time.time()
    if c.listing(P) is not None: c.remove_tree(P)
    with zipfile.ZipFile(vpk) as z:
        files = [i for i in z.infolist() if not i.is_dir()]
        for d in sorted({f'{P}/{i.filename}'.rsplit('/', 1)[0] for i in files}): c.mkdirs(d)
        for i in files:
            for left in range(4, -1, -1):  # a lost connection costs one file, not the whole package
                try: c.put_bytes(z.read(i), f'{P}/{i.filename}'); break
                except device.LOST as e:
                    if not left: raise
                    print(f'{i.filename}: {e}; again', flush=True); c.close(); time.sleep(5)
        print(f'{len(files)} files sent in {time.time() - t:.0f} s; promote:', c.cmd(f'promote {P}', timeout=60))
        bad = [i.filename for i in files if not i.filename.startswith('sce_sys/') and c.size(f'ux0:app/{T}/{i.filename}') != i.file_size]
        same = (c.get_or_none(f'ux0:app/{T}/eboot.bin') or b'') == z.read('eboot.bin')
    if c.listing(P) is not None: c.remove_tree(P)
    print('installed' if same and not bad else f'NOT installed: eboot same {same}, wrong {bad}'); return same and not bad


def look(c):
    print('app open:', device.app_status(c))
    for p in (f'ux0:app/{T}', CARD, 'ux0:radical-data/gnosia', 'ux0:data/radical/Gnosia/save', S, O): print(p, '->', c.listing(p))
    print('eboot.bin:', c.size(f'ux0:app/{T}/eboot.bin'), 'bytes; settings:', (c.get_or_none(f'ux0:app/{T}/radical-game.txt') or b'').decode()); return True


def data(c, src, D, note):
    """Sends changed files (by the hashes of the last send), and says the folder is whole only at the end."""
    if not (src/'globalgamemanagers').is_file(): sys.exit(f'{src} is not a data folder')
    idle(c); old = json.loads(c.get_or_none(note) or b'{}'); new, t, sent = {}, time.time(), 0
    here = {p.relative_to(src).as_posix(): p for p in sorted(src.rglob('*')) if p.is_file()}
    for d in sorted({f'{D}/{n}'.rsplit('/', 1)[0] for n in here}): c.mkdirs(d)
    for n, p in here.items():
        with open(p, 'rb') as f: h = hashlib.file_digest(f, 'sha256').hexdigest()
        size = p.stat().st_size
        if old.get(n) != h or c.size(f'{D}/{n}') != size:
            c.put(p, f'{D}/{n}', blocksize=1 << 20); sent += size
            if c.size(f'{D}/{n}') != size: sys.exit(f'{n}: wrong size after sending')
        new[n] = h; c.put_bytes(json.dumps({**{k: v for k, v in old.items() if k in here}, **new}).encode(), note)
    for n in set(old) - set(here):  # files an earlier send made that are gone now
        if c.size(f'{D}/{n}') is not None: c.remove(f'{D}/{n}')
    c.put_bytes(json.dumps(new).encode(), note)
    s = time.time() - t; print(f'{len(here)} files in place, {sent/2**20:.0f} MiB sent in {s:.0f} s ({sent/2**20/max(s, 1):.1f} MiB/s)'); return True


def game(c):
    out = W/'runs'/a.name; idle(c); run.empty_folder(c, O, keep=('shader-cache',))
    if out.exists(): shutil.rmtree(out)
    if c.listing(S) is not None: c.remove_tree(S)
    if a.saves:
        box = W/'runs'/a.saves/'sandbox/PLAYISM'
        for f in sorted(box.rglob('*')):
            if f.is_file(): r = f'{S}/{f.relative_to(box).as_posix()}'; c.mkdirs(r.rsplit('/', 1)[0]); c.put(f, r)
    lines = [f'frames {a.frames}', f'save_root {S}', 'env RADICAL_SYSTEM_LANGUAGE=English']
    if a.input: c.put(a.input, f'{O}/input.txt'); lines.append(f'env RADICAL_INPUT_SCRIPT={O}/input.txt')
    if a.shots: lines.append(f'env RADICAL_RENDER_SHOT={a.shots}')
    c.put_bytes(('\n'.join(lines + [f'env {e}' for e in a.env]) + '\n').encode(), f'{O}/run.txt'); how, t = 'time is up', time.time(); size, grew = 0, t
    presses = [(float(p.split(':')[0]), p.split(':')[1]) for p in a.press.split(',') if p]
    try:
        print('launch:', c.cmd(f'launch {T}', timeout=5))
        while time.time() - t < a.seconds:
            if presses:  # a button is down for a fifth of a second
                at, what = presses[0]
                if time.time() - t >= at: print(f'{time.time() - t:.0f} s: {what}:', c.cmd(f'launch {T}' if what == 'launch' else f'press {what};wait 200ms;release {what.split()[0]}', timeout=2)); presses.pop(0)
                time.sleep(.2); continue
            time.sleep(4); c.awake()
            try: log = c.get_or_none(f'{O}/radical.log') or b''
            except device.LOST: c.close(); continue
            if re.search(rb'RESULT exit -?\d+', log): how = 'ended'; break
            if len(log) != size: size, grew = len(log), time.time()
            if time.time() - grew > 45: how = 'the log stopped growing'; break  # it gets a line at least every 300 frames
        print(how, f'after {time.time() - t:.0f} s'); time.sleep(2)
    finally:
        print('quit:', c.cmd(f'quit {T}', timeout=4)); time.sleep(1)
        for f in ('run.txt', 'input.txt'):  # so that a start by hand is an ordinary one
            try: c.remove(f'{O}/{f}')
            except Exception: pass
    run.fetch_folder(c, O, out/'render', skip=('shader-cache',)); log = out/'render/radical.log'
    if not log.is_file(): print('no log'); return False
    for l in log.read_text('utf-8', 'replace').splitlines():
        if re.search(r'^E |RESULT|run \(frames|end: C heap|start-up: frame 0|done in', l): print(l[:330])
    return how == 'ended'


c = device.Console(a.host, screen='on')
try: ok = install(c) if a.what == 'install' else look(c) if a.what == 'look' else game(c) if a.what == 'game' \
    else data(c, Path(a.name).resolve() if a.name else W/'split-out/gnosia_vita', CARD, f'ux0:data/radical-console/sent-{T}.json') if a.what == 'card' \
    else data(c, Path(a.name).resolve() if a.name else STAGED, D, 'ux0:radical-data/gnosia/sent.json')
finally: c.close()
sys.exit(not ok)
