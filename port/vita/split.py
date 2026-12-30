"""The program in two halves: the engine, for a VPK without the game's code, and game.suprx with the game's code and dn2cpp's
runtime, for the memory card. The program loads the module and each gives the other a table of functions (split_*.c).

split.json names those functions. After a change to the engine or dn2cpp that a link here complains about, write it again
from a finished build:  python port/vita/split.py lists <build folder> <VitaSDK folder>"""
import hashlib, json, re, subprocess, sys
from pathlib import Path

HERE = C = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import llvm


# Raise it when a change to the engine or the runtime makes an older half useless though no header changed (see abi()).
FORMAT = 1
GAME = ('libradical_game_code.a', 'libdn2cpp_vita_runtime.a', 'libdn2cpp_vita_gc.a')
THREAD = '__wrap_sceKernelCreateThread'  # the runtime's: every thread of the program is made through it
# The module's own copies: plain functions the compiler calls everywhere, and std::call_once's, which share a variable.
OWN = {'libc.a': [f'libc_a-{n}.o' for n in ('aeabi_memclr', 'aeabi_memcpy-armv7a', 'aeabi_memmove-soft', 'aeabi_memset-soft', 'memchr', 'memcmp', 'memcpy', 'memmove',
                                          'memset', 'strchr', 'strcmp', 'strlen', 'strncmp', 'strrchr')], 'libstdc++.a': ['mutex.o']}


def lists(): return json.loads((C/'split.json').read_text('utf-8'))


def abi(rad):
    """A number both halves carry: other functions, other headers or another FORMAT, another number."""
    h = hashlib.sha256(json.dumps([FORMAT, lists()]).encode())
    files = [*C.glob('split*.[ch]'), *(p for d in ('runtime', 'work/dn2cpp/runtime') for p in (rad/d).rglob('*') if p.suffix in ('.h', '.hpp', '.inc'))]
    for p in sorted(files, key=lambda p: p.relative_to(rad if rad in p.parents else HERE).as_posix()): h.update(p.read_bytes().replace(b'\r\n', b'\n'))
    return int(h.hexdigest()[:8], 16) or 1


class Build:
    """What a configured build links, taken from its build.ninja."""
    def __init__(self, build, sdk, exe):
        self.dir, self.bin, self.exe = build, sdk/'bin', exe; self.lib = sdk/'arm-vita-eabi/lib'; self.gxx = self.bin/f'arm-vita-eabi-g++{exe}'
        text = (build/'build.ninja').read_text('utf-8').split(f'build {llvm.PROGRAM}: CXX_EXECUTABLE_LINKER__{llvm.PROGRAM}_Release ', 1)[1].split('\n\n', 1)[0]
        self.objects = text.split(' | ', 1)[0].split(); self.libs = re.search(r'(?m)^  LINK_LIBRARIES = (.*)$', text)[1].split()
        self.wraps = re.findall(r'-Wl,--wrap=\S+', text)

    def targets(self, engine):
        """What ninja has to make for the module, and for the engine's half."""
        return [*GAME, *(self.objects + [x for x in dict.fromkeys(self.libs) if x.endswith('.a') and x not in GAME] if engine else [])]

    def run(self, tool, *a): return llvm.output([self.bin/f'{tool}{self.exe}', *a])


def _stubs(names, table):
    """A function per name that goes on to the address in its place in the table."""
    code = [f'.section .text.stub.{n},"ax",%progbits\n.global {n}\n.type {n},%function\n.thumb_func\n{n}:\n movw ip,#:lower16:({table}+{4*i})\n movt ip,#:upper16:({table}+{4*i})\n ldr.w pc,[ip]\n'
            for i, n in enumerate(names)]
    return '.syntax unified\n.thumb\n' + ''.join(code) + f'.bss\n.balign 4\n.global {table}\n{table}: .space {4*len(names)}\n' + _number(table + '_count', len(names))


def _table(names, table): return f'.syntax unified\n.section .data.{table},"aw",%progbits\n.balign 4\n.global {table}\n{table}:\n' + ''.join(f' .word {n}\n' for n in names)
def _number(name, n): return f'.section .rodata.{name},"a",%progbits\n.balign 4\n.global {name}\n{name}: .word {n}\n'


def _link(b, out, args):
    conf = b.dir/'llvm.json'; args = [str(a) if not isinstance(a, Path) else a.as_posix() for a in args] + ['-o', out.as_posix()]; out.unlink(missing_ok=True)
    code = llvm.link(json.loads(conf.read_text('utf-8')), str(b.gxx), args) if conf.is_file() else subprocess.run([str(b.gxx), *args]).returncode
    if code or not out.is_file(): raise OSError(f'{out.name} could not be linked')


def _program(b, elf, out, relpack, *options):
    """ELF -> the Vita's format, its relocations packed as hosts/vita/relpack.cmake does."""
    velf, packed = elf.with_suffix('.velf'), elf.with_suffix('.packed.velf')
    b.run('vita-elf-create', *options, elf, velf); llvm.output([sys.executable, '-I', relpack, velf, packed]); b.run('vita-make-fself', '-c', '-s', packed, out)
    for f in (elf, velf, packed): f.unlink()  # hundreds of MB
    if out.read_bytes()[:4] != b'SCE\0': raise OSError(f'{out.name} is not a Vita program')


def _common(b, work, rad, names):
    work.mkdir(parents=True, exist_ok=True)
    flags = [f'-DSPLIT_ABI=0x{abi(rad):08x}u', f'-I{C.as_posix()}', '-mthumb', '-O2', '-fno-builtin', '-Wall']
    def compiled(name, text=None, *more):
        src, obj = work/name if text is not None else C/name, work/f'{name}.o'
        if text is not None: src.write_text(text, newline='\n')
        b.run('arm-vita-eabi-gcc', *flags, *more, '-c', src, '-o', obj); return obj
    return compiled, ['-Wl,-q', '-O3', '-Wl,-z,nocopyreloc', '-Wl,--defsym,__sce_headroom=0x10000', '-Wl,--gc-sections', *b.wraps]


def game(b, work, rad, out):
    names = lists(); compiled, options = _common(b, work, rad, names); own = work/'own'; own.mkdir(exist_ok=True); mini = work/'libown.a'; mini.unlink(missing_ok=True)
    for lib, members in OWN.items(): subprocess.run([str(b.bin/f'arm-vita-eabi-ar{b.exe}'), 'x', str(b.lib/lib), *members], cwd=own, check=True, capture_output=True)
    b.run('arm-vita-eabi-ar', 'rcs', mini, *sorted(own.glob('*.o')))
    exports = ['split_set_abort_func' if n == 'GC_set_abort_func' else n for n in names['exports']]
    (work/'game.yml').write_text('GAMECODE:\n  attributes: 0\n  version:\n    major: 1\n    minor: 1\n  main:\n    start: module_start\n    stop: module_stop\n', newline='\n')
    _link(b, work/'game.elf', [*options, '-nostdlib', '-Wl,-e,module_start', '-Wl,-u,module_stop', compiled('imports.s', _stubs(names['imports'], 'import_table')),
          compiled('exports.s', _table(exports, 'export_table')), compiled('split_game.c'), '-Wl,--start-group', *(b.dir/x for x in GAME), '-Wl,--end-group',
          *dict.fromkeys(x for x in b.libs if x.startswith('-lSce')), '-lSceNet_stub', '-lSceKernelModulemgr_stub', mini, '-lm', '-lgcc'])
    _program(b, work/'game.elf', out, rad/'tools/vita/relpack/relpack.py', '-e', work/'game.yml')


def engine(b, work, rad, out, file):
    """The VPK's program; `file` is where it looks for the module."""
    names = lists(); compiled, options = _common(b, work, rad, names)
    _link(b, work/'engine.elf', [*options, '-Wl,--wrap=main', *(b.dir/x for x in b.objects), compiled('calls.s', _stubs(names['exports'], 'game_exports') + _number('game_exports_thread', names['exports'].index(THREAD))),
          compiled('table.s', _table(names['imports'], 'engine_table')), compiled('split_engine.c', None, f'-DSPLIT_FILE="{file}"'),
          *(b.dir/x if x.endswith('.a') else x for x in b.libs if x not in GAME), '-lSceKernelModulemgr_stub'])
    _program(b, work/'engine.elf', out, rad/'tools/vita/relpack/relpack.py')


# ---- split.json ---------------------------------------------------------------------------------------------

LOCAL = re.compile(r'^__aeabi_(?!unwind|atexit)\w+$|^(mem(cpy|set|move|cmp|chr)|str(len|n?cmp|r?chr))$|^(a?(sin|cos|tan)h?|atan2|ceil|floor|exp2?|log(10|2)?|pow|fmod|fma|sqrt|nearbyint|scalbn|trunc|round|rint|cbrt|ldexp|frexp|modf)f?$'
                   r'|^(__once_proxy|_ZSt16__get_once_mutexv|_ZSt27__set_once_functor_lock_ptr\w+)$')  # in OWN, libm or libgcc


def write_lists(build, sdk, exe):
    b = Build(build, sdk, exe); wrapped = {w.split('=')[1] for w in b.wraps}
    def symbols(files):
        defined, used = {}, set()
        for l in b.run('arm-vita-eabi-nm', '-P', *files).stdout.splitlines():
            w = l.split()
            if len(w) < 2 or len(w[1]) != 1: continue
            if w[1] in 'Uw': used.add(w[0])
            elif w[1].isupper(): defined[w[0]] = w[1] in 'TW'
        return defined, used - set(defined)
    ours, needs = symbols([build/x for x in GAME]); theirs, calls = symbols([build/x for x in b.targets(True)[len(GAME):]])
    system, _ = symbols([b.lib/f'lib{n}.a' for n in ('c', 'm', 'stdc++', 'pthread')] + list((sdk/'lib/gcc/arm-vita-eabi').glob('*/libgcc.a')))
    has = lambda n: theirs[n] if n in theirs else system.get(n, False) and not LOCAL.match(n)
    imports = {n for n in needs if has(n) and f'__wrap_{n}' not in theirs} | {f'__wrap_{n}' for n in wrapped & needs if f'__wrap_{n}' in theirs} | {'__vita_memcpy_large', '_ZSt25__throw_bad_function_callv'}  # the last two for OWN
    exports = {n for n in calls if ours.get(n)} | {f'__wrap_{n}' for n in wrapped if f'__wrap_{n}' in ours}
    (C/'split.json').write_text(json.dumps({'imports': sorted(imports), 'exports': sorted(exports)}, indent=0) + '\n', newline='\n'); print(len(imports), 'imports,', len(exports), 'exports')


if __name__ == '__main__' and sys.argv[1:2] == ['lists']:
    import os
    write_lists(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), '.exe' if os.name == 'nt' else '')
