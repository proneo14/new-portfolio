#!/bin/sh
# Rendered output -> what the page loads. Usage: encode.sh BLENDER_OUT WWW_DIR [f2]
# With f2 as the third argument the frames become the footer's sequence: WWW_DIR/f2 and outro.json.
# 1440 and 1080 are whole frames; tall is for phones held upright: frames_tall if rendered (scene.py with TALL=1), else the middle of the big ones.
set -e
out="$2/${3:-f}"
mkdir -p "$out/1440" "$out/1080" "$out/tall"
ls "$1/frames" | grep '^[0-9]*\.png$' | sed 's/\.png//' | xargs -P 8 -I{} ffmpeg -v error -y -i "$1/frames/{}.png" -filter_complex "[0]scale=2560:1440,split=3[a][b][c];[b]scale=1920:1080:flags=lanczos[b2];[c]crop=900:1440[c2]" \
  -map "[a]" -c:v libwebp -quality 86 "$out/1440/{}.webp" -map "[b2]" -c:v libwebp -quality 88 "$out/1080/{}.webp" -map "[c2]" -c:v libwebp -quality 86 "$out/tall/{}.webp"
[ -d "$1/frames_tall" ] && ls "$1/frames_tall" | sed 's/\.png//' | xargs -P 8 -I{} ffmpeg -v error -y -i "$1/frames_tall/{}.png" -vf scale=900:1440 -c:v libwebp -quality 84 "$out/tall/{}.webp"
if [ "$3" = f2 ]; then
  frames=$(ls "$1/frames" | sed -n 's/^0*\([0-9][0-9]*\)\.png$/\1/p' | paste -sd, -)
  echo "{\"frames\": [$frames]}" > "$2/outro.json"; exit
fi
ffmpeg -v error -y -i "$1/page/mark.png" -c:v libwebp -quality 90 "$2/mark.webp"
cp "$1/page/marks.json" "$2/marks.json"
# The drive-in must arrive before it can start and is mostly motion blur, so it is encoded smaller, and large screens get it at 1080p.
seq -f %04g 1 "$(grep -o '"intro": [0-9]*' "$1/page/marks.json" | grep -o '[0-9]*$')" | while read -r i; do if [ -f "$1/frames/$i.png" ]; then echo "$i"; fi; done |
  xargs -P 8 -I{} sh -c 'ffmpeg -v error -y -i "$1/frames/$3.png" -vf scale=1920:1080:flags=lanczos \
  -c:v libwebp -quality 75 "$2/1080/$3.webp" && cp "$2/1080/$3.webp" "$2/1440/$3.webp"' - "$1" "$out" {}
