import os, sys, hashlib, json
from pathlib import Path
import nncase

onnx = Path(r"E:\Industrial monitoring\algorithm\train\exports\t08_full_v9d_3class_512.onnx")
out = Path(r"E:\Industrial monitoring\k230\model_convert\artifacts\t08_full_v9d_512_fp16.kmodel")

o = nncase.CompileOptions()
o.target = "k230"
o.input_type = "float16"
o.input_shape = [1, 3, 512, 512]
o.input_layout = "NCHW"
o.input_range = [0.0, 1.0]
o.preprocess = True
o.mean = [0.0, 0.0, 0.0]
o.std = [1.0, 1.0, 1.0]
o.swapRB = False
c = nncase.Compiler(o)
c.import_onnx(onnx.read_bytes(), nncase.ImportOptions())
c.compile()
with out.open("wb") as f:
    c.gencode(f)
print("OK", out.stat().st_size, hashlib.sha256(out.read_bytes()).hexdigest())