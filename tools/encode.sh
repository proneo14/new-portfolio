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
  echo "{\"frames\": [$frames]}" > "$2/outro.json"; cp "$1/live-f2.json" "$2/"; exit
fi
ffmpeg -v error -y -i "$1/page/mark.png" -c:v libwebp -quality 90 "$2/mark.webp"
cp "$1/page/marks.json" "$1/page/live.json" "$1/page/live-tall.json" "$2/"
# The drive-in (all but its last picture, which the blinkers use) must arrive before it can start: over 10 Mbps that means under 8 MB, so it is squeezed harder.
# Until the car has stopped it is mostly motion blur, and large screens get it at 1080p.
ls "$1/frames" | sed -n 's/^\([0-9]*\)\.png$/\1/p' | awk '$1 < 96' | xargs -P 8 -I{} sh -c '
  ffmpeg -v error -y -i "$1/frames/$3.png" -vf scale=1920:1080:flags=lanczos -c:v libwebp -compression_level 6 -quality 62 "$2/1080/$3.webp"
  if [ "$3" -lt 67 ]; then cp "$2/1080/$3.webp" "$2/1440/$3.webp"; else ffmpeg -v error -y -i "$1/frames/$3.png" -c:v libwebp -compression_level 6 -quality 55 "$2/1440/$3.webp"; fi
  [ ! -f "$1/frames_tall/$3.png" ] || ffmpeg -v error -y -i "$1/frames_tall/$3.png" -c:v libwebp -compression_level 6 -quality 68 "$2/tall/$3.webp"' - "$1" "$out" {}
