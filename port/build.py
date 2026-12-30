"""Compiles the game's own code for this PC, or translates it for the Vita (--arch armv7 link il2cpp package), with Radical's direct-Mono pipeline (dn2cpp), from the installed game.
Usage: python -I port/build.py [--game <GNOSIA folder>] [Radical build.py options and stages]
The tools come from the Blasphemous port's .tooling (GNOSIA_TOOLING to change it); that folder is only read."""
import hashlib, json, os, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]; W = R/'work'; PACK = W/'pack'
T = Path(os.environ.get('GNOSIA_TOOLING', R.parent/'blasphemous_to_psvita/.tooling'))
args = sys.argv[1:]
game = Path(args[args.index('--game') + 1]) if '--game' in args else Path(r'C:\Program Files (x86)\Steam\steamapps\common\GNOSIA')
if '--game' in args: i = args.index('--game'); del args[i:i + 2]
sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
pin = json.loads((R/'port/game-build.json').read_text())
for name, want in pin['files'].items():
    if sha(game/'Gnosia_Data'/name) != want: sys.exit(f'{name} is not from {pin["name"]}: this port was made for that build only')
pack = json.loads((R/'port/pack/pack.json').read_text())
md = 'Gnosia_Data/Managed'
pack['game'] = {'scripting': 'mono', 'managed_dir': md, 'install': str(game),
                'builds': [{'name': pin['name'], 'files': {f'{md}/{f.name}': sha(f) for f in sorted((game/md).glob('*.dll'))}}]}
fix = lambda v: str(R/'port/pack'/v)
pack['vita']['cg_programs'] = str(R/pack['vita']['cg_programs'])  # made by port/shaders
pack['pass_sources'] = [fix(v) for v in pack['pass_sources']]
for a in pack['assemblies']:
    if 'replacement' in a: a['replacement']['sources'] = [fix(v) for v in a['replacement']['sources']]
PACK.mkdir(parents=True, exist_ok=True); (PACK/'game-pack.json').write_text(json.dumps(pack, indent=1))
sys.path.insert(0, str(R/'port'))
import clang_pc
C = W/'cache'; C.mkdir(exist_ok=True)
env = dict(os.environ, GNOSIA_CECIL=str(T/'kit/mono.cecil-0.11.6-net40/Mono.Cecil.dll'), RADICAL_CCACHE=str(W/'ccache'), RADICAL_OBJ_CACHE=str(C/'obj'),
           RADICAL_OBJ_CACHE_GB='6', RADICAL_BUILD_TIMES='off', RADICAL_BUILD_JOBS=os.environ.get('RADICAL_BUILD_JOBS', '3'), RADICAL_DOTNET=str(T/'dotnet11/dotnet.exe'),
           DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_GENERATE_ASPNET_CERTIFICATE='false', DOTNET_CLI_HOME=str(C/'dotnet-home'),
           NUGET_PACKAGES=str(C/'nuget'), RestoreSources=str(T/'kit/nuget-local'),
           PATH=os.pathsep.join([str(T/'gcc/mingw64/bin'), str(T/'venv/Scripts'), str(T/'dotnet11'), os.environ['PATH']]))
if 'il2cpp' in args and 'armv7' not in args: env['RADICAL_DN2CPP_CLANG'] = json.dumps(clang_pc.command(str(T/'gcc/mingw64/bin/g++.exe')))
sys.exit(subprocess.run([str(T/'venv/Scripts/python.exe'), '-I', str(R/'references/radical/tools/recovered/build.py'), '--pack', str(PACK), '--work', str(W),
                         '--backend', 'dn2cpp', *([] if 'armv7' in args else ['--dn2cpp-float-semantics', 'mono']), '--dn2cpp-no-root-all', '--preserve-list', str(R/'port/pack/preserve.txt'), *args], env=env, creationflags=0x4000).returncode)
