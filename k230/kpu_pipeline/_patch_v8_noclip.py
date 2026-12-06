p = "/sdcard/kpu_pipeline/t13_v8_3class.py"
s = open(p).read()
old = "t08_full_v8_3class_320_uint8.kmodel"
new = "t08_full_v8_3class_noclip.kmodel"
assert old in s, "old kmodel name not found"
s2 = s.replace(old, new)
open(p, "w").write(s2)
print("PATCH_OK", new in open(p).read())