"""Per-language film mix: narration on top, music and ambience ducked under it, sound effects placed on cue.

  voice : every line from voice/<lang>/<id>.wav placed at its slot start on the master timeline,
          high-passed at 70 Hz, gently compressed, levelled to about -20 dBFS RMS.
  music : ducked by --duck-music dB (default 9) while the narrator speaks, back up in the pauses.
  amb   : ducked by --duck-amb dB (default 5).
  sfx   : either a ready stem (--sfx sfx.wav) or built here from timed events (--events events.json:
          [{"t": 12.4, "file": "paper_slide.wav", "gain": 0.8, "pan": -0.2}, ...], files under --sfx-dir).

Every language gets its own mix because every narrator pauses in different places.
Output: <out>/mix_<lang>.wav (48 kHz, stereo, 24-bit), peak-limited to -0.2 dBFS. Loudness is set later
by master.sh, so the mix keeps its dynamics.

Usage:
  python mix.py --timeline timeline.json --voice voice --lang en de --music score.wav --amb room.wav \
                --events audio/events.json --sfx-dir audio/sfx --out audio/out
"""
import argparse, json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

SR = 48000


def lp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, "low", fs=SR, output="sos"), x).astype(np.float32)


def hp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, "high", fs=SR, output="sos"), x).astype(np.float32)


def rms_db(x):
    return 20 * np.log10(np.sqrt(np.mean(x ** 2) + 1e-12))


def load(path, n, mono=False):
    """Read any WAV, resample to 48 kHz, fit to n samples; stereo (2, n) unless mono."""
    a, sr = sf.read(path, dtype="float32", always_2d=True)
    a = a.T
    if sr != SR:
        a = signal.resample_poly(a, SR, sr, axis=1).astype(np.float32)
    if mono:
        a = a.mean(axis=0)
        out = np.zeros(n, np.float32); out[: min(n, len(a))] = a[:n]
        return out
    if a.shape[0] == 1:
        a = np.vstack([a, a])
    out = np.zeros((2, n), np.float32); out[:, : min(n, a.shape[1])] = a[:2, :n]
    return out


def compress(x, thr_db=-24, ratio=3.0, rel=0.12):
    r = np.exp(-1 / (rel * SR))
    env = signal.lfilter([1 - r], [1, -r], np.abs(x))
    lvl = 20 * np.log10(env + 1e-9)
    gain_db = np.where(lvl > thr_db, (thr_db - lvl) * (1 - 1 / ratio), 0)
    return (x * 10 ** (gain_db / 20)).astype(np.float32)


def voice_track(tl, voice, lang, n):
    v = np.zeros(n, np.float32)
    for s in tl["segments"]:
        p = voice / lang / f"{s['id']}.wav"
        if not p.exists():
            print(f"  missing {p}, slot left silent"); continue
        a = hp(load(p, int((s["dur"] + 1) * SR), mono=True), 70)
        i = int(s["start"] * SR)
        v[i: i + len(a)] += a[: max(0, n - i)]
    v = compress(v)
    spoken = v[np.abs(v) > 1e-3]
    if len(spoken):
        v *= 10 ** ((-20 - rms_db(spoken)) / 20)
    return v


def sfx_from_events(events, sfx_dir, n):
    out = np.zeros((2, n), np.float32)
    for e in events:
        a = load(sfx_dir / e["file"], int(e.get("max", 30) * SR))
        a = a[:, : np.max(np.nonzero(np.abs(a).sum(axis=0))[0], initial=0) + 1]
        pan = float(e.get("pan", 0.0)); g = float(e.get("gain", 1.0))
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        i = int(e["t"] * SR); j = min(n, i + a.shape[1])
        if i >= n:
            continue
        out[0, i:j] += a[0, : j - i] * g * l * 1.414
        out[1, i:j] += a[1, : j - i] * g * r * 1.414
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--voice", default="voice")
    ap.add_argument("--lang", nargs="+", required=True)
    ap.add_argument("--music"); ap.add_argument("--amb"); ap.add_argument("--sfx")
    ap.add_argument("--events"); ap.add_argument("--sfx-dir", default="audio/sfx")
    ap.add_argument("--music-gain", type=float, default=0.9)
    ap.add_argument("--amb-gain", type=float, default=0.8)
    ap.add_argument("--sfx-gain", type=float, default=0.75)
    ap.add_argument("--duck-music", type=float, default=9.0)
    ap.add_argument("--duck-amb", type=float, default=5.0)
    ap.add_argument("--out", default="audio/out")
    a = ap.parse_args()

    tl = json.load(open(a.timeline))
    n = int(tl["total"] * SR)
    zeros = np.zeros((2, n), np.float32)
    music = load(a.music, n) if a.music else zeros
    amb = load(a.amb, n) if a.amb else zeros
    if a.sfx:
        sfx = load(a.sfx, n)
    elif a.events:
        sfx = sfx_from_events(json.load(open(a.events)), Path(a.sfx_dir), n)
    else:
        sfx = zeros
    out_dir = Path(a.out); out_dir.mkdir(parents=True, exist_ok=True)

    for lang in a.lang:
        v = voice_track(tl, Path(a.voice), lang, n)
        speaking = lp(np.abs(v), 3) > 0.01                  # narrator active
        duck = lp(speaking.astype(np.float32), 1.5)         # smoothed 0..1
        gm = 10 ** ((-a.duck_music * duck) / 20)
        ga = 10 ** ((-a.duck_amb * duck) / 20)
        mix = music * gm * a.music_gain + amb * ga * a.amb_gain + sfx * a.sfx_gain
        mix[0] += v; mix[1] += v
        pk = float(np.abs(mix).max())
        if pk > 0.977:
            mix *= 0.977 / pk
        sf.write(out_dir / f"mix_{lang}.wav", mix.T, SR, subtype="PCM_24")
        print(f"{lang}: mix_{lang}.wav, {n / SR / 60:.1f} min, peak {20 * np.log10(max(pk, 1e-9)):.1f} dBFS")


if __name__ == "__main__":
    main()
