"""Writes src/letters.json: the outlines of the headline's letters, taken from the page's own font. Needs fonttools, brotli and skia-pathops."""
import json
import re
from pathlib import Path
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import OverlapMode, instantiateVariableFont

root = Path(__file__).parent.parent
font = TTFont(root / 'public/fonts/fredoka.woff2')
wanted = {'wght': 600}
font = instantiateVariableFont(font, {a.axisTag: wanted.get(a.axisTag, a.defaultValue) for a in font['fvar'].axes}, overlap=OverlapMode.REMOVE)
em, head, glyphs, names = font['head'].unitsPerEm, font['hhea'], font.getGlyphSet(), font.getBestCmap()


def len_of(part):
    n = [float(x) for x in re.findall(r'-?[\d.]+', part)]
    return max(n) - min(n) if len(n) > 8 else 0


def path(letter):
    pen = SVGPathPen(glyphs)
    glyphs[names[ord(letter)]].draw(pen)
    # The outer line first: three.js reads the first one's direction as solid.
    return ''.join(sorted((part + 'Z' for part in pen.getCommands().split('Z') if part), key=len_of, reverse=True))


out = {'em': em, 'baseline': head.ascent / (head.ascent - head.descent), 'glyphs': {c: path(c) for c in sorted(set('Sayit.Cawdoesit.'))}}
(root / 'src/letters.json').write_text(json.dumps(out) + '\n')
