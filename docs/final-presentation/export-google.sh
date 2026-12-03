#!/usr/bin/env bash
# The files to paste into Google Slides (narrative-refactor.md §6.10), named by
# slide: pages 1-10 of build/main.pdf (main slides, bonus, G1-G3) as
# 3840x2160 PNGs, the clip re-encoded to stream, and the GIFs for slides 5, 7.
# Usage: ./export-google.sh   (from any folder; rewrites google-slides/)
set -euo pipefail
cd "$(dirname "$0")"
out=google-slides

make
# guard: G1 and G3 are pages 8 and 10, so slides 1-10 are the Google deck
pdftotext -f 8 -l 8 build/main.pdf - | grep -q "G1" || { echo "page 8 is not G1"; exit 1; }
pdftotext -f 10 -l 10 build/main.pdf - | grep -q "G3" || { echo "page 10 is not G3"; exit 1; }

rm -rf "$out" && mkdir "$out" # generated folder: everything in it is rebuilt here
pdftoppm -png -scale-to-x 3840 -scale-to-y 2160 -f 1 -l 10 build/main.pdf "$out/slide" # slide-01.png ...

# Same crop as figs/clip-still.png, so the video lands exactly on slide 2's still.
# 60 -> 30 fps and CRF 28: about 8 MB instead of 59 (the moving wind streaks
# in the background are what cost bits); no visible loss at slide size.
ffmpeg -v error -y -i sailgym-demo-20s.mp4 -vf "crop=2775:1545:90:150,scale=1920:-2,fps=30" \
  -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p -movflags +faststart -an \
  "$out/slide-02-video-over-the-still.mp4"
cp figs/fleet.gif "$out/slide-05-gif-over-the-now-picture.gif"
cp figs/bonus.gif "$out/slide-07-gif-full-slide.gif"

ls -lh "$out"
