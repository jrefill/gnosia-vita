"""The game's C++ compiled by Clang and the program linked by LLD, in place of VitaSDK's GCC and ld: about 4 minutes, not 40.

Both come in one program, Zig. use() has the configured build call this file, which then stands before every g++ command:
    llvm.py compile|link <llvm.json> <g++> <arguments>...
It says the same to Clang or LLD. What they don't take goes to g++ as it was, one file at a time: the objects fit together.
The engine stays GCC's, so Clang must lay out everything as GCC does. ABI is what it would do otherwise, and use() compiles
abi.cpp with both to see that they agree."""
import contextlib, json, os, re, shlex, struct, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = ['--target=armv7a-none-eabihf', '-mcpu=cortex-a9', '-mfpu=neon', '-mfloat-abi=hard', '-D__vita__']
FAST = {'INT_FAST8': 'int', 'UINT_FAST8': 'unsigned int', 'INT_FAST16': 'int', 'UINT_FAST16': 'unsigned int', 'WINT': 'unsigned int'}
ABI = ['-fshort-enums', '-fsigned-char', '-femulated-tls', *(f'-U__{k}_TYPE__' for k in FAST), *(f'-D__{k}_TYPE__={v}' for k, v in FAST.items()), '-D__SIG_ATOMIC_TYPE__=int']
# LLD's defaults that are wrong here. target2: how the exception tables name their types (the first catch crashes otherwise).
# pic-veneer: jumps too long for one instruction must not hold an address, as the console loads the program anywhere.
LINK = ['--target2=rel', '--pic-veneer', '-T', (HERE/'vita-lld.ld').as_posix()]
GAME, PROGRAM = 'radical_game_code', 'radical_vita_game'
SAYS = 'llvm: '  # before the lines port/vita.py passes on


def tell(text): print(SAYS + text, flush=True)


def output(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors='replace')
    if r.returncode: raise OSError(f'{Path(str(cmd[0])).name} ended with {r.returncode}: {(r.stderr or r.stdout)[-1500:]}')
    return r


def headers(gxx, own):
    """GCC's header folders in its order, with Clang's own in place of GCC's own."""
    found = output([gxx, '-mthumb', '-E', '-v', '-x', 'c++', HERE/'abi.cpp', '-o', '-']).stderr.split('search starts here:')[-1].split('End of')[0]
    out = []
    for line in filter(None, map(str.strip, found.splitlines())):
        p = Path(line).resolve().as_posix(); p = own.as_posix() if '/lib/gcc/' in p and '/c++/' not in p else p
        if p not in out: out.append(p)
    return [x for p in out for x in ('-isystem', p)]


def clang(conf, args):
    """The arguments of a g++ compile command, for Clang."""
    out, header, given = [], 'c++-header' in args, iter(args)
    for a in given:
        if a == '-include':
            pch = next(given)
            if not header: out += ['-include-pch', pch + '.gch']
        elif not a.startswith(('-W', '-l')): out.append(a)
    if header: out[-1] = out[-1].removesuffix('.cxx')  # cmake_pch.hxx.cxx is empty: g++ gets the header by -include
    elif '-x' not in out: out[out.index('-c'):0] = ['-x', 'c++']
    return [*conf['clang'], *TARGET, '-nostdinc', '-nostdinc++', *conf['headers'], *ABI, '-w', *out]


def layout(assembly):
    """The numbers of abi.cpp's table, and whether thread-locals are the emulated ones."""
    numbers, table = [], re.sub(r'\s[@#].*', '', assembly).split('\nTABLE:')[1]
    for l in table.splitlines():
        w = l.split()
        if not w: continue
        if w[0] in ('.word', '.long'): numbers.append(int(w[1], 0))
        elif w[0] in ('.space', '.zero'): numbers += [0]*(int(w[1])//4)
        elif w[0] == '.size' or not w[0].startswith('.'): break
    return numbers, '__emutls_v.' in assembly


def use(zig, build, gxx, python):
    """Sets a configured build up for Clang and LLD. Returns why not, or nothing."""
    try:
        if not zig.is_file(): return 'it is not there'
        conf = {'clang': [str(zig), 'clang'], 'lld': [str(zig), 'ld.lld'], 'headers': headers(gxx, zig.parent/'lib/include'), 'lock': str(build/'llvm.lock')}
        test = ['-std=gnu++17', '-mthumb', '-O2', '-S', '-o', '-', '-c', str(HERE/'abi.cpp')]
        theirs, ours = (layout(output(c).stdout) for c in ([gxx, '-w', *test], clang(conf, test)))
        if theirs != ours or len(theirs[0]) < 30: return f'it lays data out differently: {ours} instead of {theirs}'
        path = build/'CMakeFiles/rules.ninja'; text = path.read_text('utf-8'); (build/'llvm.json').write_text(json.dumps(conf), 'utf-8')
        for rule, what in ((f'CXX_COMPILER__{GAME}_unscanned_Release', 'compile'), (f'CXX_EXECUTABLE_LINKER__{PROGRAM}_Release', 'link')):
            before = ' '.join(f'"{w}"' for w in (python, '-I', HERE/'llvm.py', what, build/'llvm.json')).replace('$', '$$')
            text, n = re.subn(rf'(rule {rule}\n(?:  .*\n)*?  command = .*?)("[^"&]*arm-vita-eabi-g\+\+[^"&]*"|[^\s"}}]*arm-vita-eabi-g\+\+\S*)', lambda m: f'{m[1]}{before} {m[2]}', text, count=1)
            if n != 1: return f'the build has no rule {rule}'
        path.write_text(text, 'utf-8', newline='\n')
    except (OSError, ValueError, IndexError) as e: return str(e)
    return ''


@contextlib.contextmanager
def alone(path):
    """One process at a time in here. The system lets go of the lock if one is ended."""
    with open(path, 'a+b') as f:
        while True:
            try:
                if os.name == 'nt': import msvcrt; f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else: import fcntl; fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError: time.sleep(.2)
        yield


def compile_(conf, gxx, args):
    out = Path(args[args.index('-o') + 1]); pch = next((Path(b + '.gch') for a, b in zip(args, args[1:]) if a == '-include'), None)
    if 'c++-header' not in args and pch and pch.is_file():
        with pch.open('rb') as f:
            if f.read(4) != b'CPCH': return subprocess.run([gxx, *args]).returncode  # GCC had to make the header, so all is GCC's
    for _ in range(2):  # twice: it may only have been short of memory
        r = subprocess.run(clang(conf, args), capture_output=True, text=True, errors='replace')
        if not r.returncode and out.is_file(): return 0
    tell(f'Clang did not compile {Path(args[-1]).name}, GCC does it: {next((l for l in r.stderr.splitlines() if "error" in l), r.stderr[-300:])}')
    out.unlink(missing_ok=True)
    with alone(conf['lock']): return subprocess.run([gxx, *args]).returncode  # it cannot use Clang's header, and takes up to 3.5 GB


def expand(args):
    """@files opened: g++ would pass on files of its own, which are gone when it has ended."""
    out = []
    for a in args: out += shlex.split(Path(a[1:]).read_text('utf-8').replace('\\', '/')) if a.startswith('@') else [a]
    return out


def linker(gxx, args):
    """What g++ would give its linker, in the same order."""
    lines = [l for l in output([gxx, '-###', *args]).stderr.splitlines() if 'collect2' in l.split(' -', 1)[0]]
    if not lines: raise OSError('g++ -### gave no link command')
    given, out = iter(shlex.split(lines[-1])[1:]), []
    for a in given:
        if a in ('-plugin', '-Map'): next(given)
        elif not a.startswith(('-plugin-opt=', '-Map=')): out.append(a)
    return out


def check(program):
    """The program has the two segments vita-elf-create expects, where they belong."""
    with program.open('rb') as f: head = f.read(4096)
    if head[:6] != b'\x7fELF\x01\x01': raise OSError('not a 32-bit ELF file')
    at, size, n = struct.unpack_from('<I', head, 28)[0], *struct.unpack_from('<HH', head, 42)
    loads = [p for p in (struct.unpack_from('<8I', head, at + i*size) for i in range(n)) if p[0] == 1]
    if [p[6] & 3 for p in loads] != [1, 2] or loads[0][2] != 0x81000000 or loads[1][2] < loads[0][2] + loads[0][5]:
        raise OSError(f'unexpected segments {[(hex(p[2]), hex(p[5]), p[6]) for p in loads]}')


def link(conf, gxx, args):
    out = Path(args[args.index('-o') + 1])
    try: output([*conf['lld'], *linker(gxx, expand(args)), *LINK]); check(out); return 0
    except (OSError, ValueError, struct.error) as e: tell(f'LLD did not link it. VitaSDK\'s own linker does, which takes about 12 minutes: {e}')
    out.unlink(missing_ok=True); return subprocess.run([gxx, *args]).returncode


if __name__ == '__main__':
    what, conf, gxx, *args = sys.argv[1:]
    sys.exit({'compile': compile_, 'link': link}[what](json.loads(Path(conf).read_text('utf-8')), gxx, args))
