import json
import os
import subprocess
import sys

import numpy as np
import soundfile as sf
from kokoro import KPipeline

SAMPLE_RATE = 24000
key = sys.argv[1]
voice = os.environ.get("KOKORO_VOICE", "am_michael")

with open(f"jobs/{key}/scenes.json", "r", encoding="utf-8") as fh:
    scenes = json.load(fh)

out_dir = f"audio/{key}"
os.makedirs(out_dir, exist_ok=True)
pipe = KPipeline(lang_code="a")

manifest = []
for sc in scenes:
    n = int(sc["scene_number"])
    chunks = []
    for _gs, _ps, audio in pipe(sc["narration"], voice=voice, speed=0.95):
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        chunks.append(np.asarray(audio, dtype=np.float32))
    if not chunks:
        raise SystemExit(f"No audio generated for scene {n}")
    wave = np.concatenate(chunks + [np.zeros(int(SAMPLE_RATE * 0.4), dtype=np.float32)])
    wav_path = f"{out_dir}/scene_{n:02d}.wav"
    mp3_path = f"{out_dir}/scene_{n:02d}.mp3"
    sf.write(wav_path, wave, SAMPLE_RATE)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path, "-codec:a", "libmp3lame", "-qscale:a", "2", mp3_path],
        check=True,
    )
    os.remove(wav_path)
    manifest.append({"scene_number": n, "file": mp3_path, "duration_seconds": round(len(wave) / SAMPLE_RATE, 2)})
    print(f"scene {n}: {manifest[-1]['duration_seconds']}s", flush=True)

with open(f"{out_dir}/manifest.json", "w", encoding="utf-8") as fh:
    json.dump({"topic_key": key, "voice": voice, "scenes": manifest}, fh, indent=2)
print("done")
