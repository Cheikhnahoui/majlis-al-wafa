"""Build the film-length audio track for the web animatic.

The original recitation (assets/audio/recitation_original.ogg) is placed, unaltered, at
shots.json audio_offset inside silence of the full film duration, and encoded as MP3 (plays on
every phone browser). One continuous track lets the player use the audio as its only clock:
it starts inside the user's tap and is never restarted mid-film.
Usage: python tools/audio/make_timeline.py
"""
import json, os
import numpy as np, soundfile as sf, lameenc

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
shots = json.load(open(os.path.join(ROOT, "data", "shots.json"), encoding="utf-8"))
x, sr = sf.read(os.path.join(ROOT, "assets", "audio", "recitation_original.ogg"), dtype="float32")
if x.ndim > 1:
    x = x.mean(1)
total = int(round(shots["duration"] * sr)); off = int(round(shots["audio_offset"] * sr))
track = np.zeros(total, np.float32)
n = min(len(x), total - off); track[off:off + n] = x[:n]
pcm = (np.clip(track, -1, 1) * 32767).astype("<i2").tobytes()
enc = lameenc.Encoder(); enc.set_bit_rate(96); enc.set_in_sample_rate(sr); enc.set_channels(1); enc.set_quality(2)
out = enc.encode(pcm) + enc.flush()
dst = os.path.join(ROOT, "assets", "audio", "recitation_timeline.mp3")
open(dst, "wb").write(out)
print("sr", sr, "voice %.2fs at %.2fs, track %.2fs, %d KB" % (len(x) / sr, off / sr, total / sr, len(out) // 1024))
