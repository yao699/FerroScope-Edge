import os
def du(p):
    total = 0
    count = 0
    for name in os.listdir(p):
        q = p + '/' + name
        try:
            st = os.stat(q)
            if st[0] & 0x4000:
                a, b = du(q)
                total += a
                count += b
            else:
                total += st[6]
                count += 1
        except Exception:
            pass
    return total, count

for d in ['/sdcard/kpu_pipeline/runs', '/sdcard/kpu_pipeline/steady', '/sdcard/model_convert', '/sdcard/perf', '/sdcard/resolution_roi']:
    try:
        t, n = du(d)
        print(d, 'files', n, 'MB', round(t / 1024 / 1024, 1))
    except Exception as e:
        print(d, 'ERR', e)