#!/usr/bin/env bash
# One command: script -> narration -> timeline -> sound cues -> mix -> subtitles -> picture -> masters.
#   ./build.sh               full build (narration lines that already exist are skipped)
#   ./build.sh --no-render   everything except the picture render
set -euo pipefail
cd "$(dirname "$0")"

# ---- set these ----------------------------------------------------------------
SKILLS=~/.claude/skills                # where narrator / film-master / documentary-director live
LANGS="en"                             # narrated languages, first one is the script's language
COMP=Film                              # Remotion composition id
NAME=Film                              # output file prefix
VPY=python3                            # python with mlx-audio (narration)
TPY=python3                            # python with numpy scipy soundfile (timeline, mix, subs)
# --------------------------------------------------------------------------------

echo "== 1. narration"
for l in $LANGS; do
  [[ -f voice/$l/_ref.wav ]] || { echo "design the $l narrator first (narrator skill)"; exit 1; }
  $VPY "$SKILLS/narrator/scripts/narrate.py" lines --lang "$l" --out voice --script "script/segments_$l.json"
done

echo "== 2. timeline"
$TPY "$SKILLS/documentary-director/scripts/timeline.py" --script script/segments_en.json \
  --langs $LANGS --voice voice --out video/src/timeline.json

echo "== 3. sound cues from the shot plan"
(cd video && npx tsx -e 'import { events } from "./src/plan"; import { writeFileSync } from "node:fs";
  writeFileSync("../audio/events.json", JSON.stringify(events(), null, 1));')

echo "== 4. mix per language"
MIX_ARGS=(--timeline video/src/timeline.json --voice voice --lang $LANGS --out audio/out)
[[ -f audio/score.wav ]] && MIX_ARGS+=(--music audio/score.wav)
[[ -f audio/amb.wav ]] && MIX_ARGS+=(--amb audio/amb.wav)
[[ -f audio/events.json ]] && MIX_ARGS+=(--events audio/events.json --sfx-dir audio/sfx)
$TPY "$SKILLS/film-master/scripts/mix.py" "${MIX_ARGS[@]}"

echo "== 5. subtitles"
$TPY "$SKILLS/film-master/scripts/srt.py" --timeline video/src/timeline.json --voice voice --out subs --lang $LANGS

PIC=()
if [[ "${1:-}" != "--no-render" ]]; then
  echo "== 6. picture (muted)"
  (cd video && npx remotion render "$COMP" ../out/picture.mp4 --muted --codec h264 --crf 16 --log=error)
  PIC=(--picture out/picture.mp4 --grain 6)
fi

echo "== 7. masters"
bash "$SKILLS/film-master/scripts/master.sh" "${PIC[@]}" --mixes audio/out --out out --name "$NAME" --lang "$LANGS"
cp subs/*.srt out/ 2>/dev/null || true
echo "== done: out/"
