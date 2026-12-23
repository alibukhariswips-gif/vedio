import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
import urllib.request

W, H, FPS = 1920, 1080, 30
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MUSIC = "assets/music.mp3"
LOCAL = os.environ.get("RENDER_LOCAL") == "1"

key = sys.argv[1]
with open(f"renders/{key}/plan.json", "r", encoding="utf-8") as fh:
    plan = json.load(fh)

work = f"work/{key}"
out_dir = "out"
shutil.rmtree(work, ignore_errors=True)
os.makedirs(work, exist_ok=True)
os.makedirs(out_dir, exist_ok=True)

ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", str(FPS)]
AENC = ["-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2"]


def run(cmd, cwd=None):
    print("RUN:", " ".join(cmd)[:220], flush=True)
    subprocess.run(cmd, check=True, cwd=cwd)


def probe_duration(path):
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def fetch(src, dest):
    if os.path.exists(src):
        shutil.copy(src, dest)
        return
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as fh:
                shutil.copyfileobj(resp, fh)
            return
        except Exception as err:
            last = err
            time.sleep(3)
    raise RuntimeError(f"Could not download {src}: {last}")


def srt_time(t):
    ms = int(round(t * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def make_srt(text, total, path):
    words = text.split()
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 9 or (re.search(r"[.!?]$", w) and len(cur) >= 5):
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))
    weights = [max(len(c), 1) for c in chunks]
    tot = sum(weights)
    t = 0.0
    lines = []
    for i, c in enumerate(chunks):
        d = total * weights[i] / tot
        wrapped = "\n".join(textwrap.wrap(c, 64))
        lines.append(f"{i + 1}\n{srt_time(t)} --> {srt_time(t + d)}\n{wrapped}\n")
        t += d
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def make_card(path, text, seconds):
    txt = f"{work}/card_{os.path.basename(path)}.txt"
    wrapped = "\n".join(textwrap.fill(p, 34) for p in text.split("\n"))
    with open(txt, "w", encoding="utf-8") as fh:
        fh.write(wrapped)
    vf = (
        f"drawtext=fontfile={FONT}:textfile={txt}:fontcolor=white:fontsize=72:"
        f"x=(w-text_w)/2:y=(h-text_h)/2:line_spacing=18:text_align=center,"
        f"fade=t=in:st=0:d=0.8,fade=t=out:st={seconds - 0.8}:d=0.8"
    )
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0x0b1320:s={W}x{H}:d={seconds}:r={FPS}",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(seconds), "-vf", vf] + ENC + AENC + [path])


parts = []
intro = f"{work}/intro.mp4"
make_card(intro, plan["title"], 4)
parts.append(intro)

for sc in plan["scenes"]:
    n = int(sc["scene_number"])
    sdir = f"{work}/s{n:02d}"
    os.makedirs(sdir, exist_ok=True)
    audio = sc["audio"]
    length = probe_duration(audio)
    clips = sc["clips"][:4]
    if not clips:
        raise RuntimeError(f"Scene {n} has no clips")
    seg = length / len(clips)
    seg_files = []
    for i, c in enumerate(clips):
        src = f"{sdir}/src{i}.mp4"
        fetch(c["url"], src)
        out = f"{sdir}/seg{i}.mp4"
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=yuv420p"
        run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src, "-t", f"{seg:.3f}", "-vf", vf, "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", out])
        seg_files.append(out)
        os.remove(src)
    with open(f"{sdir}/list.txt", "w") as fh:
        fh.write("\n".join(f"file 'seg{i}.mp4'" for i in range(len(seg_files))))
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "scene_video.mp4"], cwd=sdir)
    make_srt(sc["narration"], length, f"{sdir}/scene.srt")
    style = ("FontName=DejaVu Sans,Bold=1,FontSize=11,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
             "BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=40")
    vf = (f"subtitles=scene.srt:force_style='{style}',"
          f"fade=t=in:st=0:d=0.4,fade=t=out:st={length - 0.4:.3f}:d=0.4")
    scene_out = f"{sdir}/scene.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", "scene_video.mp4", "-i", os.path.abspath(audio), "-vf", vf,
         "-map", "0:v", "-map", "1:a", "-t", f"{length:.3f}"] + ENC + AENC + ["scene.mp4"], cwd=sdir)
    parts.append(scene_out)
    print(f"scene {n} done ({length:.1f}s, {len(clips)} clips)", flush=True)

outro = f"{work}/outro.mp4"
make_card(outro, "Thanks for watching\nNew documentary every day", 5)
parts.append(outro)

with open(f"{work}/final_list.txt", "w") as fh:
    fh.write("\n".join(f"file '{os.path.abspath(p)}'" for p in parts))
nomusic = f"{out_dir}/final_nomusic.mp4"
run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{work}/final_list.txt",
     "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-maxrate", "1500k", "-bufsize", "3000k", "-pix_fmt", "yuv420p"]
    + AENC + ["-movflags", "+faststart", nomusic])

final = f"{out_dir}/final.mp4"
has_music = os.path.exists(MUSIC)
if has_music:
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", nomusic, "-stream_loop", "-1", "-i", MUSIC,
         "-filter_complex", "[1:a]volume=0.10[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", final])
    os.remove(nomusic)
else:
    os.rename(nomusic, final)

res = subprocess.run(
    ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "json", final],
    capture_output=True, text=True, check=True,
)
streams = json.loads(res.stdout)["streams"]
vid = [s for s in streams if s["codec_type"] == "video"][0]
has_audio = any(s["codec_type"] == "audio" for s in streams)
duration = probe_duration(final)
size_mb = round(os.path.getsize(final) / 1048576, 1)
if (vid["width"], vid["height"]) != (W, H) or not has_audio:
    raise RuntimeError(f"Bad output: {vid['width']}x{vid['height']}, audio={has_audio}")

repo = os.environ.get("GITHUB_REPOSITORY", "local/local")
video_url = f"https://github.com/{repo}/releases/download/render-{key}/final.mp4"
if not LOCAL:
    run(["gh", "release", "create", f"render-{key}", final, "--title", f"Render {key}", "--notes", "Rendered video for review"])

done = {"key": key, "video_url": video_url, "duration_seconds": round(duration, 1), "width": vid["width"],
        "height": vid["height"], "size_mb": size_mb, "has_music": has_music, "scenes": len(plan["scenes"])}
os.makedirs(f"renders/{key}", exist_ok=True)
with open(f"renders/{key}/done.json", "w", encoding="utf-8") as fh:
    json.dump(done, fh, indent=2)
print(json.dumps(done), flush=True)
