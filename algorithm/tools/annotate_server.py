"""Minimal browser bbox annotator for the v2 review set (no Qt, no deps)."""
from __future__ import annotations

import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
IMAGES = ROOT / "k230/datasets/raw/v2_20261203_review/images"
LABELS = ROOT / "k230/datasets/raw/v2_20261203_review/labels"
CLASSES = ["scratch", "dent", "stain"]
PORT = 8765

HTML = r"""<!doctype html><html><head><meta charset="utf-8"><title>K230 bbox review</title>
<style>
body{margin:0;font:14px system-ui;background:#111;color:#ddd;display:flex;height:100vh}
#side{width:280px;overflow:auto;border-right:1px solid #333;background:#181818}
#side div{padding:6px 8px;border-bottom:1px solid #262626;cursor:pointer}
#side div:hover{background:#242424}#side .active{background:#0b5}
#main{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px}
canvas{background:#000;cursor:crosshair;max-width:95vw;max-height:78vh}
#bar{display:flex;gap:8px;flex-wrap:wrap;justify-content:center}
button{padding:6px 10px;border:1px solid #555;background:#222;color:#ddd;cursor:pointer}
button.on{background:#0b5;color:#000;border-color:#0b5}
#hint{color:#888}
</style></head><body>
<div id="side"></div>
<div id="main">
  <div id="bar">
    <button data-c="0" class="on">1 scratch</button>
    <button data-c="1">2 dent</button>
    <button data-c="2">3 stain</button>
    <button id="del">Delete box</button>
    <button id="save">Save</button>
    <button id="prev">A prev</button>
    <button id="next">D next</button>
  </div>
  <canvas id="cv" width="640" height="480"></canvas>
  <div id="hint">Drag = new box. Click box = select. 1/2/3 = class. A/D = prev/next. S = save.</div>
</div>
<script>
const cv=document.getElementById('cv'),ctx=cv.getContext('2d');
const CLASSES=['scratch','dent','stain'];
let files=[],idx=0,img=new Image(),boxes=[],sel=-1,cls=0,drag=null;
const side=document.getElementById('side');
function q(p){return fetch(p).then(r=>r.text())}
function j(p){return fetch(p).then(r=>r.json())}
async function loadList(){
  files=await j('/api/list');
  side.innerHTML='';
  files.forEach((f,i)=>{let d=document.createElement('div');d.textContent=f.name+'  ['+f.count+']';d.onclick=()=>go(i);side.appendChild(d)});
  await go(0);
}
function draw(){
  ctx.clearRect(0,0,640,480);ctx.drawImage(img,0,0,640,480);
  boxes.forEach((b,i)=>{
    const x=(b.x-b.w/2)*640,y=(b.y-b.h/2)*480,w=b.w*640,h=b.h*480;
    ctx.lineWidth=i===sel?3:2;ctx.strokeStyle=['#0f0','#0af','#f80'][b.c]||'#fff';
    ctx.strokeRect(x,y,w,h);ctx.fillStyle=ctx.strokeStyle;ctx.fillText(CLASSES[b.c],x+3,y+12);
  });
}
async function go(i){
  if(i<0||i>=files.length)return; await save(true); idx=i;
  [...side.children].forEach((e,k)=>e.classList.toggle('active',k===idx));
  img.onload=()=>{boxes=files[idx].boxes.map(b=>({...b}));sel=-1;draw()};
  img.src='/img?name='+encodeURIComponent(files[idx].name);
}
async function save(silent){
  if(!files.length)return;
  const txt=boxes.map(b=>`${b.c} ${b.x.toFixed(6)} ${b.y.toFixed(6)} ${b.w.toFixed(6)} ${b.h.toFixed(6)}`).join('\n')+'\n';
  await fetch('/api/save?name='+encodeURIComponent(files[idx].name),{method:'POST',body:txt});
  files[idx].boxes=boxes.map(b=>({...b}));files[idx].count=boxes.length;
  if(!silent){side.children[idx].textContent=files[idx].name+'  ['+boxes.length+']';}
}
cv.onmousedown=e=>{
  const r=cv.getBoundingClientRect(),sx=640/r.width,sy=480/r.height;
  const x=(e.clientX-r.left)*sx,y=(e.clientY-r.top)*sy;
  for(let i=boxes.length-1;i>=0;i--){const b=boxes[i],x0=(b.x-b.w/2)*640,y0=(b.y-b.h/2)*480;
    if(x>=x0&&x<=x0+b.w*640&&y>=y0&&y<=y0+b.h*480){sel=i;draw();return}}
  drag={x0:x,y0:y,x1:x,y1:y};sel=-1;draw();
};
cv.onmousemove=e=>{if(!drag)return;const r=cv.getBoundingClientRect(),sx=640/r.width,sy=480/r.height;
  drag.x1=(e.clientX-r.left)*sx;drag.y1=(e.clientY-r.top)*sy;
  draw();ctx.setLineDash([5,3]);ctx.strokeStyle='#fff';ctx.strokeRect(Math.min(drag.x0,drag.x1),Math.min(drag.y0,drag.y1),Math.abs(drag.x1-drag.x0),Math.abs(drag.y1-drag.y0));ctx.setLineDash([]);
};
cv.onmouseup=()=>{if(!drag)return;const x0=Math.min(drag.x0,drag.x1),y0=Math.min(drag.y0,drag.y1),x1=Math.max(drag.x0,drag.x1),y1=Math.max(drag.y0,drag.y1);
  if(x1-x0>8&&y1-y0>8){boxes.push({c:cls,x:(x0+x1)/2/640,y:(y0+y1)/2/480,w:(x1-x0)/640,h:(y1-y0)/480});sel=boxes.length-1}
  drag=null;draw();};
document.querySelectorAll('[data-c]').forEach(b=>b.onclick=()=>{cls=+b.dataset.c;document.querySelectorAll('[data-c]').forEach(x=>x.classList.toggle('on',x===b))});
document.getElementById('del').onclick=()=>{if(sel>=0){boxes.splice(sel,1);sel=-1;draw()}};
document.getElementById('save').onclick=()=>save(false);
document.getElementById('prev').onclick=()=>go(idx-1);
document.getElementById('next').onclick=()=>go(idx+1);
window.onkeydown=e=>{if(e.key==='a'||e.key==='A')go(idx-1);else if(e.key==='d'||e.key==='D')go(idx+1);else if(e.key==='s'||e.key==='S')save(false);else if(e.key==='Delete'){if(sel>=0){boxes.splice(sel,1);sel=-1;draw()}}else if('123'.includes(e.key)){cls=+e.key-1;document.querySelectorAll('[data-c]').forEach(x=>x.classList.toggle('on',+x.dataset.c===cls))}};
loadList();
</script></body></html>"""


def read_label(name: str) -> list[dict]:
    p = LABELS / (Path(name).stem + ".txt")
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 5:
                out.append({"c": int(parts[0]), "x": float(parts[1]), "y": float(parts[2]),
                            "w": float(parts[3]), "h": float(parts[4])})
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif u.path == "/api/list":
            files = []
            for p in sorted(IMAGES.glob("*.jpg")):
                files.append({"name": p.name, "boxes": read_label(p.name), "count": len(read_label(p.name))})
            self._send(200, json.dumps(files).encode(), "application/json")
        elif u.path == "/img":
            name = parse_qs(u.query).get("name", [""])[0]
            p = IMAGES / name
            if not p.exists():
                self._send(404, b"not found")
                return
            self._send(200, p.read_bytes(), mimetypes.guess_type(str(p))[0] or "image/jpeg")
        else:
            self._send(404, b"not found")

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/save":
            self._send(404, b"not found")
            return
        name = parse_qs(u.query).get("name", [""])[0]
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n).decode("utf-8")
        (LABELS / (Path(name).stem + ".txt")).write_text(body, encoding="utf-8")
        self._send(200, b"ok")


def main():
    threading.Thread(target=lambda: print(f"OPEN http://127.0.0.1:{PORT}", flush=True), daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()