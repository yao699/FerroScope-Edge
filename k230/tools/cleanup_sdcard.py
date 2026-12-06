import os

ROOT = "/sdcard"
TMP = [
    "pp.b64", "pp_patch.py", "dd.b64", "pb.b64", "pb.py", "dmp.b64", "dmp.py",
    "prows.py", "runE.b64", "runE.py", "dd2.py", "dd3.py", "dd4.py",
    "probe_mode.py", "probe_mode2.py", "probe_mode3.py", "probe_mode4.py",
    "probe_mode4.jpg", "probe_image.py", "probe_crop.py", "probe_numpy_roi.py",
    "probe_pipeline.py", "probe_chn1.py", "probe_chn1_pipeline.py", "dd5.py",
    "dd7.py", "runV4.b64", "runV4.py", "prows.b64", "km.txt", "ppfix.b64",
    "pp_fix.py", "a2d.b64", "ai2d_probe.py", "demo.b64", "demo_v4.py",
    "demo_ppfix.py", "t13_v4_demo4.py", "demo_v4.py.b64", "demo_ppfix.py.b64",
    "g.b64", "grab_full.py", "full_frame.jpg", "pp_fix640.py.b64", "pp_fix640.py",
    "demo_full.py.b64", "demo_full.py", "demo_full_vendor.py.b64", "demo_full_vendor.py",
    "pp_fix512.py.b64", "demo_v9c.py.b64", "demo_v9c.py",
    "probe_v9c_lowconf.py.b64", "probe_v9c_lowconf.py", "det_decode.py.b64",
    "probe_v9c_010.py.b64", "probe_v9c_010.py", "demo_v9c_deploy.py",
    "demo_v9d_deploy.py", "probe_v9d_lowconf.py",
]

MODEL_KEEP = {
    "t08_full_v4_320_uint8.kmodel",       # verified v4 baseline
    "t08_full_v9d_512_uint8.kmodel",      # new no-Mul candidate
}

REMOVED = []
for name in TMP:
    p = ROOT + "/" + name
    try:
        os.remove(p)
        REMOVED.append(name)
    except OSError:
        pass

mdir = ROOT + "/kpu_pipeline/models"
for name in os.listdir(mdir):
    if name in MODEL_KEEP:
        continue
    p = mdir + "/" + name
    try:
        os.remove(p)
        REMOVED.append("models/" + name)
    except OSError:
        pass

rdir = ROOT + "/kpu_pipeline/runs"
runs = []
for name in os.listdir(rdir):
    p = rdir + "/" + name
    try:
        runs.append((os.stat(p)[8], name))
    except OSError:
        pass
runs.sort()
for _, name in runs[:-10]:
    p = rdir + "/" + name
    try:
        os.remove(p)
        REMOVED.append("runs/" + name)
    except OSError:
        pass

print("CLEAN_REMOVED", len(REMOVED))
print("CLEAN_BYTES", sum(len(x) for x in REMOVED))
try:
    st = os.statvfs("/sdcard")
    print("SD_FREE", st[0] * st[3], "SD_TOTAL", st[0] * st[2])
except Exception as exc:
    print("SD_FREE_ERR", exc)