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
vo_path = os.path.join(ROOT, "data", "voiceover.json")
if os.path.exists(vo_path):   # spoken intro: pieces of the voice recording, joined in their pauses,
    vo = json.load(open(vo_path, encoding="utf-8"))          # ending exactly at vo["end_at"]
    v, vsr = sf.read(os.path.join(ROOT, vo["source"]), dtype="float32")
    if v.ndim > 1:
        v = v.mean(1)
    assert vsr == sr, "resampling not implemented"
    nf = int(sr * vo["fade_ms"] / 1000)
    ramp = np.sin(np.linspace(0, np.pi / 2, nf)) ** 2
    parts = []
    for k, pc in enumerate(vo["pieces"]):
        c = v[int(round(pc["src_in"] * sr)): int(round(pc["src_out"] * sr))].copy()
        c[:nf] *= ramp
        if k < len(vo["pieces"]) - 1:
            c[-nf:] *= ramp[::-1]
        parts.append(c)
    clip = np.concatenate(parts) * 10 ** (vo["gain_db"] / 20)
    ne = int(sr * vo["end_fade_ms"] / 1000)
    clip[-ne:] *= np.linspace(1, 0, ne)
    end = int(round(vo["end_at"] * sr)); at = end - len(clip)
    assert at >= 0, "voice excerpt is longer than the time before the recitation"
    # the recitation file opens with ~0.1 s of room tone before the first word: hand it over to the
    # voice (that stretch must be speech-free) so the voice runs straight into the first word
    lead = track[at:end]
    assert np.sqrt((lead ** 2).mean()) < 10 ** (-45 / 20), "voice overlaps recitation speech"
    nz = np.nonzero(np.abs(lead) > 0)[0]
    if len(nz):
        g = np.zeros(len(lead), np.float32)
        nfi = int(0.015 * sr)
        g[-nfi:] = np.linspace(0, 1, nfi)
        track[at:end] *= g
        print("room tone before the first word: %.3f s, max %.4f (faded under the voice)" % ((len(lead) - nz[0]) / sr, np.abs(lead).max()))
    track[at:end] += clip
    print("voice: %.2f s placed at film %.2f-%.2f, peak %.2f" % (len(clip) / sr, at / sr, end / sr, np.abs(clip).max()))
if "outro_audio" in shots:   # outro voice: whole recording, unedited; its last sample is the film's last
    oa = shots["outro_audio"]
    v, vsr = sf.read(os.path.join(ROOT, oa["source"]), dtype="float32")
    if v.ndim > 1:
        v = v.mean(1)
    assert vsr == sr, "resampling not implemented"
    speech = v[np.abs(v) > 0.02]; rec = track[np.abs(track) > 0.02]
    match = 20 * np.log10(np.sqrt((rec ** 2).mean()) / np.sqrt((speech ** 2).mean()))
    gain = min(10 ** (match / 20), 0.95 / np.abs(v).max())       # level-match, never clip
    at = int(round(oa["film_at"] * sr))
    track = track[:at + len(v)]
    if len(track) < at + len(v):
        track = np.concatenate([track, np.zeros(at + len(v) - len(track), np.float32)])
    assert np.abs(track[at:]).max() < 1e-3, "outro voice overlaps the recitation"
    track[at:] = v * gain
    assert abs(len(track) / sr - shots["duration"]) < 0.002, "film duration != end of outro voice"
    print("outro: %.4f s at film %.2f-%.4f, gain %+.1f dB" % (len(v) / sr, at / sr, len(track) / sr, 20 * np.log10(gain)))
pcm = (np.clip(track, -1, 1) * 32767).astype("<i2").tobytes()
enc = lameenc.Encoder(); enc.set_bit_rate(96); enc.set_in_sample_rate(sr); enc.set_channels(1); enc.set_quality(2)
out = enc.encode(pcm) + enc.flush()
dst = os.path.join(ROOT, "assets", "audio", "recitation_timeline.mp3")
open(dst, "wb").write(out)
print("sr", sr, "voice %.2fs at %.2fs, track %.2fs, %d KB" % (len(x) / sr, off / sr, total / sr, len(out) // 1024))
