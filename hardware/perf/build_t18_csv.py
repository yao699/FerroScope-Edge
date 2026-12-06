import json
import pathlib
import csv
import statistics

src = pathlib.Path('hardware/perf/raw/t18_infer_102.txt')
lines = src.read_text(encoding='utf-16').splitlines()
rows = []
round_no = 0
load_ms = None
mem_after_load = None
for line in lines:
    if line.startswith('T11_LOAD '):
        round_no += 1
        obj = json.loads(line[len('T11_LOAD '):])
        load_ms = obj['load_ms']
        mem_after_load = obj['mem_free_after_load']
    elif line.startswith('T11_INFER '):
        obj = json.loads(line[len('T11_INFER '):])
        rows.append({
            'round': round_no,
            'run': obj['run'],
            'infer_ms': obj['infer_ms'],
            'mem_free_bytes': obj['mem_free'],
            'load_ms': load_ms,
            'mem_free_after_load': mem_after_load,
        })

out = pathlib.Path('hardware/perf/t18_infer_runs.csv')
with out.open('w', newline='', encoding='utf-8') as fh:
    writer = csv.DictWriter(fh, fieldnames=[
        'round', 'run', 'infer_ms', 'mem_free_bytes', 'load_ms', 'mem_free_after_load'])
    writer.writeheader()
    writer.writerows(rows)

vals = [r['infer_ms'] for r in rows]
loads = [r['load_ms'] for r in rows]
warm = [r['infer_ms'] for r in rows if r['run'] != 1]
print('rows', len(rows), 'rounds', round_no, 'csv', out, 'bytes', out.stat().st_size)
print('infer min/median/mean/p95/max', min(vals), statistics.median(vals),
      round(statistics.mean(vals), 4), sorted(vals)[int(0.95 * len(vals)) - 1], max(vals))
print('warm n/mean/median/min/max', len(warm), round(statistics.mean(warm), 4),
      statistics.median(warm), min(warm), max(warm))
print('load min/max/mean', min(loads), max(loads), round(statistics.mean(loads), 3))
print('mem_after_load first/last', rows[0]['mem_free_after_load'], rows[-1]['mem_free_after_load'])
print('mem_after_3runs first/last', rows[2]['mem_free_bytes'], rows[-1]['mem_free_bytes'])