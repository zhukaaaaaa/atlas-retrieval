"""Run bounded, sequential k6 stages on the local Atlas demo."""
from collections import Counter
from datetime import datetime
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'data' / 'monitor'
K6 = DATA / 'k6-v2.4.0-windows-amd64' / 'k6.exe'
SECONDS = 20
PORT = 8766 if os.getenv('ATLAS_TEST_PORT') == '8766' else 8765


def summarize(path):
    points = []
    count = 0
    with path.open(encoding='utf8') as stream:
        for line in stream:
            item = json.loads(line)
            if item['type'] != 'Point':
                continue
            if item['metric'] == 'http_reqs':
                count += item['data']['value']
            if item['metric'] == 'atlas_client_ms':
                points.append(item['data'])
    if not points or count != len(points):
        raise RuntimeError('Incomplete k6 stage')
    outcomes = Counter(p['tags']['outcome'] for p in points)
    good = sorted(p['value'] for p in points if p['tags']['outcome'] in ('retained', 'scored', 'hit', 'fallback'))
    failed = count - len(good)
    ends = [datetime.fromisoformat(p['time']).timestamp() for p in points]
    start = min(t - p['value']/1000 for t, p in zip(ends, points))
    elapsed = max(ends) - start

    def pct(fraction):
        return good[math.ceil(fraction*len(good))-1] if good else None

    return dict(start_ms=round(start*1000), end_ms=round(max(ends)*1000),
                requests=count, outcomes=outcomes, failed=failed,
                success_rps=round(len(good)/elapsed, 2), p50_ms=pct(.50),
                p95_ms=pct(.95), p99_ms=pct(.99),
                passed=failed/count < .01 and bool(good) and pct(.95) < 1000)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    exe = str(K6) if K6.is_file() else shutil.which('k6')
    if not exe:
        raise RuntimeError('Install k6 first')
    report = dict(k6=subprocess.check_output([exe, 'version'], text=True).strip(),
                  seconds=SECONDS, pause_ms=250, stages=[])
    for mode in ('hybrid', 'adaptive'):
        with urlopen(f'http://127.0.0.1:{PORT}/search?q=Almaty&mode='+mode, timeout=10) as r:
            payload = json.load(r)
            state = payload.get('cache')
            if state not in ('hit', 'miss', 'off') or not payload['results']:
                raise RuntimeError('Atlas is not ready')
    variant = 'direct' if state == 'off' else 'redis'
    report['variant'] = variant
    for vus in (1, 4, 8, 16):
        for mode in ('hybrid', 'adaptive'):
            if any(s['mode'] == mode and s['failed']/s['requests'] >= .25
                   for s in report['stages']):
                continue
            path = DATA / f'{variant}-{mode}-{vus}.ndjson'
            print('Starting', mode, vus, flush=True)
            subprocess.run([exe, 'run', '--no-usage-report', '--quiet',
                            '--vus', str(vus), '--duration', f'{SECONDS}s',
                            '--out', 'json='+path.name, str(HERE/'load.js')],
                           cwd=DATA, env=dict(os.environ, ATLAS_MODE=mode),
                           check=True, timeout=SECONDS+45, stdout=subprocess.DEVNULL)
            stage = dict(mode=mode, vus=vus, **summarize(path))
            report['stages'].append(stage)
            print(stage, flush=True)
            (DATA/f'{variant}_results.json').write_text(json.dumps(report, indent=2), encoding='utf8')
            time.sleep(2)


if __name__ == '__main__':
    main()
