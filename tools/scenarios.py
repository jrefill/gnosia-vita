"""Starts every scenario of the game once on this PC and says how each went (see port/pack/passes/Scenarios.cs).
Usage: python -I tools/scenarios.py <earlier run whose save to start from> [--only 5,17,20-30] [--frames N]
Runs three at a time; each is an ordinary run in work/runs/sce-<number>. Results: work/scenarios.tsv (numbers only, no story)."""
import argparse, concurrent.futures, re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(); ap.add_argument('save'); ap.add_argument('--only', default='0-148')
ap.add_argument('--frames', type=int, default=4000); a = ap.parse_args()
numbers = [n for p in a.only.split(',') for n in range(int(p.split('-')[0]), int(p.split('-')[-1]) + 1)]
keys = R/'work/scripts/scenarios.txt'; keys.parent.mkdir(parents=True, exist_ok=True)
keys.write_text(''.join(f'frame {f} tap Return 4\n' for f in [300, 480] + list(range(660, 60000, 24))), newline='\n')


def one(n):
    name = f'sce-{n}'; out = R/'work/runs'/name
    subprocess.run([sys.executable, '-I', str(R/'port/run.py'), name, '--saves', a.save, '--frames', str(a.frames), '--input', str(keys),
                    '--timeout', '150', '--shots', f'{a.frames - 1}', f'GNOSIA_SCENARIOS={n}'], capture_output=True)
    log = (out/'log.txt').read_text('utf-8', 'replace') if (out/'log.txt').exists() else ''
    start = [m for m in re.findall(r'\[scenario\] (\d+) (started|refused) \(forced\)', log)]
    bad = [l for l in log.splitlines() if l.startswith('E ') or 'Exception' in l and not l.startswith(('I progress', 'W icalls'))]
    ended = 'end of run' in log
    return n, start[-1][1] if start else 'never asked', 'ended' if ended else 'no end', len(bad), (bad[0][:160] if bad else '')


rows = []
with concurrent.futures.ThreadPoolExecutor(3) as pool:
    for r in pool.map(one, numbers): rows.append(r); print(*r, sep='\t', flush=True)
(R/'work/scenarios.tsv').write_text('number\tstart\tend\terrors\tfirst error\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in rows), encoding='utf-8')
print(sum(r[1] == 'started' for r in rows), 'started of', len(rows), '|', sum(bool(r[3]) or r[2] != 'ended' for r in rows), 'with errors')
