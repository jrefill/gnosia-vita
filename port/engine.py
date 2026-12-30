"""Builds Radical for this PC from references/radical (already configured in its build folder).
Usage: python -I port/engine.py [ninja options]"""
import os, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]
T = Path(os.environ.get('GNOSIA_TOOLING', R.parent/'blasphemous_to_psvita/.tooling'))
env = dict(os.environ, PATH=os.pathsep.join([str(T/'gcc/mingw64/bin'), str(T/'venv/Scripts'), os.environ['PATH']]))
cmake = next((l.split('=', 1)[1] for l in (R/'references/radical/build/CMakeCache.txt').read_text().splitlines() if l.startswith('CMAKE_COMMAND:')), 'cmake')
sys.exit(subprocess.run([cmake, '--build', str(R/'references/radical/build'), '--target', 'radical', '--', '-j3', *sys.argv[1:]], env=env, creationflags=0x4000).returncode)
