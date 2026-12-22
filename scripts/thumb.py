import json
import os
import shutil
import subprocess
import sys
import textwrap
import time
import urllib.request

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
key = sys.argv[1]
with open(f"thumbs/{key}/plan.json", "r", encoding="utf-8") as fh:
    plan = json.load(fh)

work = f"work_thumb/{key}"
shutil.rmtree(work, ignore_errors=True)
os.makedirs(work, exist_ok=True)


def fetch(src, dest):
    if os.path.exists(src):
        shutil.copy(src, dest)
        return
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as fh:
                shutil.copyfileobj(resp, fh)
            return
        except Exception as err:
            last = err
            time.sleep(3)
    raise RuntimeError(f"Could not download {src}: {last}")


def probe_duration(path):
    res = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


src = f"{work}/src.mp4"
fetch(plan["clip_url"], src)
t = min(2.0, max(probe_duration(src) / 2, 0.1))

main_txt = f"{work}/main.txt"
sub_txt = f"{work}/sub.txt"
with open(main_txt, "w", encoding="utf-8") as fh:
    fh.write("\n".join(textwrap.wrap(plan["main_text"], 18)))
with open(sub_txt, "w", encoding="utf-8") as fh:
    fh.write("\n".join(textwrap.wrap(plan["sub_text"], 30)))

vf = (
    "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
    "eq=contrast=1.12:saturation=1.2,"
    "drawbox=x=0:y=ih*0.38:w=iw:h=ih*0.62:color=black@0.55:t=fill,"
    f"drawtext=fontfile={FONT}:textfile={main_txt}:fontcolor=white:fontsize=88:borderw=5:bordercolor=black:"
    "x=60:y=h*0.42:line_spacing=6,"
    f"drawtext=fontfile={FONT}:textfile={sub_txt}:fontcolor=0xFFD400:fontsize=46:borderw=4:bordercolor=black:"
    "x=60:y=h-th-50:line_spacing=4"
)
out = f"thumbs/{key}/thumbnail.jpg"
for q in (3, 6, 10, 15):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", "-vf", vf,
                    "-q:v", str(q), out], check=True)
    if os.path.getsize(out) < 1900000:
        break
size = os.path.getsize(out)
if size >= 2000000:
    raise RuntimeError(f"Thumbnail too large: {size} bytes")
print(f"thumbnail ok: {size} bytes", flush=True)
