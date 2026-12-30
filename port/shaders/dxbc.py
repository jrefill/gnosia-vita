"""Parses Direct3D 11 shader assembly (SM4, as D3DDisassemble prints it) and runs it on numbers, to check translations."""
import math, re, struct

OPERAND = re.compile(r'(-?)(\|?)(l\([^)]*\)|[a-z]+\d*(?:\[[^\]]*\])*(?:\.[xyzw]+)?)\|?')
DIM = {'xyzw'[i]: i for i in range(4)}


class Operand:
    """kind r/v/o/cb/t/s/l/null, index, swizzle (component numbers; None for none), neg, abs, literal values"""
    def __init__(self, text):
        t = text.strip(); self.neg = t.startswith('-'); t = t.lstrip('-'); self.abs = t.startswith('|'); t = t.strip('|')
        self.values = self.swizzle = None; self.index = 0; self.slot = None; self.relative = None
        if t.startswith('l('):
            self.kind, self.values = 'l', [self.literal(x.strip()) for x in t[2:-1].split(',')]; return
        if t == 'null': self.kind = 'null'; return
        t, _, sw = t.partition('.') if not t.endswith(']') and '].' not in t else (t, '', '') if t.endswith(']') else t.rpartition('.')
        if sw: self.swizzle = [DIM[c] for c in sw]
        m = re.fullmatch(r'(cb|icb|[rvotsx])(\d*)(?:\[(.+)\])?', t)
        if not m: raise ValueError('operand ' + text)
        self.kind = m[1]; self.slot = int(m[2]) if m[2] else 0; self.index = self.slot
        if m[1] in ('cb', 'icb'):
            if re.fullmatch(r'\d+', m[3]): self.index = int(m[3])
            else:
                k = re.fullmatch(r'(r\d+)\.([xyzw]) \+ (\d+)', m[3])
                if not k: raise ValueError('index ' + text)
                self.relative, self.index = (int(k[1][1:]), DIM[k[2]]), int(k[3])

    @staticmethod
    def literal(x):
        if x.startswith('0x'):
            return struct.unpack('<f', struct.pack('<I', int(x, 16)))[0] if int(x, 16) != 0xffffffff else 1.0
        return float(re.sub(r'1\.#INF\d*', 'inf', re.sub(r'1\.#(IND|QNAN)\d*', 'nan', x)))

    def comps(self, positions):
        """The component read for each of the instruction's component positions."""
        if self.kind == 'l': return [p if len(self.values) == 4 else 0 for p in positions]
        s = self.swizzle or [0, 1, 2, 3]
        return [s[p] if len(s) == 4 else s[0] if len(s) == 1 else s[p] for p in positions]


class Instruction:
    def __init__(self, op, args):
        self.sat = op.endswith('_sat'); self.op = op[:-4] if self.sat else op; self.args = args
        self.n_dst = {'sincos': 2}.get(self.op, 0 if self.op in NO_DST else 1)
        self.dst, self.src = args[:self.n_dst], args[self.n_dst:]


NO_DST = {'discard_nz', 'discard_z', 'if_nz', 'if_z', 'else', 'endif', 'loop', 'endloop', 'breakc_nz', 'breakc_z', 'break', 'ret'}


# How the compiler writes the signed whole-number a % b. Made one instruction here; its sign is not kept, which is fine as long
# as programs only compare the result with 0 (Program checks it).
REMAINDER = re.compile(r'( *)and (\S+), (\S+), l\(0x80000000\)\s*\n\s*imax \3, \3, -\3\s*\n\s*udiv null, \3, \3, (l\(\d+\))\s*\n\s*ineg (\S+), \3\s*\n\s*movc \3, \2, \5, \3\s*\n')


class Program:
    def __init__(self, text):
        self.inputs, self.outputs, self.body, self.sysin = [], [], [], set(); sig = None; self.icb = None
        for line in REMAINDER.sub(r'\1imod \3, \3, \4\n', text).splitlines():
            if line.startswith('//'):
                if 'Input signature' in line: sig = self.inputs
                elif 'Output signature' in line: sig = self.outputs
                m = re.match(r'//\s+(\w+)\s+(\d+)\s+([xyzw ]{4})\s+(\d+)\s+(\w+)\s+(\w+)(.*)', line)
                if m and sig is not None:
                    used = re.sub(r'[^xyzw]', '', m[7])
                    sig.append({'name': 'SV_POSITION' if m[1].upper() == 'SV_POSITION' else m[1], 'index': int(m[2]), 'mask': [DIM[c] for c in m[3].replace(' ', '')], 'reg': int(m[4]),
                                'sys': m[5], 'used': [DIM[c] for c in used]})
                continue
            line = line.strip()
            if not line: continue
            op, _, rest = line.partition(' ')
            if re.match(r'[vp]s_', op): self.stage = op[0]; continue
            if op.startswith('dcl_'):
                if op == 'dcl_immediateConstantBuffer': raise ValueError(op)
                continue
            args, depth, cur = [], 0, ''
            for ch in rest:
                depth += (ch in '([') - (ch in ')]')
                if ch == ',' and not depth: args.append(cur); cur = ''
                else: cur += ch
            if cur.strip(): args.append(cur)
            self.body.append(Instruction(op, [Operand(a) for a in args]))
        for k, i in enumerate(self.body):
            if i.op != 'imod': continue
            d, use = i.dst[0], next((j for j in self.body[k + 1:] if any(o.kind == 'r' and o.slot == i.dst[0].slot and set(o.swizzle) & set(i.dst[0].swizzle) for o in j.src)), None)
            if not use or use.op != 'movc' or use.src[0].slot != d.slot or not set(use.src[0].swizzle) <= set(d.swizzle): raise ValueError('a remainder is used as a number')


def width(i):
    """Component positions each source of an instruction is read at (None: the destination's mask)."""
    return {'dp2': [0, 1], 'dp3': [0, 1, 2], 'dp4': [0, 1, 2, 3], 'sample': [0, 1], 'sample_l': [0, 1], 'sample_b': [0, 1]}.get(i.op)


def run(prog, inputs, cbuffers, texture):
    """Runs the program. inputs: {register: [4]}, cbuffers(slot, row) -> [4], texture(index, u, v) -> [4].
    Masks (comparison results) are 1.0 and 0.0, as in the translation. Returns ({register: [4]}, discarded)."""
    r, out, pc, stack, steps = {}, {}, 0, [], 0; body = prog.body

    def read(o, pos):
        if o.kind == 'l': v = o.values if len(o.values) == 4 else o.values * 4
        elif o.kind == 'cb': v = cbuffers(o.slot, o.index + (int(r[o.relative[0]][o.relative[1]]) if o.relative else 0))
        else: v = {'r': r, 'v': inputs, 'o': out}[o.kind].get(o.slot, [0.0] * 4)
        v = [v[c] for c in o.comps(pos)]
        if o.abs: v = [abs(x) for x in v]
        return [-x for x in v] if o.neg else v

    def safe(f, *a):
        try: return f(*a)
        except (ValueError, ZeroDivisionError, OverflowError): return 0.0

    def skip(targets):
        nonlocal pc
        d = 0
        while True:
            pc += 1; o = body[pc].op
            if o.startswith('if_') or o == 'loop': d += 1
            elif d and o in ('endif', 'endloop'): d -= 1
            elif not d and o in targets: return

    F = {'mov': lambda a: a, 'itof': lambda a: a, 'utof': lambda a: a, 'ftoi': lambda a: float(int(a)), 'add': lambda a, b: a + b, 'iadd': lambda a, b: a + b, 'mul': lambda a, b: a * b,
         'mad': lambda a, b, c: a * b + c, 'div': lambda a, b: safe(lambda: a / b), 'min': min, 'max': max, 'lt': lambda a, b: float(a < b), 'ilt': lambda a, b: float(a < b), 'ige': lambda a, b: float(a >= b), 'imod': lambda a, b: a - b * math.floor(a / b),
         'ge': lambda a, b: float(a >= b), 'eq': lambda a, b: float(a == b), 'ieq': lambda a, b: float(a == b), 'ne': lambda a, b: float(a != b),
         'ine': lambda a, b: float(a != b), 'and': lambda a, b: a * b, 'or': max, 'movc': lambda c, a, b: a if c else b, 'frc': lambda a: a - math.floor(a),
         'exp': lambda a: safe(lambda: 2.0 ** min(a, 100)), 'log': lambda a: safe(math.log2, a), 'sqrt': lambda a: safe(math.sqrt, a),
         'rsq': lambda a: safe(lambda: 1 / math.sqrt(a)), 'round_ne': lambda a: float(round(a)), 'round_ni': lambda a: float(math.floor(a)),
         'round_pi': lambda a: float(math.ceil(a)), 'round_z': lambda a: float(math.trunc(a)), 'deriv_rtx': lambda a: 0.0, 'deriv_rty': lambda a: 0.0, 'not': lambda a: float(not a)}
    while pc < len(body):
        i = body[pc]; steps += 1
        if steps > 20000: raise RuntimeError('endless')
        if i.op == 'ret': break
        if i.op in NO_DST:
            c = read(i.src[0], [0])[0] if i.src else None
            if i.op == 'discard_nz' and c or i.op == 'discard_z' and not c: return out, True
            if i.op in ('if_nz', 'if_z') and bool(c) != (i.op == 'if_nz'): skip(('else', 'endif'))
            elif i.op == 'else': skip(('endif',))
            elif i.op == 'loop': stack.append(pc)
            elif i.op == 'endloop': pc = stack[-1]
            elif i.op.startswith('break') and (i.op == 'break' or bool(c) == i.op.endswith('nz')): skip(('endloop',)); stack.pop()
            pc += 1; continue
        masks = [d.swizzle if d.kind != 'null' else [] for d in i.dst]; w = width(i)
        if i.op == 'sincos':
            res = [[safe(f, x) for x in read(i.src[0], m)] for f, m in zip((math.sin, math.cos), masks)]
        elif i.op.startswith('dp'): res = [[sum(a * b for a, b in zip(read(i.src[0], w), read(i.src[1], w)))] * len(masks[0])]
        elif i.op.startswith('sample'):
            t = texture(i.src[1].index, *read(i.src[0], w)); res = [[t[c] for c in i.src[1].comps(masks[0])]]
        else: res = [[F[i.op](*x) for x in zip(*(read(s, masks[0]) for s in i.src))]]
        for d, m, v in zip(i.dst, masks, res):
            if i.sat: v = [min(max(x, 0.0), 1.0) for x in v]
            if m: t = {'r': r, 'o': out}[d.kind].setdefault(d.slot, [0.0] * 4)
            for c, x in zip(m, v): t[c] = x
        pc += 1
    return out, False
