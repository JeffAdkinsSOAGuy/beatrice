#!/usr/bin/env python3
"""
fountain_to_ssml.py  v2

NEW IN v2
  - Parentheticals become PERFORMANCE, not silence:
      (beat)      -> a real pause
      (quietly)   -> soft volume, slower
      (screams)   -> loud, faster, higher
      (to Patsy)  -> ignored (stage direction, not delivery)
  - Fountain markup stripped: _underline_, *italic*, **bold**
  - Ellipses become trailing-off pauses; em-dashes become cut-offs

Usage:  python fountain_to_ssml.py Beatrice_13.fountain
"""

import re, sys, os, html

INCLUDE_ACTION = True
INCLUDE_SLUGS  = True
USE_PARENS     = True
MAX_CHARS      = 18500
PRICE_PER_MILLION = 16.00   # USD per 1M chars, neural voices. Check your
                            # region on the Azure pricing page and set this.

NARRATOR = ("en-GB-AlfieNeural", "0%", "1.05")

CAST = {
    "BEATRICE":          ("en-GB-SoniaNeural",  "-8%",  "0.95"),
    "YOUNG BEATRICE":    ("en-GB-SoniaNeural",  "+14%", "1.08"),
    "MAVIOUS":           ("en-GB-LibbyNeural",  "-3%",  "0.97"),
    "DURAND":            ("en-GB-RyanNeural",   "-6%",  "0.93"),
    "YOUNG DURAND":      ("en-GB-RyanNeural",   "+10%", "1.05"),
    "PEARL":             ("en-GB-OliviaNeural", "0%",   "1.02"),
    "YOUNG PEARL":       ("en-GB-OliviaNeural", "+16%", "1.10"),
    "PATSY":             ("en-GB-BellaNeural",  "+6%",  "1.06"),
    "PERCELLA":          ("en-GB-AbbiNeural",   "-4%",  "0.98"),
    "FELICITY":          ("en-US-JennyNeural",  "+8%",  "1.12"),
    "MRS. ROGERS":       ("en-IE-EmilyNeural",  "-10%", "0.90"),
    "GHOST 4":           ("en-GB-HollieNeural", "0%",   "1.00"),
    "PATSY O.S":         ("en-GB-BellaNeural",  "+6%",  "1.06"),
    "MARY":              ("en-GB-MiaNeural",    "+2%",  "1.02"),
    "OLDER MARY":        ("en-GB-LibbyNeural",  "-8%",  "0.94"),
    "CARRIE":            ("en-GB-HollieNeural", "-2%",  "1.06"),
    "TRISTANNA":         ("en-GB-AbbiNeural",   "+6%",  "1.04"),
    "ELIZABETH":         ("en-GB-BellaNeural",  "-4%",  "1.08"),
    "PAULINE":           ("en-GB-MaisieNeural", "+2%",  "1.02"),
    "MEREDITH":          ("en-GB-MaisieNeural", "+6%",  "0.98"),
    "ANNA":              ("en-GB-MaisieNeural", "+6%",  "1.00"),
    "CARMEN":            ("en-GB-LibbyNeural",  "-12%", "0.92"),
    "SABRINA":           ("en-GB-AbbiNeural",   "+4%",  "1.06"),
    "SUSANNAH":          ("en-GB-HollieNeural", "+8%",  "1.02"),
    "GIRL 1":            ("en-GB-HollieNeural", "+10%", "1.04"),
    "GIRL 2":            ("en-GB-AbbiNeural",   "+8%",  "1.04"),
    "GIRL 3":            ("en-GB-BellaNeural",  "+8%",  "1.04"),
    "ADELAIDE":          ("en-GB-LibbyNeural",  "-6%",  "0.96"),
    "YOUNG ADELAIDE":    ("en-GB-LibbyNeural",  "+10%", "1.04"),
    "MARGARET":          ("en-GB-SoniaNeural",  "-14%", "0.92"),
    "MADAME SEREINE":    ("fr-FR-DeniseNeural", "-4%",  "0.96"),
    "EARL OF CRANMOOR":  ("en-GB-ThomasNeural", "-8%",  "0.92"),
    "LADY CRANMOOR":     ("en-GB-BellaNeural",  "-10%", "0.94"),
    "HONOURABLE THORNE": ("en-GB-ElliotNeural", "-4%",  "0.94"),
    "DELTA":             ("en-GB-NoahNeural",   "0%",   "0.98"),
    "MRS. DELTA":        ("en-GB-OliviaNeural", "-8%",  "0.96"),
    "PRINCESS HELENA":   ("en-GB-SoniaNeural",  "+4%",  "0.90"),
    "MILLICENT FAWCETT": ("en-GB-OliviaNeural", "-6%",  "0.94"),
    "KATELYN":           ("en-GB-AbbiNeural",   "+2%",  "1.02"),
    "HOWARD":            ("en-GB-EthanNeural",  "+6%",  "1.04"),
    "THOMAS":            ("en-GB-OliverNeural", "+4%",  "1.02"),
    "ARTHUR":            ("en-GB-EthanNeural",  "0%",   "1.00"),
    "INSPECTOR MULLINS": ("en-GB-NoahNeural",   "-8%",  "0.94"),
    "NURSE":             ("en-GB-HollieNeural", "-4%",  "0.98"),
    "PAGE":              ("en-GB-EthanNeural",  "+8%",  "1.04"),
    "MODEL":             ("en-GB-AbbiNeural",   "+6%",  "1.04"),
    "TINY TIM":          ("en-GB-MaisieNeural", "+4%",  "0.95"),
    "ROSA":              ("en-GB-HollieNeural", "-4%",  "1.04"),
    "SIGNWRITER":        ("en-GB-ElliotNeural", "+2%",  "1.00"),
}
DEFAULT = ("en-GB-LibbyNeural", "0%", "1.00")

# (pause_before_ms, pitch_delta, rate_multiplier, volume)
PAREN_RULES = [
    (r'^beat$|^then$|^a beat',                      (650,  0, 1.00, None)),
    (r'hesitat|indecisive|lost in thought|pauses',  (800, -2, 0.94, None)),
    (r'afterthought',                               (500,  0, 0.96, None)),
    (r'dying whisper|weak|gasping',                 (350, -6, 0.84, 'x-soft')),
    (r'whisper|quietly|softly|half to herself|'
     r'to self|private smile|quiet',                (250, -3, 0.92, 'soft')),
    (r'scream|wail|shout|louder|rage|furious',      (100,  8, 1.10, 'loud')),
    (r'emphatic|inciting|podium|chants',            (150,  3, 1.02, 'loud')),
    (r'cold|curt|level|venomous|hissing|callous|'
     r'condescend|mocks|sarcastic|cutting',         (300, -4, 0.92, None)),
    (r'excited|ecstatic|brightly|enthusias|'
     r'confidently|hopeful|smiles broadly|flattered|'
     r'enchanted|admiring|pride|laugh|amused|'
     r'conspiratorial',                             (150,  5, 1.06, None)),
    (r'sad|disappointed|stunned|thrown|scared|'
     r'pleading|concerned|frustrated|annoyed|recoils|'
     r'shocked|alarmed|dubious|suspicious|confused|'
     r'nervous|stung|fight goes out',               (400, -4, 0.93, None)),
    (r'interrupting|quickly|crisp',                 (  0,  2, 1.14, None)),
    (r'rehearsed|normal tone',                      (200,  0, 1.06, None)),
    (r'epiphany|recognition',                       (700,  2, 0.96, None)),
]

IGNORE_PAREN = re.compile(
    r'^(to |point|dips|calling back|she |he |in beatrice|'
    r'her mother|the shop voice|her own voice|from the)', re.I)


def paren_effect(parens):
    pause, dp, rm, vol = 0, 0, 1.0, None
    for p in parens:
        t = p.strip().lower()
        if IGNORE_PAREN.match(t):
            continue
        for pat, (pz, pd, r, v) in PAREN_RULES:
            if re.search(pat, t):
                pause = max(pause, pz); dp += pd; rm *= r; vol = v or vol
                break
    return pause, dp, rm, vol


def shift(base, delta):
    n = int(base.replace('%', '').replace('+', '') or 0) + delta
    return "%+d%%" % max(-40, min(40, n))


EMPH = "\x01"   # placeholder markers, survive html.escape
EMPH_END = "\x02"


def clean(t, keep_emphasis=True):
    """Strip Fountain markup. Underline/italic/bold are STRESS marks in a
    screenplay, so by default they become SSML emphasis rather than vanishing."""
    o, c = (EMPH, EMPH_END) if keep_emphasis else ('', '')
    t = re.sub(r'\*\*\*(.+?)\*\*\*', o + r'\1' + c, t)   # bold-italic
    t = re.sub(r'\*\*(.+?)\*\*',       o + r'\1' + c, t)   # bold
    t = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', o + r'\1' + c, t)
    t = re.sub(r'_(.+?)_',             o + r'\1' + c, t)   # underline
    t = re.sub(r'\[\[.*?\]\]', '', t)                       # notes
    return re.sub(r'\s+', ' ', t.replace('\\', '')).strip()


def to_ssml_text(t):
    t = html.escape(clean(t), quote=False)
    t = t.replace(EMPH, '<emphasis level="strong">').replace(EMPH_END, '</emphasis>')
    t = re.sub(r'\s*(\u2014|--)\s*$', '<break time="120ms"/>', t)
    t = re.sub(r'\s+(\u2014|--)\s+', '<break time="220ms"/> ', t)
    t = re.sub(r'\s*(\.\.\.|…)\s*(</emphasis>)?\s*$', r'\2', t)
    t = re.sub(r'^(<emphasis[^>]*>)?\s*(\.\.\.|…)\s*', r'\1', t)
    t = t.replace('...', '<break time="350ms"/>').replace('\u2026', '<break time="350ms"/>')
    # strip the leading apostrophe on Cockney H-dropping ('ead -> ead)
    # but NEVER inside a contraction (you're, didn't, ma'am)
    return re.sub(r"(?<![A-Za-z])'([a-z])", r"\1", t)


# Production directions the narrator should never read aloud.
DROP_ACTION = re.compile(
    r'^(SLOW MOTION|NORMAL SPEED|END INTERCUT|END MONTAGE|BACK TO SCENE|'
    r'MONTAGE\b|INTERCUT\b|SERIES OF SHOTS|SMASH CUT|MATCH CUT|CUT TO|FADE |'
    r'DISSOLVE|SEEN THROUGH)', re.I)
# Labels to strip from the front of an action line, keeping what follows.
ACTION_PREFIX = re.compile(
    r'^(SUPER\s*:|TITLE\s*:|INSERT\s*[-:\u2014]|WIDE\s*:|CLOSE ON\s*:?|'
    r'[A-Z]\)\s+[A-Z][A-Z\s\-]*:|[A-Z]\)\s+)\s*')


def narration(t):
    """Return the speakable form of an action line, or None to skip it."""
    t = t.strip()
    if DROP_ACTION.match(t):
        return None
    t = ACTION_PREFIX.sub('', t, count=1).strip()
    return t or None


def is_cue(s):
    if not s: return False
    if any(s.startswith(c) for c in ['!', '.', '>', '#', '[', '\\', '*', '(']): return False
    nc = re.sub(r'\s*\(.*?\)\s*$', '', s)
    if not any(c.isalpha() for c in nc) or nc != nc.upper() or len(nc) < 2: return False
    if re.match(r'^(INT|EXT|SUPER|MONTAGE|CUT|FADE|BACK|INTERCUT|TITLE|THROUGH|END)', s, re.I): return False
    if re.match(r'^[A-Z\s]+:$', s): return False
    return True


def basename(cue):
    b = re.sub(r'\s*\(.*?\)\s*$', '', cue)
    for x in ['(V.O.)', '(O.S.)', "(CONT'D)", '[O.S]']:
        b = b.replace(x, '')
    return b.replace('\\', '').replace('[', '').replace(']', '').strip()


def parse(path):
    lines = open(path, encoding='utf-8').read().split('\n')
    out, i = [], 0
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1; continue
        # forced slug (.INT ...) or a plain one (INT. ... / EXT. ...)
        if (s.startswith('.') and not s.startswith('..')) or \
           re.match(r'^(INT|EXT|I/E|INT\./EXT|EST)[\.\s]', s, re.I):
            out.append(('SLUG', s.lstrip('.').strip(), [], None)); i += 1; continue
        if s.startswith('!'):
            out.append(('ACTION', s[1:].strip(), [], None)); i += 1; continue
        if s.startswith('>') and not s.endswith('<'):   # transition: not spoken
            i += 1; continue
        if s.startswith('>') or re.match(r'^\\?\[SUPER\\?\]', s) or s.startswith('**'):
            c = re.sub(r'[\*\\\[\]<>]', '', s).replace('SUPER:', '').strip()
            if c: out.append(('ACTION', c, [], None))
            i += 1; continue
        if is_cue(s):
            who = basename(s)
            j, body, parens = i + 1, [], []
            while j < len(lines) and lines[j].strip():
                ns = lines[j].strip()
                if ns.startswith('(') and ns.endswith(')'):
                    parens.append(ns.strip('()')); j += 1; continue
                if ns.startswith('!') or ns.startswith('>') or \
                   (ns.startswith('.') and not ns.startswith('..')):
                    break
                body.append(ns); j += 1
            if body:
                out.append(('DIA', ' '.join(body), parens, who))
            i = j; continue
        i += 1
    return out


HEAD = ('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        'xmlns:mstts="http://www.w3.org/2001/mstts" xml:lang="en-GB">')


def block(v, pitch, rate, text, after=350, pre_ms=0, volume=None,
          cut_tail=False, cut_lead=False):
    pre = '<break time="%dms"/>' % pre_ms if pre_ms else ''
    if cut_tail: pre = '<mstts:silence type="Tailing-exact" value="0ms"/>' + pre
    if cut_lead: pre = '<mstts:silence type="Leading-exact" value="0ms"/>' + pre
    vol = ' volume="%s"' % volume if volume else ''
    return ('  <voice name="%s">%s<prosody pitch="%s" rate="%s"%s>%s</prosody>'
            '<break time="%dms"/></voice>\n' % (v, pre, pitch, rate, vol, text, after))


def spoken_slug(s):
    """Say 'Interior'/'Exterior' instead of letting TTS read INT/EXT as words."""
    for pat, rep in ((r'^(?:INT\.?\s*/\s*EXT|I\s*/\s*E)\b\.?\s*', 'Interior and Exterior. '),
                     (r'^INT\b\.?\s*', 'Interior. '),
                     (r'^EXT\b\.?\s*', 'Exterior. ')):
        n = re.sub(pat, rep, s, count=1, flags=re.I)
        if n != s:
            return n
    return s

def is_cut_off(t):
    """A trailing ellipsis signals that the following dialogue cuts in."""
    return re.search(r'(\.\.\.|…)\s*$', clean(t, False)) is not None


def build(els):
    files, cur, size, used = [], [], 0, set()
    spoken = []
    prev_cut = False
    for e in els:
        if e[0] == 'SLUG':
            if not INCLUDE_SLUGS: continue
            v, p, r = NARRATOR; t = spoken_slug(e[1])
            b = block(v, p, r, to_ssml_text(t), 700, cut_lead=prev_cut)
            spoken.append(t)
        elif e[0] == 'ACTION':
            if not INCLUDE_ACTION: continue
            t = narration(e[1])
            if t is None: continue
            v, p, r = NARRATOR
            b = block(v, p, r, to_ssml_text(t), 400, cut_lead=prev_cut)
            spoken.append(t)
        else:
            used.add(e[3])
            v, bp, br = CAST.get(e[3], DEFAULT)
            pz, dp, rm, vol = paren_effect(e[2]) if USE_PARENS else (0, 0, 1.0, None)
            cut = is_cut_off(e[1])
            if prev_cut:
                pz = 0
            b = block(v, shift(bp, dp), "%.2f" % (float(br) * rm),
                      to_ssml_text(e[1]), 0 if cut else 350, pz, vol,
                      cut_tail=cut, cut_lead=prev_cut)
            spoken.append(e[1])
        was_cut = prev_cut
        prev_cut = cut if e[0] == 'DIA' else False
        # never start a new file between a trailing "..." and the line that cuts in
        if size + len(b) > MAX_CHARS and cur and not was_cut:
            files.append(''.join(cur)); cur, size = [], 0
        cur.append(b); size += len(b)
    if cur: files.append(''.join(cur))
    return files, used, spoken


if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else 'Beatrice_13.fountain'
    stem = os.path.splitext(os.path.basename(src))[0]
    els = parse(src)
    files, used, spoken = build(els)
    for n, body in enumerate(files, 1):
        open('%s_SSML_part%02d.xml' % (stem, n), 'w', encoding='utf-8').write(HEAD + '\n' + body + '</speak>')
    print('  wrote %d files: %s_SSML_part01..%02d.xml' % (len(files), stem, len(files)))
    bill = sum(len(clean(t, False)) for t in spoken)   # exactly what is sent
    npar = sum(1 for e in els if e[0] == 'DIA' and e[2]
               and any(not IGNORE_PAREN.match(p.strip()) for p in e[2]))
    print('  Billable: ~%s chars   ~$%.2f' % ('{:,}'.format(bill), bill / 1000000 * PRICE_PER_MILLION))
    print('  Parentheticals performed: %d' % npar)
    unc = sorted(w for w in used if w not in CAST)
    if unc: print('  UNCAST (default voice): %s' % ', '.join(unc))