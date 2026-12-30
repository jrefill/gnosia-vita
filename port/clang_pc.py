"""Clang (from the ziglang 0.17.1 package in .tooling/zig) for the game's C++ on this PC, beside MinGW's GCC, which still
builds the runtime, the engine and the link. command() gives the start of a compile command after checking, on
port/abi_pc.cpp, that both compilers lay data out the same, that the linker merges their shared functions (hence the section option) and that exceptions pass between their objects."""
import re, subprocess, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; ZIG = HERE.parent/'.tooling/zig/zig.exe'


def output(*cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors='replace')
    if r.returncode: raise SystemExit(f'{Path(str(cmd[0])).name} ended with {r.returncode}: {(r.stderr or r.stdout)[-1500:]}')
    return r


def command(gxx):
    found = output(gxx, '-E', '-v', '-x', 'c++', HERE/'abi_pc.cpp', '-o', '-').stderr.split('<...> search starts here:')[-1].split('End of')[0]
    dirs = []
    for line in filter(None, map(str.strip, found.splitlines())):
        p = Path(line).resolve()
        if 'lib/gcc/' in p.as_posix() and 'c++' not in p.parts: p = ZIG.parent/'lib/include'  # the compiler's own headers
        if p.as_posix() not in dirs: dirs.append(p.as_posix())
    cmd = [str(ZIG), 'clang', '--target=x86_64-w64-windows-gnu', '-femulated-tls', '-mllvm', '-profile-guided-section-prefix=false', '-nostdinc', '-nostdinc++', *(x for d in dirs for x in ('-isystem', d)), '-w']
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); flags = ['-std=gnu++17', '-O1', '-fexceptions']; tables = []
        gcc = [gxx, '-w']
        for n, cc in enumerate((gcc, cmd)):
            for part in (1, 2): output(*cc, *flags, f'-DPART={part}', '-c', HERE/'abi_pc.cpp', '-o', t/f'{n}{part}.o')
        for a, b in ((0, 0), (0, 1), (1, 0), (1, 1)):  # main and thrower from every pair of compilers
            exe = t/f'{a}{b}.exe'; output(gxx, '-static', t/f'{a}1.o', t/f'{b}2.o', '-o', exe); tables.append(output(exe).stdout.split('|'))
        if any(x != tables[0] for x in tables): raise SystemExit(f'Clang and GCC differ: {tables}')
    return cmd


if __name__ == '__main__':
    import sys
    print(len(command(sys.argv[1])), 'arguments; Clang and GCC agree')
