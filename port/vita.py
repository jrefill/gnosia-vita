"""Builds Radical for the PS Vita on this PC (Radical's own recipe uses a Linux host over ssh; the CMake steps are the same).
Usage: python -I port/vita.py probe|game [-j N]
  probe   the engine alone, which also compiles shaders in Vita3K (port/vita3k.py shaders)
  game    the game's package, from work/recovered-build/armv7-dn2cpp (port/build.py --arch armv7 link il2cpp package)
Clang and LLD take the game's code (port/vita/llvm.py), GCC the engine. Libraries come from the local cache: nothing is downloaded."""
import argparse, os, shutil, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]; W = R/'work'
T = Path(os.environ.get('GNOSIA_TOOLING', R.parent/'blasphemous_to_psvita/.tooling'))
sys.path.insert(0, str(R/'port/vita'))
import llvm
ap = argparse.ArgumentParser(); ap.add_argument('what', choices=['probe', 'game']); ap.add_argument('-j', type=int, default=3); ap.add_argument('--test-controls', action='store_true')
a = ap.parse_args()
sdk = T/'vitasdk'; inc = str(R/'port/vita/include'); py = T/'venv/Scripts/python.exe'
env = dict(os.environ, VITASDK=sdk.as_posix(), CPLUS_INCLUDE_PATH=inc, C_INCLUDE_PATH=inc,
           PATH=os.pathsep.join([str(sdk/'bin'), str(T/'gcc/mingw64/bin'), str(T/'venv/Scripts'), os.environ['PATH']]))
d = {'CMAKE_TOOLCHAIN_FILE': (sdk/'share/vita.toolchain.cmake').as_posix(), 'CMAKE_BUILD_TYPE': 'Release', 'FETCHCONTENT_FULLY_DISCONNECTED': 'ON', 'RADICAL_VITA_LTO': 'OFF'}
for c in (T/'cache/fetch').iterdir(): d['FETCHCONTENT_SOURCE_DIR_' + c.name.rsplit('-', 1)[0].upper()] = c.as_posix()
B = W/f'vita-{a.what}'; B.mkdir(parents=True, exist_ok=True)
if a.what == 'game':
    P = W/'recovered-build/armv7-dn2cpp'; conf = P/'radical-game.txt'; text = conf.read_text('utf-8')
    for sub in ('typetrees',): shutil.rmtree(P/sub, ignore_errors=True)
    (P/'typetrees').mkdir(); shutil.copy(R/'references/radical/work/typetrees/2019.4.17f1.bin', P/'typetrees')
    cache = W/'shaders/shader-cache.bin'
    if cache.is_file(): shutil.copy(cache, P)
    for key, line in (('schemas ', 'schemas app0:typetrees'), ('shader_cache ', 'shader_cache app0:shader-cache.bin' if cache.is_file() else ''),
                      ('env RADICAL_AUDIO_KEEP_COMPRESSED', 'env RADICAL_AUDIO_KEEP_COMPRESSED=1'),  # the 99 sound effects take 50 MiB decoded
                      ('env RADICAL_VITA_PAD', 'env RADICAL_VITA_PAD=xbox'),  # the name Rewired knows; the Vita's own is not in its list for Windows
                      ('env RADICAL_SCENE_PREWARM', 'env RADICAL_SCENE_PREWARM=0')):  # or the fonts of every language are uploaded at the start
        if line and not any(l.startswith(key) for l in text.splitlines()): text += line + '\n'
    conf.write_text(text, 'utf-8', newline='\n')
    d |= {'RADICAL_VITA_GAME': P.as_posix(), 'RADICAL_AOT_BACKEND': 'dn2cpp', 'DN2CPP_ROOT': (R/'references/radical/work/dn2cpp').as_posix(), 'RADICAL_DN2CPP_OPT': '-O2',
          'RADICAL_VITA_TEST_CONTROLS': 'ON' if a.test_controls else 'OFF', 'RADICAL_GC_INCREMENTAL': 'ON', 'RADICAL_GC_TIME_SLICE_MS': '3'}


def step(cmd, log):
    with open(B/log, 'wb') as f: rc = subprocess.run([str(c) for c in cmd], env=env, stdout=f, stderr=subprocess.STDOUT, creationflags=0x4000).returncode
    if rc:
        lines = (B/log).read_text('utf-8', 'replace').splitlines()
        bad = [l[:300] for l in lines if any(w in l for w in ('error', 'Error', 'undefined reference', 'undefined symbol', 'multiple definition', llvm.SAYS))]
        sys.exit('\n'.join((bad or lines)[:40]) + f'\nfailed; see {B/log}')


step([T/'venv/Scripts/cmake.exe', '-S', R/'references/radical', '-B', B, '-G', 'Ninja', *(f'-D{k}={v}' for k, v in d.items())], 'cmake.log')
if a.what == 'game':
    why = llvm.use(R/'.tooling/zig/zig.exe', B, str(sdk/'bin/arm-vita-eabi-g++.exe'), str(py))
    print('Clang and LLD: ' + (why or 'in use'), flush=True)
    if why: sys.exit(1)
step([T/'gcc/mingw64/bin/ninja.exe', '-C', B, '-k', '0', f'-j{a.j}'], 'build.log')
for l in (B/'build.log').read_text('utf-8', 'replace').splitlines():
    if l.startswith(llvm.SAYS): print(l[:300])
for f in B.glob('*.vpk'): print(f.name, round(f.stat().st_size/2**20, 1), 'MiB')
