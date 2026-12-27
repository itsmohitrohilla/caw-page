#!/bin/sh
# Turns the rendered film pictures in film/reel into the web ones: wide for computers (l), upright for phones (p).
# A shot has 63 pictures. Where only 32 were rendered, ffmpeg works out one between every two, so the even numbers are
# always real ones. The others move too much for that: all their pictures are rendered.
set -e
cd "$(dirname "$0")/.."
rm -rf public/reel
# from, to, largest quality
make() {
  export between=$(mktemp -d) from=$1 to=public/reel/$2 most=$3
  mkdir -p $to
  for real in machines terminal mouse windows city laptop flight; do cp $from/$real-*.png "$between"/; done
  printf '%s\n' fire hourglass monolith | xargs -P 3 -n 1 sh -c 'ffmpeg -v error -framerate 10 -i $from/$1-%03d.png -frames:v 63 -start_number 0 \
    -vf "tpad=stop_mode=clone:stop=3,minterpolate=fps=20:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none" "$between/$1-%03d.png"' sh
  ls "$between" | xargs -P 4 -n 1 sh -c 'cwebp -quiet -q $most -m 6 "$between/$1" -o $to/${1%.png}.webp' sh
  rm -r "$between"
}
make film/reel l 62
make film/reel/tall p 52
du -sh public/reel/l public/reel/p
