import os

def find(p):
    try:
        for n in os.listdir(p):
            q = p + "/" + n
            try:
                if os.stat(q)[0] & 0x4000:
                    find(q)
                elif n == "scenario.py":
                    print("FOUND:", q)
            except:
                pass
    except:
        pass

find("/sdcard")
find("/data")
print("DONE")
