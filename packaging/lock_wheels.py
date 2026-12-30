"""Writes vita_patcher/wheels.json: the exact Python packages the patcher installs, with hashes from PyPI's index.
Only the index is read, no package is downloaded. Run it after changing a version below."""
import json, sys, urllib.request
from pathlib import Path

PYTHON = 'cp312'
PACKAGES = {'UnityPy': '1.25.4', 'pillow': '13.0.0', 'lz4': '4.4.5', 'brotli': '1.2.1', 'texture2ddecoder': '1.0.6', 'astc-encoder-py': '0.1.12', 'archspec': '0.2.9',
            'fmod_toolkit': '0.1.3', 'pyfmodex': '0.7.2', 'fsspec': '2026.9.0', 'attrs': '26.1.0', 'numpy': '1.26.4', 'cmake': '4.5.1', 'ninja': '1.13.2', 'etcpak': '0.9.15'}


def fits(name, system):
    if not name.endswith('.whl'): return False
    py, abi, plat = name[:-4].split('-')[-3:]
    if plat == 'any': return 'py3' in py
    if system == 'windows' and plat != 'win_amd64' or system == 'linux' and not ('manylinux' in plat and plat.endswith('x86_64')): return False
    return 'py3' in py or PYTHON in py and 't' not in abi or 'abi3' in abi.split('.') and py.startswith('cp3') and int(py[3:].split('.')[0]) <= 12


out = {'windows': []}
for name, version in PACKAGES.items():
    with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json', timeout=60) as r: files = json.load(r)['urls']
    for system in out:
        found = sorted((f for f in files if fits(f['filename'], system)), key=lambda f: ('abi3t' in f['filename'], f['filename']))
        if not found: sys.exit(f'{name} {version}: no wheel for {system}')
        f = found[0]; out[system].append({'name': name, 'file': f['filename'], 'url': f['url'], 'size': f['size'], 'sha256': f['digests']['sha256']})
Path(__file__).resolve().parents[1].joinpath('vita_patcher/wheels.json').write_text(json.dumps(out, indent=1) + '\n', newline='\n')
for system, l in out.items(): print(system, len(l), 'wheels,', round(sum(f['size'] for f in l) / 1e6), 'MB;', ', '.join(f['file'] for f in l))
