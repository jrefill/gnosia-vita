"""Translates the game's Direct3D 11 programs into Cg for the Vita, checks each one, and writes Radical's manifest.
Usage: translate.py <work/shaders> <out folder> [--no-check]   (after extract.py; files in port/shaders/manual win over translations)

--no-check leaves out the check, which needs Windows: for a build elsewhere.
Check: the Cg is compiled back to Direct3D code by Windows' own compiler, and the original and the result are run on the
same random inputs. Colour arithmetic is half precision (docs/vita-shaders.md "Precision"); anything that comes from or
goes to a texture coordinate, a position or the time stays float."""
import hashlib, json, random, re, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import disasm
from dxbc import NO_DST, Operand, Program, run, width

C = 'xyzw'
FLOAT_UNIFORM = re.compile(r'^(_(Sin|Cos)?Time|_ScreenParams|.*_(ST|TexelSize)|unity_.*|_WorldSpace.*)$')
FUNC = {'frc': 'frac', 'exp': 'exp2', 'log': 'log2', 'sqrt': 'sqrt', 'rsq': 'rsqrt', 'round_ni': 'floor', 'round_pi': 'ceil', 'round_z': 'trunc',
        'round_ne': 'round', 'deriv_rtx': 'ddx', 'deriv_rty': 'ddy', 'min': 'min', 'max': 'max'}
COMPARE = {'lt': '<', 'ilt': '<', 'ge': '>=', 'ige': '>=', 'eq': '==', 'ieq': '==', 'ne': '!=', 'ine': '!='}
ENDS_FLOAT = {'sample', 'sample_l', 'sample_b', 'frc', 'sincos', *COMPARE}


class Unsupported(Exception): pass


class Translator:
    def __init__(self, prog, bind):
        self.p, self.bind, self.frag = prog, bind, prog.stage == 'p'
        self.webs(); self.precision()

    # --- registers: one variable per set of definitions that reach common uses --------------------------------------
    def webs(self):
        parent = {}
        def find(a):
            while parent.setdefault(a, a) != a: a = parent[a]
            return a
        def join(items):
            items = list(items)
            for b in items[1:]: parent[find(b)] = find(items[0])
        body, self.use, self.dfn = self.p.body, {}, {}
        merge = lambda a, b: {k: a.get(k, frozenset()) | b.get(k, frozenset()) for k in a.keys() | b.keys()}
        def visit(pc, st, loop):
            """Runs from pc to the end of the block; returns (pc after it, state)."""
            while pc < len(body):
                i = body[pc]
                if i.op in ('else', 'endif', 'endloop'): return pc, st
                w = width(i)
                for k, o in enumerate(i.src):
                    if o.kind != 'r': continue
                    pos = [0] if i.op in NO_DST else (w if w and not (i.op.startswith('sample') and k) else [c for d in i.dst if d.kind != 'null' for c in d.swizzle][:4])
                    comps = set(o.comps(pos)); defs = set().union(*(st.get((o.slot, c)) or {('none', o.slot, c)} for c in comps))
                    join(defs | {self.use.get((pc, k), next(iter(defs)))}); self.use[pc, k] = next(iter(defs))
                for k, o in enumerate(i.dst):
                    if o.kind != 'r': continue
                    ids = [(pc, k, c) for c in o.swizzle]; join(ids); self.dfn[pc, k] = ids[0]
                    st = dict(st); st.update({(o.slot, c): frozenset({(pc, k, c)}) for c in o.swizzle})
                if i.op.startswith('if_'):
                    at, a = visit(pc + 1, st, loop); b = st
                    if body[at].op == 'else': at, b = visit(at + 1, st, loop)
                    st = merge(a, b); pc = at
                elif i.op == 'loop':
                    for _ in range(3): at, a = visit(pc + 1, st, pc); st = merge(st, a)
                    pc = at
                pc += 1
            return pc, st
        visit(0, {}, None)
        # Webs are kept per register, so joined ones share a register; a variable is named by it and a number.
        names, count = {}, {}
        def name(a):
            r = find(a)
            if r not in names:
                reg = a[1] if a[0] == 'none' else self.p.body[a[0]].dst[a[1]].slot
                count[reg] = count.get(reg, -1) + 1; names[r] = f'r{reg}_{count[reg]}' if count[reg] else f'r{reg}'
            return names[r]
        self.use = {k: name(v) for k, v in self.use.items()}; self.dfn = {k: name(v) for k, v in self.dfn.items()}
        self.vars = sorted(set(names.values()))

    def precision(self):
        self.float = set(self.vars) if not self.frag else set()
        if not self.frag: return
        while True:
            n = len(self.float)
            for pc, i in enumerate(self.p.body):
                dst = [self.dfn[pc, k] for k, o in enumerate(i.dst) if o.kind == 'r']
                coord = i.op.startswith('sample')
                if any(d in self.float for d in dst) and i.op not in COMPARE:   # what a float value is made from
                    self.float |= {self.use[pc, k] for k, o in enumerate(i.src) if o.kind == 'r'}
                for k, o in enumerate(i.src):
                    if coord and k == 0 and o.kind == 'r': self.float.add(self.use[pc, k])
                    if i.op not in ENDS_FLOAT and not i.sat and self.is_float(pc, k, o): self.float |= set(dst)
            if len(self.float) == n: return

    def is_float(self, pc, k, o):
        if o.kind == 'r': return self.use[pc, k] in self.float
        if o.kind == 'v': return any(s['reg'] == o.slot and s['name'] != 'COLOR' for s in self.p.inputs)
        if o.kind == 'cb': return any(FLOAT_UNIFORM.match(self.member(o, c)[0]['name']) for c in set(o.swizzle or range(4)) if self.member(o, c, False))
        return False

    # --- operands -----------------------------------------------------------------------------------------------------
    def member(self, o, c, need=True):
        if o.relative: raise Unsupported('indexed constants')
        at = o.index * 16 + c * 4
        for b in self.bind['buffers']:
            if b['slot'] != o.slot: continue
            for m in b['members']:
                step, n = 16, max(1, m['array']) * (m['cols'] if m['matrix'] else 1); d = at - m['offset']
                if 0 <= d < step * n and d % 16 < 4 * m['rows']:
                    return m, (d // 16 if n > 1 else None), d % 16 // 4
        if need: raise Unsupported(f'no constant at cb{o.slot}[{o.index}].{C[c]}')

    def source(self, pc, k, o, pos, half):
        """The operand's components at the positions, as a Cg expression of that many components."""
        comps = o.comps(pos); n = len(comps); T = 'half' if half else 'float'; vec = lambda t: T if n == 1 else f'{T}{n}'
        if o.kind == 'l':
            v = [o.values[c] for c in comps]
            if any(x != x or abs(x) > 1e30 for x in v): raise Unsupported('literal')
            lit = lambda x: ('%.9g' % x) if re.search(r'[.e]', '%.9g' % x) else '%.9g.0' % x
            if o.neg: v = [-x for x in v]
            return lit(v[0]) if n == 1 else f'{vec(T)}({", ".join(map(lit, v))})'
        if o.kind in 'ro': parts = [(self.use[pc, k] if o.kind == 'r' else f'o{o.slot}', C[c]) for c in comps]
        elif o.kind == 'v': parts = [self.input(o.slot, c) for c in comps]
        elif o.kind == 'cb':
            parts = []
            for c in comps:
                m, e, j = self.member(o, c); self.uniforms[m['name']] = m
                parts.append((m['name'] if e is None else f"{m['name']}[{e}]", C[j] if m['rows'] > 1 else ''))
        else: raise Unsupported(o.kind)
        if len({p[0] for p in parts}) == 1:
            s = ''.join(p[1] for p in parts)
            e = parts[0][0] + ('.' + s if s else '')
            if not s and n > 1: e = f'float{n}({", ".join([e] * n)})'
            if s == C[:n] and n == 4: e = parts[0][0]
        else: e = f'float{n}({", ".join(p[0] + ("." + p[1] if p[1] else "") for p in parts)})'
        if half and not (o.kind == 'r' and self.use[pc, k] not in self.float) and not (o.kind == 'v' and all(p[0].startswith('i_COLOR') for p in parts)) and o.kind != 'o':
            e = f'({vec(T)}){e}' if '(' not in e[:7] else f'({vec(T)})({e})'
        if o.abs: e = f'abs({e})'
        return f'-{e}' if o.neg else e

    def input(self, reg, c):
        for s in self.p.inputs:
            if s['reg'] == reg and c in s['mask']:
                self.inputs[s['name'], s['index']] = s
                return f"i_{s['name']}{s['index']}", C[s['mask'].index(c)]
        raise Unsupported(f'input v{reg}.{C[c]}')

    # --- statements ---------------------------------------------------------------------------------------------------
    def body(self):
        out, ind, self.uniforms, self.inputs, self.textures = [], 1, {}, {}, {}
        for pc, i in enumerate(self.p.body):
            cond = lambda: f'{self.source(pc, 0, i.src[0], [0], False)} {"!=" if i.op.endswith("nz") else "=="} 0.0'
            if i.op == 'ret':
                if pc == len(self.p.body) - 1: break
                if not self.frag: raise Unsupported('early return')
                out.append('    ' * ind + 'return o0;'); continue
            if i.op in NO_DST:
                if i.op in ('else', 'endif', 'endloop'): ind -= 1
                line = {'else': '} else {', 'endif': '}', 'endloop': '}'}.get(i.op) or (
                    f'for (int k{pc} = 0; k{pc} < 64; k{pc}++) {{' if i.op == 'loop' else 'break;' if i.op == 'break' else
                    f'if ({cond()}) ' + ('{' if i.op.startswith('if_') else 'break;' if i.op.startswith('break') else 'discard;'))
                out.append('    ' * ind + line); ind += line.endswith('{'); continue
            dsts = [(k, o) for k, o in enumerate(i.dst) if o.kind != 'null']
            for k, o in dsts:
                pos = o.swizzle; n = len(pos); var = self.dfn[pc, k] if o.kind == 'r' else f'o{o.slot}'
                half = self.frag and (o.kind == 'o' or var not in self.float); T = ('half' if half else 'float') + (str(n) if n > 1 else '')
                # Arithmetic on float operands stays float, and only its result is converted.
                h = half and not any(self.is_float(pc, q, s) for q, s in enumerate(i.src) if not i.op.startswith('sample') or q)
                if i.op == 'movc': h = half
                S = lambda q, at=None, hh=None: self.source(pc, q, i.src[q], at or pos, h if hh is None else hh)
                if i.op == 'sincos': e = f'{("sin", "cos")[k]}({S(0)})'
                elif i.op.startswith('sample'):
                    t = next((t for t in self.bind['textures'] if t['index'] == i.src[1].index), None)
                    if not t: raise Unsupported('texture binding')
                    if t['dim'] != 2 or i.op != 'sample': raise Unsupported('texture kind')
                    self.textures[t['name']] = t; e = f"tex2D({t['name']}, {S(0, [0, 1], False)})"
                    sw = ''.join(C[c] for c in i.src[1].comps(pos)); e = (f'((half4){e})' if half else e) + ('.' + sw if sw != C else '')
                elif i.op.startswith('dp'): w = width(i); e = f'dot({S(0, w)}, {S(1, w)})'
                elif i.op in COMPARE:
                    h = not any(self.is_float(pc, q, s) for q, s in enumerate(i.src)) and self.frag; e = f'{T}({S(0)} {COMPARE[i.op]} {S(1)})'
                elif i.op in ('mov', 'itof', 'utof'): e = S(0)
                elif i.op == 'ftoi': e = f'trunc({S(0)})'
                elif i.op == 'imod': e = f'({S(0)} - {S(1)} * floor({S(0)} / {S(1)} + 0.05))'  # right in float too, where the quotient is only nearly whole
                elif i.op in ('add', 'iadd'): e = f'{S(0)} + {S(1)}'
                elif i.op in ('mul', 'and'): e = f'{S(0)} * {S(1)}'
                elif i.op == 'or': e = f'max({S(0)}, {S(1)})'
                elif i.op == 'mad': e = f'{S(0)} * {S(1)} + {S(2)}'
                elif i.op == 'div': e = f'{S(0)} / {S(1)}'
                elif i.op == 'movc':
                    z = '0.0' if n == 1 else f'float{n}({", ".join(["0.0"] * n)})'; e = f'({S(0, None, False)} != {z}) ? {S(1)} : {S(2)}'
                elif i.op in FUNC: e = f'{FUNC[i.op]}({", ".join(S(q) for q in range(len(i.src)))})'
                else: raise Unsupported(i.op)
                if i.sat: e = f'saturate({e})'
                if half and not h and not i.op.startswith('sample') and i.op not in COMPARE: e = f'({T})({e})'
                sw = ''.join(C[c] for c in pos)
                if i.op == 'sincos' and len(dsts) == 2 and i.src[0].kind == 'r' and k == 0 and self.use[pc, 0] == var:
                    out.append('    ' * ind + f'float4 t{pc} = {var};')
                    out.append('    ' * ind + f'{var}.{sw} = {e};'); self_use = self.use[pc, 0]; self.use[pc, 0] = f't{pc}'; self.float.add(f't{pc}'); continue
                out.append('    ' * ind + f'{var}{"." + sw if sw != C else ""} = {e};')
        return out

    def cg(self):
        lines = self.body(); u = []
        for m in self.uniforms.values():
            t = f"float{m['rows'] if m['rows'] > 1 else ''}"; n = max(1, m['array']) * (m['cols'] if m['matrix'] else 1)
            u.append(f"uniform {t} {m['name']}{f'[{n}]' if n > 1 else ''};")
        u += [f'uniform sampler2D {t};' for t in self.textures]
        args = []
        for (name, idx), s in self.inputs.items():
            n = len(s['mask']); sem = name if name in ('NORMAL', 'TANGENT') else 'WPOS' if name == 'SV_POSITION' else 'POSITION' if name == 'POSITION' else f'{name}{idx}'
            if name.startswith('SV_') and name != 'SV_POSITION': raise Unsupported(name)
            args.append(f"{'half' if self.frag and name == 'COLOR' else 'float'}{n if n > 1 else ''} i_{name}{idx} : {sem}")
        used = {v for v in self.vars if re.search(rf'\b{v}\b', '\n'.join(lines))}
        decl = [f"    {'float4' if v in self.float else 'half4'} {v} = {'float4' if v in self.float else 'half4'}(0.0, 0.0, 0.0, 0.0);" for v in self.vars if v in used]
        if self.frag:
            if [s['name'] for s in self.p.outputs] != ['SV_Target']: raise Unsupported('outputs')
            return '\n'.join(u + [f"half4 main({', '.join(args)}) : COLOR {{", '    half4 o0 = half4(0.0, 0.0, 0.0, 0.0);'] + decl + lines + ['    return o0;', '}', ''])
        outs, tail = [], []
        for s in self.p.outputs:
            n = len(s['mask']); sem = 'POSITION' if s['name'] == 'SV_POSITION' else f"{s['name']}{s['index']}"
            if s['name'].startswith('SV_') and s['name'] != 'SV_POSITION': raise Unsupported(s['name'])
            outs.append(f"out float{n if n > 1 else ''} q_{sem} : {sem}"); tail.append(f"    q_{sem} = o{s['reg']}.{''.join(C[c] for c in s['mask'])};")
        regs = sorted({s['reg'] for s in self.p.outputs}); decl += [f'    float4 o{r} = float4(0.0, 0.0, 0.0, 0.0);' for r in regs]
        return '\n'.join(u + [f"void main({', '.join(args + outs)}) {{"] + decl + lines + tail + ['}', ''])


def check(prog, bind, cg, tries=120):
    """None, or why the translation differs from the original."""
    import d3d  # Windows only
    frag = prog.stage == 'p'; blob, msg = d3d.compile(cg.replace(': WPOS', ': SV_Position'), 'ps_4_0' if frag else 'vs_4_0')
    if not blob: return 'does not compile: ' + msg.strip().splitlines()[0]
    text = d3d.disassemble(blob); new = Program(text)
    where = {m[2]: int(m[3]) for m in re.finditer(r'^//\s+(?:\w+ )?(float\d?|int) (\w+)(?:\[\d+\])?;\s*// Offset:\s+(\d+)', text, re.M)}
    units = {m[1]: int(m[2]) for m in re.finditer(r'^// (\w+)\s+texture\s+\w+\s+2d\s+t?(\d+)', text, re.M)}
    rnd = random.Random(1); worst = 0
    kept = 0
    for attempt in range(tries * 12):
        if kept >= tries: break
        flat = attempt % 2  # colours of only 0 and 1, so equality tests are met too
        val = {}
        for b in bind['buffers']:
            for m in b['members']:
                n = max(1, m['array']) * (m['cols'] if m['matrix'] else 1)
                val[m['name']] = [[float(rnd.randint(0, 5)) if m['type'] else rnd.choice([0.0, 1.0] if flat and rnd.random() < 0.8 else [0.0, 1.0, rnd.uniform(-1, 2), rnd.uniform(0, 1)]) for _ in range(4)] for _ in range(n)]
        def old_cb(slot, row):
            r = [0.0] * 4
            for b in bind['buffers']:
                if b['slot'] == slot:
                    for m in b['members']:
                        for e, v in enumerate(val[m['name']]):
                            for j in range(m['rows']):
                                at = m['offset'] + 16 * e + 4 * j
                                if at // 16 == row: r[at % 16 // 4] = v[j]
            return r
        size = {m['name']: m['rows'] for b in bind['buffers'] for m in b['members']}
        def new_cb(slot, row):
            r = [0.0] * 4
            for n, off in where.items():
                for e, v in enumerate(val.get(n, [])):
                    for j in range(size[n]):
                        at = off + 16 * e + 4 * j
                        if at // 16 == row: r[at % 16 // 4] = v[j]
            return r
        def tex(name):
            s = int(hashlib.sha256(name.encode()).hexdigest()[:6], 16) % 97
            import math
            if flat:
                few = [[rnd.choice([0.0, 1.0]) for _ in range(4)] for _ in range(3)]
                colours = [v[0] for k, v in val.items() if any(m['name'] == k and m['rows'] == 4 and not m['matrix'] for b in bind['buffers'] for m in b['members'])]
                if colours and rnd.random() < 0.7: few[rnd.randrange(3)] = rnd.choice(colours)[:3] + [1.0]
                return lambda u, v: few[int(abs(max(min(u * 7 + v * 5, 1e6), -1e6))) % 3]
            return lambda u, v: [0.5 + 0.5 * math.sin(s + c * 1.7 + 3.1 * max(min(u, 1e6), -1e6) + 2.3 * max(min(v, 1e6), -1e6)) for c in range(4)]
        texs = {t['name']: tex(t['name']) for t in bind['textures']}
        otex = {t['index']: texs[t['name']] for t in bind['textures']}; ntex = {i: texs[n] for n, i in units.items()}
        sem = {}
        def regs(p):
            r = {}
            for s in p.inputs:
                k = ('WPOS' if s['name'] == 'SV_POSITION' else s['name'].upper(), s['index'])
                v = sem.setdefault(k, [rnd.choice([0.0, 1.0, rnd.uniform(0, 1), rnd.uniform(0, 1)]) for _ in range(4)])
                for j, c in enumerate(s['mask']): r.setdefault(s['reg'], [0.0] * 4)[c] = v[j]
            return r
        a, da = run(prog, regs(prog), old_cb, lambda i, u, v: otex[i](u, v)); b, db = run(new, regs(new), new_cb, lambda i, u, v: ntex[i](u, v))
        if da != db: return 'discards differently'
        if da: continue
        kept += 1
        def outs(p, o): return {('POSITION' if s['name'].upper() in ('SV_POSITION', 'POSITION') else 'COLOR' if s['name'] in ('SV_Target', 'COLOR') else s['name'], s['index']): [o[s['reg']][c] for c in s['mask']] for s in p.outputs}
        x, y = outs(prog, a), outs(new, b)
        if x.keys() != y.keys(): return f'outputs {x.keys()} {y.keys()}'
        for k in x:
            for p, q in zip(x[k], y[k]):
                if abs(p - q) > 1e-3 * max(1, abs(p)): return f'{k}: {p} became {q}'
    return None


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2]); S = json.loads((src/'shaders.json').read_text()); manual = Path(__file__).parent/'manual'
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True); rows, done, bad = [], {}, []
    def stage(v):
        key = v['dxbc'], json.dumps([v['buffers'], v['textures']])
        if key not in done:
            p = Program(disasm.disassemble((src/'dxbc'/f"{v['dxbc']}.dxbc").read_bytes())); cg = Translator(p, v).cg(); why = None if '--no-check' in sys.argv else check(p, v, cg)
            if why: raise Unsupported(why)
            f = hashlib.sha256(cg.encode()).hexdigest()[:12] + ('.frag.cg' if p.stage == 'p' else '.vert.cg'); (out/f).write_text(cg, newline='\n'); done[key] = f
        return done[key]
    for n, d in sorted(S.items()):
        for pi, ps in enumerate(d['passes']):
            if not ps['vertex']: continue
            sets = {tuple(v['keywords']) for k in ('vertex', 'fragment') for v in ps[k]}
            for kw in sorted(sets):
                best = lambda vs: max((v for v in vs if set(v['keywords']) <= set(kw)), key=lambda v: len(v['keywords']), default=None)
                a, b = best(ps['vertex']), best(ps['fragment'])
                if not a or not b or any('STEREO' in k or 'INSTANCING' in k or 'SOFTPARTICLES' in k for k in kw): continue
                try: rows.append((n, pi, ' '.join(kw) or '-', stage(a), stage(b)))
                except (Unsupported, ValueError, KeyError) as e: bad.append((n, pi, ' '.join(kw), f'{type(e).__name__}: {e}'))
    if manual.exists():
        for line in (manual/'cg-programs.txt').read_text().splitlines():
            if line.startswith('program\t'):
                f = line.split('\t')[1:]; f[1] = int(f[1]); rows = [r for r in rows if r[:3] != tuple(f[:3])] + [tuple(f)]
        for p in manual.glob('*.cg'): shutil.copy(p, out)
    (out/'cg-programs.txt').write_text('radical-cg-programs 1\n' + ''.join('program\t' + '\t'.join(map(str, r)) + '\n' for r in rows), newline='\n', encoding='utf-8')
    print(len(rows), 'programs from', len({r[0] for r in rows}), 'shaders;', len(list(out.glob('*.cg'))), 'files')
    for b in bad: print('NOT TRANSLATED', *b)
    if bad: sys.exit(1)


if __name__ == '__main__': main()
