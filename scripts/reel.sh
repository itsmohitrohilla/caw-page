#!/bin/sh
# Turns the rendered film pictures in film/reel into the web ones: large for computers, small for phones.
# A shot has 63 pictures. Where only 32 were rendered, ffmpeg works out one between every two, so the even numbers are
# always real ones. The city, the office and the flight move too much for that: all their pictures are rendered.
set -e
cd "$(dirname "$0")/.."
export between=$(mktemp -d)
for real in city office flight; do cp film/reel/$real-*.png "$between"/; done
printf '%s\n' fire typewriter screens hourglass microphone monolith | xargs -P 3 -n 1 sh -c 'ffmpeg -v error -framerate 10 -i film/reel/$1-%03d.png -frames:v 63 -start_number 0 \
  -vf "tpad=stop_mode=clone:stop=3,minterpolate=fps=20:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none" "$between/$1-%03d.png"' sh
rm -rf public/reel
mkdir -p public/reel/l public/reel/s
ls "$between" | xargs -P 4 -n 1 sh -c 'n=${1%.png}; q=62; case $n in screens*) q=38;; esac # the television snow is heavy
  cwebp -quiet -q $q -m 6 "$between/$1" -o public/reel/l/$n.webp && cwebp -quiet -q $q -m 6 -resize 960 0 "$between/$1" -o public/reel/s/$n.webp' sh
rm -r "$between"
du -sh public/reel/l public/reel/s
