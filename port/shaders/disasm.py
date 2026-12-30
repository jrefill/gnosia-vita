"""Disassembles Direct3D 10/11 bytecode (DXBC, shader model 4 and the part of 5 that it shares) in the notation of Windows' D3DDisassemble, as far as
dxbc.Program reads it: the signatures and the instructions, without declarations. Works on any system."""
import struct

OPS = ('add and break breakc call callc case continue continuec cut default deriv_rtx deriv_rty discard div dp2 dp3 dp4 else emit emitthencut '
       'endif endloop endswitch eq exp frc ftoi ftou ge iadd if ieq ige ilt imad imax imin imul ine ineg ishl ishr itof label ld ld_ms log '
       'loop lt mad min max customdata mov movc mul ne nop not or resinfo ret retc round_ne round_ni round_pi round_z rsq sample sample_c '
       'sample_c_lz sample_l sample_d sample_b sqrt switch sincos udiv ult uge umul umad umax umin ushr utof xor').split()
FIRST_DCL, CUSTOM = 88, 53
TESTED = {'breakc', 'callc', 'continuec', 'discard', 'if', 'retc'}  # the opcode token says whether for zero or not zero
KINDS = {0: 'r', 1: 'v', 2: 'o', 3: 'x', 6: 's', 7: 't', 8: 'cb', 13: 'null'}
SYSTEM = {0: 'NONE', 1: 'POS', 2: 'CLIPDST', 3: 'CULLDST', 4: 'RTINDEX', 5: 'VPINDEX', 6: 'VERTID', 7: 'PRIMID', 8: 'INSTID', 9: 'FFACE', 10: 'SAMPLE'}


def mask(bits): return ''.join(c if bits >> i & 1 else ' ' for i, c in enumerate('xyzw'))


def signature(data, title, output):
    lines = ['//', f'// {title} signature:', '//']
    for k in range(struct.unpack_from('<I', data)[0]):
        name, index, system, kind, reg, m, rw = struct.unpack_from('<IIIIIBB', data, 8 + 24 * k); name = data[name:data.index(b'\0', name)].decode()
        sysname = 'TARGET' if output and name.upper() == 'SV_TARGET' else SYSTEM.get(system, 'NONE')
        used = m & ~rw if output else rw  # an output's second mask says which components are never written
        lines.append(f"// {name:<20} {index:>5}   {mask(m)} {reg if reg != 0xffffffff else 0:>8} {sysname:>8} {({1: 'uint', 2: 'int', 3: 'float'}).get(kind, 'unknown'):>7}   {mask(used)}")
    return lines


def literal(words, bits=False):
    """Immediate values: whole numbers when all of them look like integers, else floats with six decimals, or the
    bits themselves for an instruction that works on bits."""
    signed = [w - (1 << 32) if w >> 31 else w for w in words]
    if all(abs(v) < 1 << 20 for v in signed): return 'l(' + ', '.join(map(str, signed)) + ')'
    def one(w, v):
        if w and abs(v) < 1 << 20: return str(v)
        f = struct.unpack('<f', struct.pack('<I', w))[0]
        if bits or f != f: return f'0x{w:08x}'
        return '-1.#INF00' if f == float('-inf') else '1.#INF00' if f == float('inf') else f'{f:.6f}'
    return 'l(' + ', '.join(map(one, words, signed)) + ')'


class Tokens:
    def __init__(self, words, bits=False): self.w, self.p, self.bits = words, 0, bits
    def next(self): self.p += 1; return self.w[self.p - 1]

    def operand(self):
        t = self.next(); count, mode, pick, kind, dims = t & 3, t >> 2 & 3, t >> 4 & 255, t >> 12 & 255, t >> 20 & 3; mod, more = 0, t >> 31
        while more:
            e = self.next(); more = e >> 31
            if e & 63 == 1: mod = e >> 6 & 255
        if kind == 4: text = literal([self.next() for _ in range({1: 1, 2: 4}[count])], self.bits); sw = ''
        else:
            if kind not in KINDS: raise ValueError(f'operand type {kind}')
            at = []
            for d in range(dims):
                how = t >> 22 + 3 * d & 7; n = self.next() if how in (0, 3) else 0
                if how not in (0, 2, 3): raise ValueError(f'index form {how}')
                at.append(f'{self.operand()} + {n}' if how else str(n))
            text = KINDS[kind] + (at[0] if at else '') + ''.join(f'[{a}]' for a in at[1:])
            sw = '' if count != 2 else mask(pick & 15).replace(' ', '') if mode == 0 else ''.join('xyzw'[pick >> 2 * i & 3] for i in range(4)) if mode == 1 else 'xyzw'[pick & 3]
            if sw: text += '.' + sw
        if mod & 2: text = f'|{text}|'
        return '-' + text if mod & 1 else text


def disassemble(blob):
    if blob[:4] != b'DXBC': raise ValueError('not DXBC')
    n = struct.unpack_from('<I', blob, 28)[0]; parts = {}
    for at in struct.unpack_from(f'<{n}I', blob, 32): parts[blob[at:at + 4]] = blob[at + 8:at + 8 + struct.unpack_from('<I', blob, at + 4)[0]]
    code = parts.get(b'SHDR') or parts.get(b'SHEX')
    if code is None: raise ValueError('no shader model 4 or 5 code')
    out = signature(parts[b'ISGN'], 'Input', False) + signature(parts[b'OSGN'], 'Output', True)
    version, size = struct.unpack_from('<II', code); words = struct.unpack_from(f'<{size}I', code)
    out.append(f"{'pvg'[version >> 16]}s_{version >> 4 & 15}_{version & 15}"); p = 2
    while p < size:
        t = words[p]; op = t & 2047; length = words[p + 1] if op == CUSTOM else t >> 24 & 127
        if not length: raise ValueError('instruction of no length')
        if op == CUSTOM:
            if t >> 11 == 3: out.append('dcl_immediateConstantBuffer')  # Program refuses these
        elif op < FIRST_DCL:
            k = Tokens(words[p:p + length], OPS[op] in ('and', 'or', 'xor', 'not')); k.next(); more = t >> 31
            while more: more = k.next() >> 31
            name = OPS[op] + (('_nz' if t >> 18 & 1 else '_z') if OPS[op] in TESTED else '') + ('_sat' if t >> 13 & 1 and OPS[op] not in TESTED else '')
            args = []
            while k.p < length: args.append(k.operand())
            out.append(f"{name} {', '.join(args)}")
        elif op > 106 and not 142 < op < 163: raise ValueError(f'opcode {op}')  # 143 to 162 are model 5's declarations
        p += length
    return '\n'.join(out) + '\n'
