"""Gnosia on the player's PC -> an installable PS Vita package. The patcher (vita_patcher/) unpacks its kit and the
tools it downloaded into a work folder and runs this there; nothing in the kit comes from the game but the LiveArea pictures.

Usage: patch.py --game <GNOSIA folder> [--out <file.vpk>] [--data-folder <folder>] [--jobs N] [--until <step>]
--out alone: one VPK with everything. With --data-folder too: a VPK with the engine alone, and the game's code and data in the
folder. --data-folder alone: only that folder, for a VPK that is installed already.

Every finished step leaves a stamp in work/done, so a run that was stopped goes on where it was. Lines for the window:
"@step <number> <of> <title>" and "@progress <done> <total>"; everything else is the log."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time, zipfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent/'vita')]
import llvm, ready, split

R = Path(__file__).resolve().parents[1]; T, W, RAD = R/'.tooling', R/'work', R/'references/radical'
EXE = '.exe' if os.name == 'nt' else ''
DOTNET = T/'dotnet'/f'dotnet{EXE}'
PLAYER, DATA = W/'player/Gnosia_Data', W/'vita-data/Data'
REPAIR, DN2CPP = R/'bin/repairs/RecoveredRepairs.dll', R/'bin/dn2cpp/dn2cpp.dll'
BUILD = W/'build'  # the generated C++ lives inside it: CMake then names objects by short relative paths
GAME_CODE = BUILD/'game'
TROPHIES = W/'trophies/TROPHY.TRP'
PACK = json.loads((R/'port/pack/pack.json').read_text('utf-8')); TITLE_ID, TITLE = PACK['vita']['title_id'], PACK['vita']['title']
KNOWN = json.loads((R/'port/game-build.json').read_text('utf-8'))
UNITY = '2019.4.17f1'
APP_DATA = 'data'  # the game's data inside the package
CARD_DATA = 'ux0:data/gnosia_vita'  # where it goes instead with --data-folder (the player copies the folder there)
MODULE = 'game.suprx'  # the game's code in that folder (port/vita/split.py)
DISK = {'data': 4, 'code': 2, 'compile': 2, 'package': 1}  # GiB a step needs free
# .NET's own class libraries, which dn2cpp takes from .NET 11 instead (as in Radical's tools/recovered/build.py).
BCL = {'mscorlib', 'netstandard', 'System', 'WindowsBase', 'Mono.Security', 'Mono.Posix', 'Mono.Btls.Interface', 'Mono.Simd', 'Mono.WebBrowser'}
is_bcl = lambda n: n in BCL or n.startswith(('System.', 'Microsoft.'))


class Failed(Exception): pass


def settings(card):
    """radical-game.txt: the title, where the game's data, shaders and type data are (in the package or on the memory card), and the
    engine's settings (port/vita.py says why each)."""
    data, rest = (CARD_DATA, CARD_DATA + '/') if card else (f'app0:/{APP_DATA}', 'app0:')
    return '\n'.join([f'title_id {TITLE_ID}', f'title {TITLE}', f'data {data}', f"platform {PACK['vita']['platform']}",
                      f'cg_programs {rest}cg/cg-programs.txt', f'schemas {rest}typetrees', *ready.SETTINGS]) + '\n'


def say(*a): print(*a, flush=True)
def progress(done, total): say(f'@progress {done} {total}')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while b := f.read(1 << 22): h.update(b)
    return h.hexdigest()


def environment():
    env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'DOTNET_', 'CMAKE', 'RADICAL_', 'GNOSIA_')) and k not in ('CC', 'CXX', 'CFLAGS', 'CXXFLAGS', 'CPPFLAGS', 'LDFLAGS')}
    return env | {'PYTHONUTF8': '1', 'DOTNET_ROOT': str(T/'dotnet'), 'DOTNET_CLI_TELEMETRY_OPTOUT': '1', 'DOTNET_NOLOGO': '1', 'DOTNET_SYSTEM_GLOBALIZATION_INVARIANT': '1',
                  'DOTNET_MULTILEVEL_LOOKUP': '0', 'RADICAL_LOCAL_CONFIG': str(W/'no-local-config.json'), 'RADICAL_CCACHE': 'off', 'GNOSIA_TOOLING': str(T)}


def run(cmd, log, env=None, cwd=None, watch=None):
    """Runs a program with its output in work/logs/<log>.txt; Failed with the end of it if it fails."""
    (W/'logs').mkdir(parents=True, exist_ok=True); path = W/'logs'/f'{log}.txt'; tail = []
    with open(path, 'w', encoding='utf-8', errors='replace') as f:
        p = subprocess.Popen([str(c) for c in cmd], env=env or environment(), cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding='utf-8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        for line in p.stdout:
            f.write(line); tail = (tail + [line.rstrip()])[-15:]
            if watch: watch(line)
    if p.wait():
        raise Failed(f'{log}: {Path(cmd[0]).name} ended with code {p.returncode}. Full log: {path}\n' + '\n'.join(x[:300] for x in tail))
    return path


def script(name, *a, log=None): return run([sys.executable, '-I', '-X', 'utf8', R/name, *a], log or Path(name).stem)
def tool(*a, log): return run([DOTNET, REPAIR, *a], log).read_text('utf-8')


# ---- steps ----------------------------------------------------------------------------------------------------------

def typetrees(a):
    script('references/radical/tools/typetrees/gen_schema.py', UNITY, '--out', W/'typetrees', log='typetrees')


def code(a):
    """C++ from the game's assemblies: the port's passes, what they reach, then dn2cpp. As Radical's tools/recovered/build.py does it."""
    base = W/'recovered'; il, linked = base/'il', base/'linked'
    if base.exists(): shutil.rmtree(base)
    il.mkdir(parents=True); linked.mkdir(); managed = a.data/'Managed'; names = [x['name'] for x in PACK['assemblies']]
    for f in managed.glob('*.dll'): shutil.copyfile(f, il/f.name)
    ours = [x for x in PACK['assemblies'] if 'replacement' in x]
    for x in ours: shutil.copyfile(R/f"bin/compat/{x['name']}.dll", il/f"{x['name']}.dll")
    for x in PACK['assemblies']:
        if x in ours: continue
        options = ['--rules', '-', *(o for p in x.get('passes', []) for o in ('--pass', p)), *(o for m in x.get('forbid_native', []) for o in ('--forbid-native', m))]
        tool('apply', x['name'], managed/f"{x['name']}.dll", il/f"{x['name']}.dll", base/'gate.txt', *options, log=f"repair-{x['name']}")
    for x in ours:
        for user in x['replacement'].get('bound_by', []): tool('bind', il/f'{user}.dll', x['name'], il, log=f"bind-{x['name']}-{user}")
    for f in il.glob('*.dll'):
        if is_bcl(f.stem): f.unlink()
    closure = [l.strip() for l in tool('closure', il, *names, log='closure').splitlines() if l.strip()]
    lost = [l[8:] for l in closure if l.startswith('missing ') and not is_bcl(l[8:])]
    if lost: raise Failed('Assemblies not found: ' + ', '.join(lost))
    if missing := [n for n in names if n not in closure]: raise Failed('Assemblies left out: ' + ', '.join(missing))
    for n in closure:
        if (il/f'{n}.dll').is_file(): shutil.copyfile(il/f'{n}.dll', linked/f'{n}.dll')
    sys.path.insert(0, str(RAD/'tools/recovered'))
    import engine_classes, persistent_calls
    if persistent_calls.uses_ui_toolkit(a.data): raise Failed('The game data uses UI Toolkit, which this port does not expect')
    targets, _ = persistent_calls.scan(a.data); persistent_calls.write_tsv(targets, base/'persistent-calls.tsv')
    classes, _ = engine_classes.scan(a.data); engine_classes.write_list(classes, base/'engine-classes.txt')
    if GAME_CODE.exists(): shutil.rmtree(GAME_CODE)
    (GAME_CODE/'cpp').mkdir(parents=True); root = linked/f'{names[0]}.dll'
    cmd = [DOTNET, DN2CPP, root, '-o', GAME_CODE/'cpp', '--auto-ref', '--no-ildiet', '--no-root-all']
    for f in sorted(linked.glob('*.dll')):
        if f.name.lower() != root.name.lower(): cmd += ['-r', f]
    for n in names: cmd += ['--root-assembly', n]
    cmd += ['--preserve-list', R/'port/pack/preserve.txt', '--persistent-calls', (base/'persistent-calls.tsv').as_posix(), '--engine-classes', (base/'engine-classes.txt').as_posix()]
    run(cmd, 'dn2cpp', cwd=GAME_CODE)
    if not (GAME_CODE/'cpp/generated.cpp').is_file(): raise Failed('dn2cpp wrote no code; see work/logs/dn2cpp.txt')
    say(f"{len(list((GAME_CODE/'cpp').glob('*.cpp')))} C++ files")


def data(a):
    """The game's data with its bundles unpacked beside it."""
    if PLAYER.parent.exists(): shutil.rmtree(PLAYER.parent)
    script('port/data.py', a.data, PLAYER)


def shaders(a):
    for d in ('shaders', 'cg'):
        if (W/d).exists(): shutil.rmtree(W/d)
    script('port/shaders/extract.py', PLAYER, W/'shaders', log='shaders-extract')
    script('port/shaders/translate.py', W/'shaders', W/'cg', '--no-check', log='shaders-translate')


def textures(a):
    if (W/'textures').exists(): shutil.rmtree(W/'textures')
    script('port/textures.py', PLAYER, W/'textures'); progress(3, 4)
    script('port/stage.py', PLAYER, W/'textures', DATA)
    shutil.rmtree(PLAYER.parent)  # 1.9 GiB nothing needs any more


def compile_(a):
    """The game's C++ (port/vita/llvm.py), and the engine if the kit's own does not fit (port/ready.py)."""
    sdk = T/'vitasdk'; env = environment(); env |= {'VITASDK': sdk.as_posix(), 'PATH': os.pathsep.join([str(sdk/'bin'), env.get('PATH', os.defpath)])}
    inc = (R/'port/vita/include').as_posix(); env |= {'CPLUS_INCLUDE_PATH': inc, 'C_INCLUDE_PATH': inc}
    (GAME_CODE/'radical-game.txt').write_text(settings(False), newline='\n')
    for d in ('cg', 'typetrees'):
        if (GAME_CODE/d).exists(): shutil.rmtree(GAME_CODE/d)
        shutil.copytree(W/d, GAME_CODE/d)
    import cmake, ninja  # the wheels' programs
    cm, nj = Path(cmake.CMAKE_BIN_DIR)/f'cmake{EXE}', Path(ninja.BIN_DIR)/f'ninja{EXE}'
    run([cm, '-S', RAD, '-B', BUILD, '-G', 'Ninja', *ready.definitions(RAD, R/'fetch', sdk, GAME_CODE, nj, Path(sys.executable))], 'cmake', env=env)
    kit = json.loads((R/'kit.json').read_text('utf-8'))['files']
    why = ready.use(R/'engine', BUILD, kit, sdk, {BUILD: '@build', sdk: '@sdk', R: '@'})
    say(f'The engine is compiled too: {why}' if why else 'The engine comes ready-made')
    why = llvm.use(T/f'zig/zig{EXE}', BUILD, sdk/f'bin/arm-vita-eabi-g++{EXE}', sys.executable)
    say(f"Compiling with VitaSDK's GCC, which takes much longer than Clang: {why}" if why else 'Compiling with Clang')
    def watch(line):
        m = re.match(r'\[(\d+)/(\d+)\]', line)
        if m: progress(*m.groups())
        elif line.startswith(llvm.SAYS): say(line[len(llvm.SAYS):].rstrip())
    halves = split.Build(BUILD, sdk, EXE) if a.data_folder else None
    run([nj, '-C', BUILD, f'-j{a.jobs}', *(halves.targets(a.out) if halves else [])], 'compile', env=env, watch=watch)
    if not halves: return
    say('Linking the game code for the data folder')
    try:
        split.game(halves, BUILD/'split-game', RAD, BUILD/MODULE)
        if not a.out: return
        split.engine(halves, BUILD/'split-engine', RAD, BUILD/'engine.bin', f'{CARD_DATA}/{MODULE}')
        # As hosts/vita/game.cmake makes it: ATTRIBUTE2=12 asks for the console's extended memory.
        halves.run('vita-mksfoex', '-d', 'ATTRIBUTE2=12', '-s', 'APP_VER=01.00', '-s', f'TITLE_ID={TITLE_ID}', TITLE, BUILD/'engine.sfo')
    except (OSError, ValueError, subprocess.CalledProcessError) as e: raise Failed(f'The game code could not be linked: {e}')


def trophies(a):
    """The trophy pack, which is part of the VPK. Without Steam's list of the achievements there is none: the package is made all the same, and this step runs again the next time."""
    if not a.out: return False
    say(script('port/trophies.py', a.data, TROPHIES.parent).read_text('utf-8').strip()); return TROPHIES.is_file()


def package(a):
    """The finished package: the program, its LiveArea pictures and trophies, its shaders and the game's data. With --data-folder the
    VPK keeps only the engine's side, and a folder for the memory card's CARD_DATA gets the rest, the game's code included."""
    folder = a.data_folder and a.data_folder.with_name(a.data_folder.name + '.part'); part = a.out and a.out.with_name(a.out.name + '.part')
    files = {p.relative_to(DATA).as_posix(): p for p in sorted(DATA.rglob('*')) if p.is_file()}
    if folder:
        files[MODULE] = BUILD/MODULE
        for d in ('cg', 'typetrees'): files |= {f'{d}/{p.relative_to(W/d).as_posix()}': p for p in sorted((W/d).rglob('*')) if p.is_file()}
    total = sum(p.stat().st_size for p in files.values()); done = 0
    art = {f"sce_sys/{'' if p.name in ('icon0.png', 'pic0.png') else 'livearea/contents/'}{p.name}": p for p in sorted((R/'port/livearea').iterdir())}

    def copy(src, dst):
        nonlocal done
        with open(src, 'rb') as f:
            while b := f.read(1 << 22): dst.write(b); done += len(b); progress(done >> 20, total >> 20)
    try:
        if a.out:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                if folder:
                    z.write(BUILD/'engine.sfo', 'sce_sys/param.sfo'); z.write(BUILD/'engine.bin', 'eboot.bin'); z.writestr('radical-game.txt', settings(True), zipfile.ZIP_DEFLATED)
                else:
                    with zipfile.ZipFile(BUILD/'radical_vita_game.vpk') as src:
                        for i in src.infolist():
                            if i.filename not in art: z.writestr(i.filename, src.read(i), zipfile.ZIP_DEFLATED)
                for n, p in art.items(): z.write(p, n, zipfile.ZIP_STORED)
                z.write(R/'licenses.txt', 'licenses.txt')
                if TROPHIES.is_file(): z.write(TROPHIES, f'sce_sys/trophy/{TITLE_ID}_00/TROPHY.TRP', zipfile.ZIP_STORED)
                for name, p in ({} if folder else files).items():
                    info = zipfile.ZipInfo(f'{APP_DATA}/{name}', (2024, 1, 1, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED; info.file_size = p.stat().st_size
                    with z.open(info, 'w') as o: copy(p, o)
            check(part, files, bool(folder))
        if folder:
            check_folder(files)
            if folder.exists(): shutil.rmtree(folder)
            for name, p in files.items():
                to = folder/name; to.parent.mkdir(parents=True, exist_ok=True)
                with open(to, 'wb') as o: copy(p, o)
            if a.data_folder.exists(): shutil.rmtree(a.data_folder)
            os.replace(folder, a.data_folder)
        if part: os.replace(part, a.out)
    finally:
        if part: part.unlink(missing_ok=True)
        if folder and folder.exists(): shutil.rmtree(folder)


DATA_FILES = ('globalgamemanagers', 'level0', 'radical-first-use.txt', 'radical-textures/manifest.bin')
GAME_FILES = ('cg/cg-programs.txt', f'typetrees/{UNITY}.bin')  # the game's too, but beside the data in a one-file package
# All that a VPK beside a data folder may hold: nothing of the game's code, shaders or data.
ENGINE_ONLY = re.compile(r'eboot\.bin|radical-game\.txt|licenses\.txt|sce_sys/(param\.sfo|icon0\.png|pic0\.png|livearea/contents/[^/]+|trophy/[^/]+/TROPHY\.TRP)')


def check(vpk, files, card):
    if not card and (lacking := [n for n in DATA_FILES if n not in files]): raise Failed(f'The data lacks {lacking[0]}')
    with zipfile.ZipFile(vpk) as z:
        names = set(z.namelist())
        for n in ['eboot.bin', 'sce_sys/param.sfo', 'radical-game.txt', *([] if card else [*GAME_FILES, *(f'{APP_DATA}/{n}' for n in files)])]:
            if n not in names: raise Failed(f'The package lacks {n}')
        if card and (bad := [n for n in sorted(names) if not ENGINE_ONLY.fullmatch(n)]): raise Failed(f'The package holds {bad[0]}, which belongs in the data folder')
        if z.read('eboot.bin')[:4] != b'SCE\0': raise Failed('eboot.bin is not a Vita program')
        if z.read('radical-game.txt').decode() != settings(card): raise Failed('The package looks for its data in the wrong place')


def check_folder(files):
    if lacking := [n for n in (*DATA_FILES, *GAME_FILES, MODULE) if n not in files]: raise Failed(f'The data lacks {lacking[0]}')
    with open(files[MODULE], 'rb') as f:
        if f.read(4) != b'SCE\0': raise Failed(f'{MODULE} is not a Vita program')


STEPS = [('typetrees', 'Writing type data', typetrees), ('code', 'Translating the game code to C++', code), ('data', 'Unpacking the game data', data),
         ('shaders', 'Translating shaders', shaders), ('textures', 'Packing textures', textures), ('compile', 'Compiling (the long part)', compile_), ('trophies', 'Making the trophies', trophies), ('package', 'Writing the package', package)]


def game_data(folder):
    for d in (folder, folder/'Gnosia_Data'):
        if (d/'globalgamemanagers').is_file() and (d/'Managed/Assembly-CSharp.dll').is_file(): return d.resolve()
    raise Failed(f'{folder} does not hold Gnosia (no Gnosia_Data in it)')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--game', type=Path, required=True); ap.add_argument('--out', type=Path)
    ap.add_argument('--data-folder', type=Path, help=f"write the game's code and data to this folder, for {CARD_DATA}, instead of into the VPK; without --out, only this")
    ap.add_argument('--jobs', type=int, default=2); ap.add_argument('--until', choices=[s[0] for s in STEPS]); a = ap.parse_args()
    if not (a.out or a.data_folder): ap.error('--out, --data-folder or both')
    a.data, a.out = game_data(a.game), a.out and a.out.resolve(); a.data_folder = a.data_folder and a.data_folder.resolve()
    if a.data_folder and a.data_folder.exists() and not (a.data_folder/'radical-first-use.txt').is_file():
        raise Failed(f'{a.data_folder} exists and is not a data folder of this port: choose another place')
    for out in filter(None, (a.out, a.data_folder)):
        if a.data.parent in out.parents or out == a.data.parent: raise Failed("The output can't be saved inside the game's folder")
    say('Checking the game files'); seen = {n: sha(a.data/n) if (a.data/n).is_file() else '' for n in KNOWN['files']}
    if seen != KNOWN['files']:
        raise Failed(f"This is not the version of the game the port was made for ({KNOWN['name']}). Update it in Steam, or verify its files there.")
    key = hashlib.sha256(json.dumps([sha(R/'kit.json'), seen]).encode()).hexdigest()
    done = W/'done'; done.mkdir(parents=True, exist_ok=True); t0 = time.time()
    for n, (name, title, fn) in enumerate(STEPS, 1):
        stamp = done/name; mark = key + (' ' + '+'.join(k for k, v in (('vpk', a.out), ('folder', a.data_folder)) if v) if name == 'compile' else '')  # each kind of package links its own
        if name != 'package' and stamp.is_file() and stamp.read_text() == mark: continue
        for later in STEPS[n - 1:]: (done/later[0]).unlink(missing_ok=True)
        say(f'@step {n} {len(STEPS)} {title}'); t = time.time(); free = shutil.disk_usage(W).free / 2**30
        if free < DISK.get(name, 0): raise Failed(f"{title}: {DISK[name]} GB of free space needed on the work folder's drive, {free:.1f} GB left")
        fn(a) is False or stamp.write_text(mark); say(f'{title}: {time.time() - t:.0f} s')
        if name == a.until: return
    made = ([f'{a.out} ({a.out.stat().st_size >> 20} MB)'] if a.out else []) + ([str(a.data_folder)] if a.data_folder else [])
    say(f'Done in {(time.time() - t0) / 60:.0f} min: ' + ' and '.join(made))


if __name__ == '__main__':
    try: main()
    except Failed as e: say(f'@error {e}'); sys.exit(1)
