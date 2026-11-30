#!/usr/bin/env bash
# Finished files from a muted picture and per-language mixes.
#   1. optional film grain on the picture (ffmpeg, not the renderer: keeps the render fast)
#   2. two-pass loudness per language: pass one measures, pass two applies the exact correction
#   3. one MP4 per language with its language tag, plus every audio track as .m4a for multi-track upload
#
# Usage: master.sh --picture out/picture.mp4 --mixes audio/out --out out --name Film --lang "en de fr"
#                  [--lufs -14] [--tp -1.5] [--grain 6]
set -euo pipefail

LUFS=-14; TP=-1.5; GRAIN=0; NAME=Film; OUT=out; LANGS=en; PICTURE=""; MIXES=audio/out
while [[ $# -gt 0 ]]; do
  case $1 in
    --picture) PICTURE=$2; shift 2;;
    --mixes) MIXES=$2; shift 2;;
    --out) OUT=$2; shift 2;;
    --name) NAME=$2; shift 2;;
    --lang) LANGS=$2; shift 2;;
    --lufs) LUFS=$2; shift 2;;
    --tp) TP=$2; shift 2;;
    --grain) GRAIN=$2; shift 2;;
    *) echo "unknown option $1"; exit 1;;
  esac
done
mkdir -p "$OUT"

if [[ -n "$PICTURE" && "$GRAIN" != "0" ]]; then
  echo "== grain ($GRAIN)"
  ffmpeg -y -loglevel error -i "$PICTURE" -vf "noise=alls=${GRAIN}:allf=t+u" \
    -c:v libx264 -preset slow -crf 18 -tune grain -pix_fmt yuv420p "$OUT/picture_grain.mp4"
  PICTURE="$OUT/picture_grain.mp4"
fi

for l in $LANGS; do
  in="$MIXES/mix_$l.wav"
  [[ -f "$in" ]] || { echo "missing $in"; exit 1; }
  m=$(ffmpeg -hide_banner -i "$in" -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=11:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p')
  read -r I MTP LRA TH OFF <<< "$(echo "$m" | python3 -c "import json,sys;d=json.load(sys.stdin);print(d['input_i'],d['input_tp'],d['input_lra'],d['input_thresh'],d['target_offset'])")"
  ffmpeg -y -loglevel error -i "$in" \
    -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=11:measured_I=${I}:measured_TP=${MTP}:measured_LRA=${LRA}:measured_thresh=${TH}:offset=${OFF}:linear=true,aresample=48000" \
    -c:a aac -b:a 256k "$OUT/audio_$l.m4a"
  # MP4 wants ISO 639-2 three-letter codes
  case $l in en) iso=eng;; de) iso=ger;; es) iso=spa;; pt) iso=por;; fr) iso=fre;; ja) iso=jpn;; it) iso=ita;;
    ru) iso=rus;; zh) iso=chi;; ko) iso=kor;; hi) iso=hin;; *) iso=$l;; esac
  if [[ -n "$PICTURE" ]]; then
    ffmpeg -y -loglevel error -i "$PICTURE" -i "$OUT/audio_$l.m4a" -map 0:v -map 1:a -c copy -shortest \
      -metadata:s:a:0 language="$iso" "$OUT/${NAME}_$l.mp4"
  fi
  echo "   $l: measured ${I} LUFS -> ${LUFS} LUFS"
done
echo "== done: $OUT"
