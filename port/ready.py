"""The engine, compiled ahead of time (packaging/build_kit.py) and put into the player's build.

The build is configured as if everything were compiled. use() then takes the engine's compile steps out of build.ninja and
puts the finished files where they would have come out, so the link is the same. It does so only if the sources, the
compiler and every step's options are those the files were made with; otherwise everything is compiled as before."""
import hashlib, json, re, shutil
from pathlib import Path

GAME = 'radical_game_code'  # compiled on the player's PC, always
UNUSED = 'radical_probes'  # diagnostics no game links
LOOSE = ('radical_runtime', 'radical_vita_game')  # linked as object files; the other targets are libraries
FORMAT = 1
# radical-game.txt's lines beyond the title and the places of things: as port/vita.py explains each.
SETTINGS = ['env RADICAL_AUDIO_KEEP_COMPRESSED=1', 'env RADICAL_VITA_PAD=xbox', 'env RADICAL_SCENE_PREWARM=0']


def definitions(rad, fetch, sdk, game, ninja, python):
    """CMake's settings for the Vita build: the same for the kit's engine and the player's build."""
    defs = {'CMAKE_TOOLCHAIN_FILE': f'{sdk.as_posix()}/share/vita.toolchain.cmake', 'CMAKE_MAKE_PROGRAM': ninja.as_posix(), 'CMAKE_BUILD_TYPE': 'Release',
            'FETCHCONTENT_FULLY_DISCONNECTED': 'ON', 'Python3_EXECUTABLE': python.as_posix(), 'RADICAL_VITA_GAME': game.as_posix(),
            'RADICAL_AOT_BACKEND': 'dn2cpp', 'DN2CPP_ROOT': (rad/'work/dn2cpp').as_posix(), 'RADICAL_VITA_HEAP_MB': '0', 'RADICAL_DN2CPP_OPT': '-O2',
            'RADICAL_VITA_LTO': 'OFF', 'RADICAL_VITA_TEST_CONTROLS': 'OFF', 'RADICAL_GC_INCREMENTAL': 'ON', 'RADICAL_GC_TIME_SLICE_MS': '3',
            'RADICAL_MIN_THREAD_STACK_KB': '64'}  # what port/vita.py's build has, which was tested
    for d in sorted(fetch.iterdir()): defs[f'FETCHCONTENT_SOURCE_DIR_{d.name.upper()}'] = d.as_posix()
    return [f'-D{k}={v}' for k, v in defs.items()]


def sources(files):
    """One hash for all the engine is compiled from. files: kit.json's {name: hash}."""
    ours = {n: h for n, h in files.items() if n.startswith(('references/radical/', 'fetch/', 'port/vita/include/'))}
    return hashlib.sha256(json.dumps(ours, sort_keys=True).encode()).hexdigest()


def compiler(sdk):
    """VitaSDK's own list of what it was built from, without the time: the Windows and Linux builds of a snapshot agree."""
    return [' '.join(l.split()) for l in (sdk/'version_info.txt').read_text('utf-8').splitlines() if l.strip() and not l.startswith('Built at')]


def _steps(text):
    """build.ninja's blocks: (block, target or None, kind, outputs, inputs, variables)"""
    for block in re.split(r'(?<=\n)\n+', text):
        m = re.search(r'(?m)^build (.+?): (?:(?:C|CXX|ASM)_(COMPILER|STATIC_LIBRARY_LINKER)__(\w+?)(?:_unscanned)?_Release) (.*)$', block)
        if not m: yield block, None, None, None, None, None; continue
        plain = lambda s: s.replace('$:', ':').split(' | ')[0].split(' || ')[0].split()
        yield block, m[3], m[2], plain(m[1]), plain(m[4]), dict(re.findall(r'(?m)^  (\w+) = (.*)$', block))


def plan(ninja_file, places):
    """(build.ninja without the engine's steps, the files that must be there instead, a hash of the steps taken out).
    places: {folder: name}, for paths that differ from PC to PC."""
    kept, need, options = [], [], []
    for block, target, kind, outs, ins, var in _steps(ninja_file.read_text('utf-8')):
        if target in (None, GAME, UNUSED): kept.append(block); continue
        if kind == 'STATIC_LIBRARY_LINKER' or target in LOOSE: need += outs
        if kind == 'COMPILER':
            o = ' '.join(var.get(k, '') for k in ('DEFINES', 'INCLUDES', 'FLAGS')).replace('$:', ':').replace('\\', '/')
            for folder, name in places.items(): o = o.replace(folder.as_posix(), name)
            options.append([target, ins[0].rsplit('/', 1)[-1], ' '.join(x for x in o.split() if not x.startswith('-ffile-prefix-map='))])
    return '\n'.join(kept), need, hashlib.sha256(json.dumps(sorted(options)).encode()).hexdigest()


def use(ready, build, files, sdk, places):
    """Puts the finished engine into a configured build. Returns why not, or nothing."""
    try: made = json.loads((ready/'engine.json').read_text('utf-8'))
    except (OSError, ValueError): return 'the kit has none'
    if made.get('format') != FORMAT or made['sources'] != sources(files): return 'it was made from other sources'
    if made['compiler'] != compiler(sdk): return 'it was made with another compiler'
    text, need, options = plan(build/'build.ninja', places)
    if made['options'] != options: return 'it was made with other options'
    if set(made['files']) != set(need): return 'its files are not those this build links'
    for name, digest in made['files'].items():
        data = (ready/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest: return f'{name} is damaged'
        to = build/name; to.parent.mkdir(parents=True, exist_ok=True)
        if not to.is_file() or to.read_bytes() != data: to.write_bytes(data)
    (build/'build.ninja').write_text(text, 'utf-8', newline='\n')
    return ''
