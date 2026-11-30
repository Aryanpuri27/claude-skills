"""Subtitles from the exact sentence timings the narrator wrote, placed on the film's master timeline.

  narrated language : voice/<lang>/<id>.json holds each sentence's start/end inside its line.
  subtitle-only     : pass --translation subs_<lang>.json ({id: text}); it borrows the English line's
                      time span and shares it across its own sentences by character count.

Long sentences split at clause marks; cues last at least 1.2 s and never overlap; max 2 lines
(~42 chars a line, 18 for Japanese, 24 for Korean).

Usage:
  python srt.py --timeline timeline.json --voice voice --out subs --lang en de fr
  python srt.py --timeline timeline.json --voice voice --out subs --lang hi --translation script/subs_hi.json
"""
import argparse, json, re
from pathlib import Path


def fmt(t):
    h, r = divmod(max(0, t), 3600); m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}".replace(",1000", ",999")


def chunks(text, lang):
    lim = 36 if lang in ("ja", "zh") else 48 if lang == "ko" else 84
    if len(text) <= lim:
        return [text]
    marks = r"(?<=[、，])" if lang in ("ja", "zh") else r"(?<=[,;:—–])\s+"
    out, cur = [], ""
    for p in [p for p in re.split(marks, text) if p]:
        cand = cur + ("" if lang in ("ja", "zh") or not cur else " ") + p
        if cur and len(cand) > lim:
            out.append(cur); cur = p
        else:
            cur = cand
    if cur:
        out.append(cur)
    final = []
    for c in out:
        while len(c) > lim:
            if lang in ("ja", "zh"):
                final.append(c[:lim]); c = c[lim:]
            else:
                cut = c.rfind(" ", 0, lim); cut = cut if cut > 20 else lim
                final.append(c[:cut]); c = c[cut:].strip()
        final.append(c)
    return final


def wrap(text, lang):
    lim = 18 if lang in ("ja", "zh") else 24 if lang == "ko" else 42
    if len(text) <= lim:
        return text
    if lang in ("ja", "zh"):
        mid = len(text) // 2; return text[:mid] + "\n" + text[mid:]
    words, best = text.split(), None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        if best is None or abs(len(a) - len(b)) < best[0]:
            best = (abs(len(a) - len(b)), a + "\n" + b)
    return best[1] if best else text


def sentences_of(sid, lang, voice, translation, base_lang):
    if translation is None:
        return json.load(open(voice / lang / f"{sid}.json"))["sentences"]
    ref = json.load(open(voice / base_lang / f"{sid}.json"))["sentences"]
    a, b = ref[0]["start"], ref[-1]["end"]
    parts = [p.strip() for p in re.split(r"(?<=[.!?।。])\s*", translation[sid]) if p.strip()]
    total, t, out = sum(len(p) for p in parts), a, []
    for p in parts:
        d = (b - a) * len(p) / total
        out.append(dict(text=p, start=t, end=t + d - 0.15)); t += d
    return out


def build(lang, tl, voice, out, translation=None, base_lang="en"):
    cues = []
    for s in tl["segments"]:
        for sent in sentences_of(s["id"], lang, voice, translation, base_lang):
            parts = chunks(sent["text"], lang)
            total = sum(len(p) for p in parts); t = s["start"] + sent["start"]; span = sent["end"] - sent["start"]
            for p in parts:
                d = span * len(p) / total
                cues.append([t, t + d, p]); t += d
    for i, c in enumerate(cues):
        nxt = cues[i + 1][0] if i + 1 < len(cues) else c[1] + 3
        c[1] = min(max(c[1] + 0.25, c[0] + 1.2), nxt - 0.04)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{lang}.srt", "w", encoding="utf-8") as f:
        for i, (a, b, txt) in enumerate(cues, 1):
            f.write(f"{i}\n{fmt(a)} --> {fmt(b)}\n{wrap(txt, lang)}\n\n")
    print(lang, len(cues), "cues ->", out / f"{lang}.srt")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--voice", default="voice")
    ap.add_argument("--out", default="subs")
    ap.add_argument("--lang", nargs="+", required=True)
    ap.add_argument("--translation", help="subtitle-only language: JSON {id: text}")
    ap.add_argument("--base-lang", default="en", help="whose timings a subtitle-only language borrows")
    a = ap.parse_args()
    tl = json.load(open(a.timeline))
    tr = json.load(open(a.translation)) if a.translation else None
    for l in a.lang:
        build(l, tl, Path(a.voice), Path(a.out), tr, a.base_lang)
