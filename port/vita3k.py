"""Runs a Vita build in this project's own Vita3K (its own settings and storage; the user's Vita3K isn't touched).
  python -I port/vita3k.py shaders     compiles the game's and the engine's Cg into work/shaders/shader-cache.bin
  python -I port/vita3k.py game <run name> [--frames N] [--seconds S] [--shots a,b] [--input script] [--saves run] [NAME=VALUE ...]
Stage the data first: python -I port/stage.py work/player/Gnosia_Data work/textures work/vita3k-fs/ux0/radical-data/gnosia/Data"""
import argparse, os, shutil, subprocess, sys, time, zipfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]; W = R/'work'; FS = W/'vita3k-fs/ux0'; EMU = R/'.tooling/vita3k/Vita3K.exe'; TITLE = 'GNSA00001'
T = Path(os.environ.get('GNOSIA_TOOLING', R.parent/'blasphemous_to_psvita/.tooling'))
sys.path.insert(0, str(R/'references/radical/tools/recovered'))


def install(vpk, title):
    app = FS/'app'/title
    if app.exists(): shutil.rmtree(app)
    with zipfile.ZipFile(vpk) as z: z.extractall(app)


def run(title, seconds, log, ends, out):
    """Runs until `log` holds one of `ends`, the emulator quits, or the time is up; then closes the emulator it started."""
    out.mkdir(parents=True, exist_ok=True); log.unlink(missing_ok=True); t0 = time.time(); why = 'out of time'
    with open(out/'vita3k.txt', 'wb') as f:
        p = subprocess.Popen([str(EMU), '-r', title], cwd=EMU.parent, stdout=f, stderr=subprocess.STDOUT)
        try:
            while time.time() - t0 < seconds:
                time.sleep(1)
                if p.poll() is not None: why = f'emulator quit ({p.returncode})'; break
                if log.exists() and any(e in log.read_text('utf-8', 'replace') for e in ends): why = 'finished'; time.sleep(2); break
        finally:
            if p.poll() is None: p.terminate(); p.wait(30)
    print(f'{why} after {time.time() - t0:.0f} s')
    return log.read_text('utf-8', 'replace') if log.exists() else ''


def shaders():
    import precompile_shaders as ps
    title, base, jobs_dir, out = 'RDCL00010', FS/'data/radical-engine', W/'cgjobs', W/'runs/vita-shaders'
    if jobs_dir.exists(): shutil.rmtree(jobs_dir)
    env = dict(os.environ, RADICAL_WINDOW='hidden', RADICAL_AUDIO='null', PATH=str(T/'gcc/mingw64/bin') + os.pathsep + os.environ['PATH'])
    subprocess.run([R/'references/radical/build/radical.exe', '--game', W/'player', '--frames', '1', '--schemas', R/'references/radical/work/typetrees', '--work', jobs_dir/'work',
                    '--cg-programs', W/'shaders/cg/cg-programs.txt', '--export-cg-jobs', jobs_dir], env=env, check=True, timeout=120, creationflags=0x4000,
                   stdout=open(W/'cgjobs.log', 'wb'), stderr=subprocess.STDOUT)
    install(W/'vita-probe/radical_vita.vpk', title); base.mkdir(parents=True, exist_ok=True)
    raw = (jobs_dir/'cg-jobs.bin').read_bytes(); (base/'compile-jobs.bin').write_bytes(raw); jobs = ps.parse_cg_jobs(raw)
    text = run(title, 540, base/'log.txt', ['RESULT '], out); (out/'log.txt').write_text(text, 'utf-8')
    print('\n'.join(l[:400] for l in text.splitlines() if ' E ' in l or l.startswith('E ') or 'cg-jobs' in l or 'RESULT' in l)[:6000])
    good = []
    for j in jobs:
        k = j['key'] if isinstance(j, dict) else j.key if hasattr(j, 'key') else j[0]; p = base/'shader-cache'/f'{k:016x}.gxp'
        if p.exists() and not ps.verify_rgxc_entry(p.read_bytes(), k): good.append((k, p.read_bytes()))
    print(f'{len(good)} of {len(jobs)} shaders compiled and valid')
    (W/'shaders/shader-cache.bin').write_bytes(ps.encode_cache_pack(good)); sys.exit(len(good) != len(jobs))


def game(a):
    base, box, out = FS/'data/radical-game'/TITLE, FS/'data/radical-test/gnosia', W/'runs'/a.name
    for d in (out, base, box):
        if d.exists(): shutil.rmtree(d)
    install(a.vpk or W/'vita-game/radical_vita_game.vpk', TITLE); base.mkdir(parents=True); box.mkdir(parents=True)
    if a.saves: shutil.copytree(W/'runs'/a.saves/'sandbox/PLAYISM', box, dirs_exist_ok=True)  # the Vita's path has no company folder
    lines = [f'frames {a.frames}', 'save_root ux0:data/radical-test/gnosia']
    if a.input: shutil.copyfile(a.input, base/'input.txt'); lines.append(f'env RADICAL_INPUT_SCRIPT=ux0:data/radical-game/{TITLE}/input.txt')
    if a.shots: lines.append(f'env RADICAL_RENDER_SHOT={a.shots}')
    (base/'run.txt').write_text('\n'.join(lines + [f'env {e}' for e in a.env]) + '\n', newline='\n')
    text = run(TITLE, a.seconds, base/'radical.log', ['RESULT ', 'uncaught C++ exception'], out); shutil.copytree(base, out/'render', ignore=shutil.ignore_patterns('shader-cache'))
    print('\n'.join(l[:300] for l in text.splitlines()[-25:]))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('what', choices=['game', 'shaders']); ap.add_argument('name', nargs='?', default='vita')
    ap.add_argument('--frames', type=int, default=600); ap.add_argument('--seconds', type=int, default=300); ap.add_argument('--shots')
    ap.add_argument('--input'); ap.add_argument('--vpk', type=Path); ap.add_argument('--saves'); ap.add_argument('env', nargs='*'); a = ap.parse_intermixed_args()
    shaders() if a.what == 'shaders' else game(a)
