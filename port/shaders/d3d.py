"""Windows' own d3dcompiler_47.dll: disassembles DXBC, and compiles HLSL to check the translated programs."""
import ctypes
_d = ctypes.WinDLL('d3dcompiler_47.dll')


def _blob(p):
    vt = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    ptr = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(vt[3])(p); n = ctypes.WINFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p)(vt[4])(p)
    r = ctypes.string_at(ptr, n); ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])(p); return r


def disassemble(b):
    o = ctypes.c_void_p(); hr = _d.D3DDisassemble(b, ctypes.c_size_t(len(b)), 0, None, ctypes.byref(o))
    if hr: raise OSError(hex(hr & 0xffffffff))
    return _blob(o).decode('latin-1').rstrip('\0')


def compile(src, target, flags=1 << 12):  # D3DCOMPILE_ENABLE_BACKWARDS_COMPATIBILITY
    o, e = ctypes.c_void_p(), ctypes.c_void_p(); s = src.encode()
    hr = _d.D3DCompile(s, ctypes.c_size_t(len(s)), None, None, None, b'main', target.encode(), flags, 0, ctypes.byref(o), ctypes.byref(e))
    msg = _blob(e).decode('latin-1') if e else ''
    return (None if hr else _blob(o)), msg
