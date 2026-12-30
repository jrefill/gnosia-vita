"""Runs the game in Radical on this PC, hidden and silent, always for a fixed number of frames.
Usage: run.py <run name> [--frames N] [--shots 60,600] [--input <script>] [--saves <earlier run>] [--visible] [KEY=VALUE env ...]
Everything it writes (log, shots, saves) goes to work/runs/<run name>; the real game's saves aren't touched."""
import argparse, os, re, shutil, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]
T = Path(os.environ.get('GNOSIA_TOOLING', R.parent/'blasphemous_to_psvita/.tooling'))
ap = argparse.ArgumentParser(); ap.add_argument('name'); ap.add_argument('--frames', type=int, default=600); ap.add_argument('--shots')
ap.add_argument('--input'); ap.add_argument('--saves'); ap.add_argument('--visible', action='store_true'); ap.add_argument('--timeout', type=int, default=100); ap.add_argument('env', nargs='*')
a = ap.parse_intermixed_args()
w = R/'work/runs'/re.sub(r'[^\w-]', '_', a.name)
if w.exists(): shutil.rmtree(w)
(w/'cwd').mkdir(parents=True)
if a.saves: shutil.copytree(R/'work/runs'/a.saves/'sandbox', w/'sandbox')  # start from the saves another run left
env = dict(os.environ, RADICAL_AUDIO='null', RADICAL_FIXED_DT='60', PATH=str(T/'gcc/mingw64/bin') + os.pathsep + os.environ['PATH'])
if not a.visible: env['RADICAL_WINDOW'] = 'hidden'
if a.shots: env['RADICAL_RENDER_SHOT'] = a.shots
if a.input: env['RADICAL_INPUT_SCRIPT'] = str(Path(a.input).resolve())
env.update(e.split('=', 1) for e in a.env)
cmd = [R/'references/radical/build/radical.exe', '--game', R/'work/player', '--game-assembly', R/'work/recovered-build/x64-dn2cpp/GameAssembly.dll',
       '--frames', str(a.frames), '--work', w, '--schemas', R/'references/radical/work/typetrees']
t = time.time()
with open(w/'log.txt', 'wb') as f:
    try: rc = subprocess.run(cmd, cwd=w/'cwd', env=env, stdout=f, stderr=subprocess.STDOUT, timeout=a.timeout, creationflags=0x4000).returncode
    except subprocess.TimeoutExpired: rc = 'timeout'
print(f'exit {rc} after {time.time() - t:.0f} s; log {w/"log.txt"}')
sys.exit(rc != 0)
