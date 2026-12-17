"""Recover a two-column comparison when one or both dim headings disappear."""
import re
from .ocr import Line, QUALITIES, NUM
from .fixed import NAMES, title

def recover_columns(lines):
    # A comparison title sits ABOVE the two powers. On an ordinary item card
    # the same phrase can occur on a button below the effects.
    powers=[l for l in lines if re.fullmatch(r'[^0-9+%-]{0,2}[0-9]{4,12}',l.text)]
    qualities=[l for l in lines if l.text.startswith(QUALITIES)]
    banners=[l for l in lines if l.text=='替换藏品']
    candidates=[]
    for left in powers:
        for right in powers:
            gap=right.x-left.x
            if gap<5*max(left.height,right.height) or abs(left.y-right.y)>.07*gap:continue
            y=(left.y+right.y)/2
            mid=(left.x+right.x)/2
            banner=next((b for b in banners if .23*gap<y-b.y<1.6*gap and abs(b.x-mid)<.19*gap),None)
            # The sword icon shifts power numbers slightly to the right.
            center=banner.x if banner else mid-.06*gap
            qs=[next((l for l in qualities if .025*gap<p.y-l.y<.37*gap
                      and abs(l.x-p.x)<.42*gap),None) for p in (left,right)]
            if not any(qs):continue
            known=[NAMES.get(title(q.text[2:])) if q else None for q in qs]
            if not banner and not (known[0] and known[0]==known[1]):continue
            if all(qs) and abs(qs[0].y-qs[1].y)>.1*gap:continue
            # At least one stat per side, unless we can independently identify
            # both titles and the banner. Never invent a value for a blank side.
            has_rows=[any(.13*gap<l.y-y<1.15*gap and .03*gap<(l.x-center)*sign<1.1*gap
                          and NUM.fullmatch(l.text) and ('%' in l.text or l.text.startswith('+'))
                          for l in lines) for sign in (-1,1)]
            if not any(has_rows) or not (all(has_rows) or (banner and all(qs))):continue
            candidates.append((center,gap,y))
    if len(candidates)!=1:return None
    center,gap,y=candidates[0]
    # Retain all actual text outside the heading area. Only the dividers
    # are reconstructed. The parser splits the input BEFORE pairing rows.
    dim=[l for l in lines if .064*gap<l.y-y<.161*gap
         and abs(abs(l.x-center)-.47*gap)<.16*gap and len(l.text)<=5
         and not re.search(r'[0-9%+-]',l.text)]
    level=y+.113*gap
    clean=[l for l in lines if l not in dim]
    for sign in (-1,1):
        x=center+sign*.47*gap
        clean.append(Line('藏品属性',1.,x-.11*gap,level-.026*gap,x+.11*gap,level+.026*gap))
    return sorted(clean,key=lambda l:(l.y,l.x)),[l.text for l in dim],center
