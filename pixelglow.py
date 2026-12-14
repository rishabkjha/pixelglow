#!/usr/bin/env python3
"""pixelglow: synced lyrics in your terminal, drawn with text characters only.

  python3 pixelglow.py                      demo lyrics on a silent clock
  python3 pixelglow.py song.mp3 song.lrc    play a song with its timed lyrics
  python3 pixelglow.py song.mp3             looks for song.lrc beside it
  python3 pixelglow.py song.mp3 words.txt   plain lyrics: press Enter as each
                                            line starts, saved as words.lrc
  python3 pixelglow.py --follow             follow what is playing in your browser
                                            or any media app (Apple Music web
                                            player, etc.) and fetch its lyrics

Options: --player NAME     follow only this player (see: playerctl -l)
         --lyrics-dir DIR  your own .lrc files, named "Artist - Title.lrc"
                           (default ~/Music/lyrics)
         --no-web          never look lyrics up online

Keys: space pause   left/right seek 5s   up/down previous/next line
      + / - lyrics earlier/later   s re-time by tapping   c colours   q quit
      n / p next / previous track (follow mode)

Lyrics found online come from LRCLIB (lrclib.net) and are cached in
~/.cache/pixelglow. Audio plays through mpv or ffplay; follow mode needs
playerctl (sudo apt install mpv playerctl). Needs only the Python standard
library. Looks best in a truecolor terminal such as Ubuntu's own Terminal.
"""
import argparse, base64, datetime, json, math, os, queue, random, re, select, shutil, signal, subprocess, sys, tempfile, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request

DEMO = """[ti:Paper Lanterns]
[ar:Demo track]
[00:04.00]We folded the evening into paper lanterns
[00:08.20]Wrote our names in pencil on the side
[00:12.40]Carried them down to the edge of the harbour
[00:16.60]Where the water keeps the colour of the sky
[00:21.00]
[00:24.00]And oh, the city hums a little softer
[00:28.20]Every window leaning toward the light
[00:32.40]If you let go first, I'll follow after
[00:36.60]Two small fires drifting through the night
[00:41.00]
[00:44.00]Rise, rise
[00:46.20]Over the rooftops and the wire
[00:50.40]Rise, rise
[00:52.60]Every wish we never said gets higher
[00:57.00]
[01:00.00]Morning will come and find the paper empty
[01:04.20]Ash on the tide and salt upon the stone
[01:08.40]But somewhere out past where the gulls go quiet
[01:12.60]Two lights are still finding their way home
[01:17.00]
"""

# 3x5 pixel font, drawn with half blocks so each glyph is 3 rows tall.
FONT = {k: v.split('/') for k, v in {
    'A': '.#./#.#/###/#.#/#.#', 'B': '##./#.#/##./#.#/##.', 'C': '.##/#../#../#../.##',
    'D': '##./#.#/#.#/#.#/##.', 'E': '###/#../##./#../###', 'F': '###/#../##./#../#..',
    'G': '.##/#../#.#/#.#/.##', 'H': '#.#/#.#/###/#.#/#.#', 'I': '###/.#./.#./.#./###',
    'J': '..#/..#/..#/#.#/.#.', 'K': '#.#/#.#/##./#.#/#.#', 'L': '#../#../#../#../###',
    'M': '#.#/###/###/#.#/#.#', 'N': '##./#.#/#.#/#.#/#.#', 'O': '.#./#.#/#.#/#.#/.#.',
    'P': '##./#.#/##./#../#..', 'Q': '.#./#.#/#.#/##./.##', 'R': '##./#.#/##./#.#/#.#',
    'S': '.##/#../.#./..#/##.', 'T': '###/.#./.#./.#./.#.', 'U': '#.#/#.#/#.#/#.#/###',
    'V': '#.#/#.#/#.#/#.#/.#.', 'W': '#.#/#.#/###/###/#.#', 'X': '#.#/#.#/.#./#.#/#.#',
    'Y': '#.#/#.#/.#./.#./.#.', 'Z': '###/..#/.#./#../###',
    '0': '###/#.#/#.#/#.#/###', '1': '.#./##./.#./.#./###', '2': '##./..#/.#./#../###',
    '3': '##./..#/.#./..#/##.', '4': '#.#/#.#/###/..#/..#', '5': '###/#../##./..#/##.',
    '6': '.##/#../###/#.#/###', '7': '###/..#/.#./.#./.#.', '8': '###/#.#/###/#.#/###',
    '9': '###/#.#/###/..#/##.', '!': '#/#/#/./#', '?': '##./..#/.#./.../.#.',
    '-': '.../.../###/.../...', ':': './#/./#/.', '(': '.#/#./#./#./.#', ')': '#./.#/.#/.#/#.',
    '&': '.#./#.#/.#./#.#/.##', '"': '#.#/#.#/.../.../...',
}.items()}
FONT['.'] = ['.', '.', '.', '.', '#']
FONT[','] = ['.', '.', '.', '#', '#']
FONT["'"] = ['#', '#', '.', '.', '.']


def _grow(g):
    """The same glyph about 1.2x larger (4x6): repeat the middle column and the middle row."""
    xs = [0, 1, 1, 2] if len(g[0]) == 3 else list(range(len(g[0])))
    return [''.join(g[y][x] for x in xs) for y in (0, 1, 2, 2, 3, 4)]


FONT_L = {k: _grow(v) for k, v in FONT.items()}
FONT_T = {k: [v[0], v[1], v[2], v[2], v[3], v[4]] for k, v in FONT.items()}  # one pixel taller, same width

# ---------- Hindi in English letters (Hinglish), the way people type lyrics ----------
DV_CONS = dict(zip('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह',
                   'k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h'.split()))
DV_NUKTA = {'क': 'q', 'ख': 'kh', 'ग': 'gh', 'ज': 'z', 'ड': 'r', 'ढ': 'rh', 'फ': 'f', 'य': 'y'}
DV_PRE = {chr(0x0958 + k): c for k, c in enumerate('\u0915\u0916\u0917\u091c\u0921\u0922\u092b\u092f')}  # precomposed nukta letters
DV_VOW = dict(zip('अआइईउऊऋएऐओऔऑऍ', 'a aa i ee u oo ri e ai o au o e'.split()))
DV_MATRA = dict(zip('ािीुूृेैोौॉॅ', 'aa i ee u oo ri e ai o au o e'.split()))
LABIAL = set('पफबभम')


def hinglish_word(w):
    w = ''.join(DV_PRE.get(c, c) + ('़' if c in DV_PRE else '') for c in w)
    units = []  # [consonant, vowel, inherent?, nasal, next consonant char]
    i = 0
    while i < len(w):
        c = w[i]
        if c in DV_CONS:
            cons = DV_CONS[c]
            if i + 1 < len(w) and w[i + 1] == '़':
                cons = DV_NUKTA.get(c, cons)
                i += 1
            nxt = w[i + 1] if i + 1 < len(w) else ''
            if nxt in DV_MATRA:
                units.append([cons, DV_MATRA[nxt], False, '', c])
                i += 2
            elif nxt == '्':
                units.append([cons, '', False, '', c])
                i += 2
            else:
                units.append([cons, 'a', True, '', c])
                i += 1
        elif c in DV_VOW:
            v = DV_VOW[c]
            if units and units[-1][1] and c in 'एऐ':
                v = 'y' + v  # खिलाए -> khilaaye
            units.append(['', v, False, '', ''])
            i += 1
        elif c in 'ंँ' and units:
            units[-1][3] = 'n'
            i += 1
        elif c == 'ः' and units:
            units[-1][3] += 'h'
            i += 1
        else:
            i += 1
    n = len(units)
    if n > 1 and units[-1][2] and units[-1][0] and units[-2][1]:
        units[-1][1] = ''  # drop the final 'a': हम -> ham
    for k in range(n - 2, 0, -1):  # V C a C V -> drop the middle 'a': समझना -> samajhna
        if (units[k][2] and units[k][1] and not units[k][3] and units[k - 1][1]
                and units[k + 1][0] and units[k + 1][1]):
            units[k][1] = ''
    out = ''
    for k, (cons, v, _, nas, ch) in enumerate(units):
        if k == n - 1:  # नंगा -> nanga, भी -> bhi, तू -> tu
            v = {'aa': 'a' if n > 1 else 'aa', 'ee': 'i', 'oo': 'u'}.get(v, v)
        if nas.startswith('n') and k + 1 < n and units[k + 1][4] in LABIAL:
            nas = 'm' + nas[1:]
        out += cons + v + nas
    return out


def hinglish(text):
    """Devanagari words to casual Hinglish; everything else is left as it is."""
    if not re.search('[\u0900-\u097f]', text):
        return text
    text = text.replace('।', '.').replace('॥', '.')
    return re.sub('[\u0900-\u097f]+', lambda m: hinglish_word(m[0]), text).lower()

THEMES = [  # name, base colour, four drifting colour blobs
    ('dusk', (40, 24, 62), [(255, 120, 90), (140, 60, 210), (40, 140, 210), (250, 190, 110)]),
    ('ocean', (8, 30, 52), [(0, 180, 200), (40, 90, 230), (120, 220, 200), (20, 60, 150)]),
    ('ember', (44, 12, 14), [(255, 96, 40), (220, 40, 90), (255, 176, 60), (130, 20, 70)]),
    ('orchid', (36, 14, 44), [(240, 80, 200), (120, 80, 255), (255, 150, 200), (80, 40, 170)]),
    ('night', (16, 16, 24), [(96, 96, 130), (60, 60, 90), (150, 150, 180), (40, 40, 64)]),
]
TRUECOLOR = (os.environ.get('COLORTERM', '').lower() in ('truecolor', '24bit') or 'direct' in os.environ.get('TERM', '')
             or 'WT_SESSION' in os.environ)  # Windows Terminal
AUDIO_EXT = ('.mp3', '.flac', '.ogg', '.opus', '.wav', '.m4a', '.aac', '.wma', '.webm')


# ---------- lyrics ----------
def parse(text):
    meta, out, timed = {}, [], False
    for raw in text.splitlines():
        tag = re.match(r'^\s*\[(ti|ar|al|offset|by|length):([^\]]*)\]\s*$', raw, re.I)
        if tag:
            meta[tag[1].lower()] = tag[2].strip()
            continue
        stamps = re.findall(r'\[(\d+):(\d+(?:[.:]\d+)?)\]', raw)
        words = re.sub(r'\s+', ' ', re.sub(r'<\d+:\d+(?:[.:]\d+)?>', '', re.sub(r'\[[^\]]*\]', '', raw))).strip()
        if stamps:
            timed = True
            out += [[int(m) * 60 + float(s.replace(':', '.')), words] for m, s in stamps]
        elif words:
            out.append([math.inf, words])
    if not timed:
        return meta, out, False
    out = sorted((l for l in out if math.isfinite(l[0])), key=lambda l: l[0])
    try:
        o = float(meta.get('offset', 0)) / 1000
        for l in out:
            l[0] = max(0.0, l[0] - o)
    except ValueError:
        pass
    return meta, tidy(out), True


def tidy(lines):
    r = []
    for l in lines:
        if not l[1] and r and not r[-1][1]:
            continue
        r.append(l)
    while r and not r[-1][1]:
        r.pop()
    if r and r[0][0] > 3 and r[0][1]:
        r.insert(0, [0.0, ''])
    return r


def to_lrc(meta, lines):
    def ts(s):
        return f'{int(s // 60):02d}:{s % 60:05.2f}'
    head = [f'[{k}:{meta[k]}]' for k in ('ti', 'ar') if meta.get(k)]
    return '\n'.join(head + [f'[{ts(t)}]{w}' for i, (t, w) in enumerate(lines)
                             if math.isfinite(t) and not (i == 0 and not w and t == 0)]) + '\n'


# ---------- finding lyrics ----------
LRCLIB = os.environ.get('PIXELGLOW_API', 'https://lrclib.net/api')
CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME') or (os.environ.get('LOCALAPPDATA') if os.name == 'nt' else None)
                     or os.path.expanduser('~/Library/Caches' if sys.platform == 'darwin' else '~/.cache'), 'pixelglow')


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]+', '_', s).strip()[:150]


def clean_title(t):
    t = re.sub(r'\s*[\(\[](feat\.?|ft\.?|with|from)\b[^\)\]]*[\)\]]', '', t, flags=re.I)
    t = re.sub(r'\s*-\s*(\d{4}\s+)?(remaster(ed)?|single|radio edit|live)\b.*$', '', t, flags=re.I)
    return t.strip()


def local_lyrics(dirs, title, artist):
    want = {f'{artist} - {title}'.lower(), title.lower(), f'{artist} - {clean_title(title)}'.lower(),
            clean_title(title).lower()}
    for d in dirs:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            base, ext = os.path.splitext(n)
            if ext.lower() in ('.lrc', '.txt') and base.lower() in want:
                with open(os.path.join(d, n), encoding='utf-8', errors='replace') as f:
                    return f.read(), n
    return None


def lrclib(path, params):
    url = f'{LRCLIB}/{path}?' + urllib.parse.urlencode({k: v for k, v in params.items() if v})
    req = urllib.request.Request(url, headers={'User-Agent': 'pixelglow/1.1 (terminal lyrics player)'})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def web_lyrics(title, artist, album, length):
    """Ask LRCLIB for the version whose length matches the song (the same song is often
    listed as an album cut and a longer video cut, whose timings differ by many seconds).
    Returns (lrc text, note, matched duration) or None. Raises on network trouble."""
    dur = float(length) if length else None
    cands = []
    if dur:
        try:
            hit = lrclib('get', {'track_name': title, 'artist_name': artist, 'album_name': album,
                                 'duration': int(round(dur))})
        except urllib.error.HTTPError:
            hit = None
        if hit:
            cands.append(hit)
    for t in dict.fromkeys([title, clean_title(title)]):
        found = lrclib('search', {'track_name': t, 'artist_name': artist}) or []
        cands += found
        if found:
            break
    cands = [h for h in cands if h.get('syncedLyrics') or h.get('plainLyrics') or h.get('instrumental')]
    if any(h.get('syncedLyrics') or h.get('plainLyrics') for h in cands):  # some version has words:
        cands = [h for h in cands if h.get('syncedLyrics') or h.get('plainLyrics')]  # ignore 'instrumental'
    if not cands:
        return None
    lens = [round(h['duration']) for h in cands if h.get('duration') and h.get('syncedLyrics')]
    common = float(max(set(lens), key=lambda n: sum(abs(m - n) <= 2 for m in lens))) if lens else None

    def off(h):
        return abs((h.get('duration') or 0) - dur) if dur else 0

    # no length from the player, or one no version has (browsers sometimes report the previous
    # song's): the length most versions share is usually the album cut
    guessed = not dur or min(off(h) for h in cands) > 8
    if guessed:
        dur = common

    hit = min(cands, key=lambda h: (off(h) > 3, not h.get('syncedLyrics'), off(h)))
    if hit.get('instrumental') and not hit.get('syncedLyrics'):
        return '', 'instrumental', hit.get('duration')
    text = hit.get('syncedLyrics') or hit.get('plainLyrics') or ''
    note = 'lrclib.net'
    if dur and off(hit) > 3 and not guessed:
        note += f' (no version of the same length; timing may be off by ~{off(hit):.0f}s)'
    elif guessed and length:
        note += ' (no version of the same length; using the usual one)'
    return text, note, hit.get('duration')


NETEASE = 'https://music.163.com/api'
CREDIT = re.compile(r'^\[[^\]]*\]\s*(作词|作曲|编曲|制作人|混音|母带|录音|和声|吉他|贝斯|鼓|弦乐|监制|出品|'
                    r'lyricist|composer|producer|arranger|mixing|mastering|written by|produced by)\b.*[:：]', re.I)


def netease(path, params):
    url = f'{NETEASE}/{path}?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64)',
                                               'Referer': 'https://music.163.com/'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def netease_lyrics(title, artist, length):
    """Second source (NetEase Cloud Music): has many songs LRCLIB lacks, live versions included.
    Returns (lrc text, note, duration) or None."""
    def norm(s):
        return re.sub(r'[^\w]+', ' ', fold(s)).strip()
    want_a = norm(artist.split(',')[0].split('&')[0]) if artist else ''
    found = []
    for t in dict.fromkeys([title, clean_title(title)]):
        res = netease('search/get', {'s': f'{t} {artist}'.strip(), 'type': 1, 'limit': 15})
        songs = (res.get('result') or {}).get('songs') or []
        found = [s for s in songs
                 if norm(s.get('name', '')).startswith(norm(clean_title(t)))
                 and (not want_a or any(want_a in norm(a.get('name', '')) or norm(a.get('name', '')) in want_a
                                        for a in s.get('artists') or []))]
        if found:
            break
    if not found:
        return None
    if length:
        found.sort(key=lambda s: abs((s.get('duration') or 0) / 1000 - length))
    for s in found[:4]:
        lrc = ((netease('song/lyric', {'id': s['id'], 'lv': 1}) or {}).get('lrc') or {}).get('lyric') or ''
        lines = [l for l in lrc.splitlines() if not CREDIT.match(l)]
        if sum(bool(re.match(r'^\[\d+:\d+', l)) for l in lines) >= 4:
            d = (s.get('duration') or 0) / 1000
            note = 'NetEase Music'
            if length and abs(d - length) > 3:
                note += f' (closest version is {abs(d - length):.0f}s different; timing may be off)'
            return '\n'.join(lines), note, d
    return None


def cache_ok(text, length):
    """A cached file is only trusted if it was saved for a song of this length."""
    m = re.search(r'^\[length:([\d.]+)\]', text, re.M)
    if not length:
        return True
    return bool(m) and abs(float(m[1]) - length) <= 3


def find_lyrics(title, artist, album, length, dirs, web=True):
    """Your folders, then the cache, then the web. Returns (text, source) or (None, reason)."""
    got = local_lyrics(dirs, title, artist)
    if got:
        return got[0], 'saved file ' + got[1]
    got = local_lyrics([CACHE], title, artist)
    if got and cache_ok(got[0], length):
        return got[0], 'cache'
    if not web:
        return None, 'no local .lrc file'
    errors = []
    try:
        got = web_lyrics(title, artist, album, length)
    except Exception as e:  # offline, timeout, blocked
        got = None
        errors.append(f'lrclib.net unreachable ({type(e).__name__})')
    # ask the second source when LRCLIB has nothing, only untimed words, or no version of this length
    if (not got or not got[0] or not re.search(r'^\[\d+:\d+', got[0], re.M)
            or 'same length' in got[1]):  # nothing, instrumental, untimed, or no version of this length
        try:
            alt = netease_lyrics(title, artist, length)
        except Exception as e:
            alt = None
            errors.append(f'NetEase unreachable ({type(e).__name__})')
        if alt and (not got or 'timing may be off' not in alt[1] or not got[0]):
            got = alt
    if not got:
        return None, '; '.join(errors) or 'not found on lrclib.net or NetEase'
    text, src, d = got
    if text:
        try:
            os.makedirs(CACHE, exist_ok=True)
            with open(os.path.join(CACHE, safe_name(f'{artist} - {title}') + '.lrc'), 'w', encoding='utf-8') as f:
                f.write(f'[ti:{title}]\n[ar:{artist}]\n' + (f'[length:{d or length}]\n' if (d or length) else '') + text)
        except OSError:
            pass
    return text, src


# ---------- album colours ----------
def art_pixels(src):
    """A 32x32 RGB sample of the cover art: a file:// or http(s) URL, an image, or an audio file."""
    if not src:
        return None
    data, path = None, src
    try:
        if src.startswith('file://'):
            path = urllib.parse.unquote(src[7:].split('#')[0])
        elif src.startswith(('http://', 'https://')):
            req = urllib.request.Request(src, headers={'User-Agent': 'pixelglow/1.2'})
            with urllib.request.urlopen(req, timeout=10) as r:
                data, path = r.read(), None
    except Exception:
        return None
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(data) if data else path).convert('RGB').resize((32, 32))
        return list(im.getdata())
    except Exception:
        pass
    if shutil.which('ffmpeg'):
        try:
            r = subprocess.run(['ffmpeg', '-v', 'quiet', '-i', path or 'pipe:0', '-frames:v', '1', '-vf', 'scale=32:32',
                                '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'],
                               input=data, capture_output=True, timeout=10)
            b = r.stdout
            return [tuple(b[i:i + 3]) for i in range(0, len(b) - 2, 3)] or None
        except Exception:
            return None
    return None


def album_palette(px):
    """Turn cover pixels into (base colour, four blob colours) for the backdrop."""
    import colorsys
    if not px or len(px) < 16:
        return None
    rnd = random.Random(1)
    cents = [tuple(map(float, c)) for c in rnd.sample(px, 6)]
    groups = []
    for _ in range(10):
        groups = [[] for _ in cents]
        for p in px:
            k = min(range(len(cents)), key=lambda j: sum((p[n] - cents[j][n]) ** 2 for n in range(3)))
            groups[k].append(p)
        cents = [tuple(sum(p[n] for p in g) / len(g) for n in range(3)) if g else c for g, c in zip(groups, cents)]
    clusters = [(len(g), c) for g, c in zip(groups, cents) if g]

    def hsv(c):
        return colorsys.rgb_to_hsv(*(v / 255 for v in c))

    def weight(kc):
        h, s, v = hsv(kc[1])
        return kc[0] * (0.2 + s) * (0.25 + min(v, 0.8))

    def glow(c):
        h, s, v = hsv(c)
        r, g, b = colorsys.hsv_to_rgb(h, min(1.0, s * 1.3 + 0.08), max(v, 0.78))
        return (r * 255, g * 255, b * 255)

    # pick strong colours that also differ from each other, so the glows are not all one shade
    left = sorted(clusters, key=weight, reverse=True)
    chosen = [left.pop(0)]
    while left and len(chosen) < 4:
        def spread(kc):
            return min(sum((kc[1][n] - c[1][n]) ** 2 for n in range(3)) ** 0.5 for c in chosen) / 255
        best = max(left, key=lambda kc: weight(kc) * (0.15 + spread(kc)))
        left.remove(best)
        chosen.append(best)
    blobs = [glow(c) for _, c in chosen]
    while len(blobs) < 4:
        blobs.append(blobs[len(blobs) % max(1, len(blobs))])
    h, s, v = hsv(max(clusters, key=lambda kc: kc[0])[1])
    r, g, b = colorsys.hsv_to_rgb(h, min(1.0, s * 1.1), 0.22)
    return (r * 255, g * 255, b * 255), blobs


# ---------- audio ----------
def probe(path):
    try:
        r = subprocess.run(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                           capture_output=True, text=True, timeout=5)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


class Clock:
    """Keeps song time. With an audio file it (re)starts a player at the right spot."""

    def __init__(self, path):
        self.path, self.proc, self.pos, self.t0, self.playing = path, None, 0.0, 0.0, False
        self.cmd = None
        if path:
            for name in ('mpv', 'ffplay', 'cvlc'):
                if shutil.which(name):
                    self.cmd = name
                    break
        self.length = probe(path) if path and shutil.which('ffprobe') else 0.0

    def now(self):
        return self.pos + (time.monotonic() - self.t0 if self.playing else 0.0)

    def _spawn(self):
        self._kill()
        if not self.cmd:
            return
        p, s = self.path, f'{self.pos:.2f}'
        argv = {'mpv': ['mpv', '--no-video', '--no-terminal', '--really-quiet', f'--start={s}', p],
                'ffplay': ['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet', '-ss', s, p],
                'cvlc': ['cvlc', '--play-and-exit', '--quiet', f'--start-time={s}', p]}[self.cmd]
        self.spawned = time.monotonic()
        self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, start_new_session=True)

    def _kill(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(1)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def play(self):
        if not self.playing:
            self.t0, self.playing = time.monotonic(), True
            self._spawn()

    def pause(self):
        if self.playing:
            self.pos, self.playing = self.now(), False
            self._kill()

    def seek(self, s, end):
        self.pos = max(0.0, min(s, end)) if end else max(0.0, s)
        self.t0 = time.monotonic()
        if self.playing:
            self._spawn()

    def ended(self):
        return self.playing and self.proc is not None and self.proc.poll() is not None


# ---------- following other players (Linux, Windows, macOS) ----------
def tidy_track(title, artist):
    """Clean up what browsers report for YouTube and similar sites:
    "Artist - Song (Official Video)" by "ArtistVEVO" -> ("Song", "Artist")."""
    a = re.sub(r'\s*-\s*Topic$', '', artist or '').strip()
    a = re.sub(r'(?i)\s*(vevo|official)$', '', a).strip()
    t = re.sub(r'(?i)\s*[\(\[](official[^\)\]]*|[^\)\]]*\blyrics?\b[^\)\]]*|audio|video|visuali[sz]er|hd|hq|4k|explicit|m/?v)[\)\]]',
               '', title or '')
    t = re.sub(r'\s+\|\s+.*$', '', t).strip()  # "Song | Album | Label"
    t = re.sub(r'(?i)\s+(ft|feat)\.?\s.*$', '', t).strip()  # "Song ft. Someone"
    if ' - ' in t:
        left, right = (x.strip() for x in t.split(' - ', 1))
        al, ll = (re.sub(r'\W+', '', x.lower()) for x in (a, left))  # "TheNeighbourhood" ~ "The Neighbourhood"
        if not a or (al and ll and (al in ll or ll in al)):
            a, t = left, right
    return t or title, a


def _bundle_name(app_id):
    """'Spotify.exe' / 'com.spotify.client' / 'MSEdge' / 'chromium.instance42' -> a short player name."""
    s = (app_id or '').split('!')[0].lower()
    for k in ('spotify', 'chrome', 'edge', 'firefox', 'brave', 'opera', 'vivaldi', 'arc', 'safari',
              'amazon', 'music', 'youtube', 'tidal', 'deezer', 'vlc'):
        if k in s:
            return k
    return re.split(r'[.\s]', s.replace('com.', ''))[0] or 'player'


class PlayerctlSource:
    """Linux: any MPRIS player (Spotify app, browsers playing YouTube, YouTube Music, Amazon Music,
    Apple Music web, Rhythmbox, VLC...) through playerctl."""
    FMT = ('{{playerName}}\t{{status}}\t{{position}}\t{{mpris:length}}\t{{xesam:title}}\t{{xesam:artist}}'
           '\t{{xesam:album}}\t{{mpris:artUrl}}\t{{playerInstance}}')

    def __init__(self):
        if not shutil.which('playerctl'):
            raise RuntimeError('follow mode needs playerctl. Install it: sudo apt install playerctl')
        self.cur = None

    def snapshot(self, want):
        r = subprocess.run(['playerctl', '-a', 'metadata', '--format', self.FMT],
                           capture_output=True, text=True, timeout=2)
        rows = [(l.split('\t') + [''] * 9)[:9] for l in r.stdout.splitlines() if l.strip()]
        rows = [f for f in rows if f[4] and (not want or want in f[0].lower() or want in f[8].lower())]
        if not rows:
            return None
        # stay with the current player while it plays; otherwise take whichever is playing
        rank = lambda f: 0 if 'spotify' in f[0].lower() else 1  # several playing: Spotify, then browsers
        pick = (next((f for f in rows if f[8] == self.cur and f[1] == 'Playing'), None)
                or min((f for f in rows if f[1] == 'Playing'), key=rank, default=None)
                or next((f for f in rows if f[8] == self.cur), None) or rows[0])
        name, st, pos, ln, title, artist, album, art, inst = pick
        self.cur = inst

        def num(x):
            try:
                return int(float(x)) / 1e6
            except ValueError:
                return None
        return dict(playing=st == 'Playing', pos=num(pos), length=num(ln) or 0.0, title=title,
                    artist=artist, album=album, art=art, name=name)

    def control(self, cmd, *a):
        if self.cur:
            args = {'position': ['position', f'{a[0]:.2f}'] if a else []}.get(cmd, [cmd])
            subprocess.run(['playerctl', '-p', self.cur] + args, capture_output=True, timeout=3)


class WindowsSource:
    """Windows 10/11: the system media controls (what the volume flyout shows), which cover the
    Spotify app, Amazon Music, Apple Music, and Chrome / Edge / Firefox playing YouTube and others."""

    def __init__(self):
        try:
            from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
            self.streams = 'winrt.windows.storage.streams'
        except ImportError:
            try:
                from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
                self.streams = 'winsdk.windows.storage.streams'
            except ImportError:
                raise RuntimeError('follow mode on Windows needs: pip install winrt-runtime winrt-Windows.Media.Control '
                                   'winrt-Windows.Foundation winrt-Windows.Foundation.Collections '
                                   'winrt-Windows.Storage.Streams')
        import asyncio
        self.M, self.loop = M, asyncio.new_event_loop()
        self.mgr = self.sess = self.cur = None
        self.art_key, self.art = None, ''

    @staticmethod
    def _secs(v):
        if v is None:
            return 0.0
        if hasattr(v, 'total_seconds'):
            return v.total_seconds()
        return getattr(v, 'duration', v) / 1e7  # 100 ns ticks

    async def _snap(self, want):
        if self.mgr is None:
            self.mgr = await self.M.request_async()
        ss = [x for x in self.mgr.get_sessions() if not want or want in x.source_app_user_model_id.lower()]

        def playing(x):
            return int(x.get_playback_info().playback_status) == 4  # PLAYING
        pick = (next((x for x in ss if x.source_app_user_model_id == self.cur and playing(x)), None)
                or next((x for x in ss if playing(x)), None)
                or next((x for x in ss if x.source_app_user_model_id == self.cur), None) or (ss[0] if ss else None))
        self.sess = pick
        if not pick:
            return None
        self.cur = pick.source_app_user_model_id
        props = await pick.try_get_media_properties_async()
        tl = pick.get_timeline_properties()
        pos = self._secs(tl.position)
        length = self._secs(tl.end_time) - self._secs(tl.start_time)
        on = playing(pick)
        try:  # the position is as of the last update: move it on to now
            if on and tl.last_updated_time:
                pos += (datetime.datetime.now(datetime.timezone.utc) - tl.last_updated_time).total_seconds()
        except Exception:
            pass
        key = (props.title, props.artist)
        if props.thumbnail and key != self.art_key:
            self.art_key, self.art = key, ''
            try:
                import importlib
                st = importlib.import_module(self.streams)
                stream = await props.thumbnail.open_read_async()
                buf = st.Buffer(stream.size)
                await stream.read_async(buf, buf.capacity, st.InputStreamOptions.READ_AHEAD)
                path = os.path.join(tempfile.gettempdir(), 'pixelglow-cover.img')
                with open(path, 'wb') as f:
                    f.write(bytes(memoryview(buf)))
                self.art = 'file://' + path + '#' + str(abs(hash(key)))
            except Exception:
                self.art = ''
        return dict(playing=on, pos=pos, length=length, title=props.title, artist=props.artist,
                    album=props.album_title, art=self.art, name=_bundle_name(self.cur))

    def snapshot(self, want):
        return self.loop.run_until_complete(self._snap(want))

    async def _ctl(self, cmd, *a):
        x = self.sess
        if not x:
            return
        if cmd == 'position':
            await x.try_change_playback_position_async(int(a[0] * 1e7))
        else:
            name = {'play': 'try_play_async', 'pause': 'try_pause_async', 'next': 'try_skip_next_async',
                    'previous': 'try_skip_previous_async'}[cmd]
            await getattr(x, name)()

    def control(self, cmd, *a):
        self.loop.run_until_complete(self._ctl(cmd, *a))


class MacSource:
    """macOS: `media-control` (brew install media-control) sees every app and browser;
    without it, AppleScript covers the Spotify and Apple Music apps."""
    SCRIPT = """set out to ""
if application "Spotify" is running then
  tell application "Spotify"
    if player state is not stopped then set out to out & "Spotify" & tab & (player state as string) & tab & (player position as string) & tab & ((duration of current track) / 1000 as string) & tab & name of current track & tab & artist of current track & tab & album of current track & tab & artwork url of current track & linefeed
  end tell
end if
if application "Music" is running then
  tell application "Music"
    if player state is not stopped then set out to out & "Music" & tab & (player state as string) & tab & (player position as string) & tab & (duration of current track as string) & tab & name of current track & tab & artist of current track & tab & album of current track & tab & "" & linefeed
  end tell
end if
return out"""

    def __init__(self):
        self.mc = shutil.which('media-control')
        if not self.mc and not shutil.which('osascript'):
            raise RuntimeError('follow mode on macOS needs: brew install media-control')
        self.cur, self.art_key, self.art, self.via = None, None, '', None

    def _media_control(self, want):
        r = subprocess.run([self.mc, 'get'], capture_output=True, text=True, timeout=3)
        d = json.loads(r.stdout or 'null')
        if not d or not d.get('title'):
            return None
        bid = d.get('bundleIdentifier') or d.get('parentApplicationBundleIdentifier') or ''
        if want and want not in bid.lower():
            return None
        on = bool(d.get('playing'))
        pos = d.get('elapsedTimeNow', d.get('elapsedTime')) or 0.0
        try:
            if on and 'elapsedTimeNow' not in d and d.get('timestamp'):
                ts = datetime.datetime.fromisoformat(str(d['timestamp']).replace('Z', '+00:00'))
                pos += (datetime.datetime.now(datetime.timezone.utc) - ts).total_seconds()
        except (ValueError, TypeError):
            pass
        key = (d.get('title'), d.get('artist'))
        if d.get('artworkData') and key != self.art_key:
            self.art_key = key
            try:
                path = os.path.join(tempfile.gettempdir(), 'pixelglow-cover.img')
                with open(path, 'wb') as f:
                    f.write(base64.b64decode(d['artworkData']))
                self.art = 'file://' + path + '#' + str(abs(hash(key)))
            except (ValueError, OSError):
                self.art = ''
        return dict(playing=on, pos=float(pos), length=float(d.get('duration') or 0), title=d.get('title', ''),
                    artist=d.get('artist', ''), album=d.get('album', ''), art=self.art, name=_bundle_name(bid))

    def _applescript(self, want):
        r = subprocess.run(['osascript', '-e', self.SCRIPT], capture_output=True, text=True, timeout=3)
        rows = [(l.split('\t') + [''] * 8)[:8] for l in r.stdout.splitlines() if l.strip()]
        rows = [f for f in rows if not want or want in f[0].lower()]
        if not rows:
            return None
        pick = next((f for f in rows if f[1] == 'playing'), rows[0])
        self.cur = pick[0]

        def num(x):
            try:
                return float(x.replace(',', '.'))
            except ValueError:
                return 0.0
        return dict(playing=pick[1] == 'playing', pos=num(pick[2]), length=num(pick[3]), title=pick[4],
                    artist=pick[5], album=pick[6], art=pick[7], name=pick[0].lower())

    def snapshot(self, want):
        if self.mc:
            self.via = 'mc'
            return self._media_control(want)
        self.via = 'as'
        return self._applescript(want)

    def control(self, cmd, *a):
        if self.via == 'mc':
            args = {'play': ['play'], 'pause': ['pause'], 'next': ['next-track'], 'previous': ['previous-track'],
                    'position': ['seek', f'{a[0]:.2f}'] if a else []}[cmd]
            subprocess.run([self.mc] + args, capture_output=True, timeout=3)
        elif self.cur:
            verb = {'play': 'play', 'pause': 'pause', 'next': 'next track', 'previous': 'previous track',
                    'position': f'set player position to {a[0]:.2f}' if a else ''}[cmd]
            subprocess.run(['osascript', '-e', f'tell application "{self.cur}" to {verb}'], capture_output=True, timeout=3)


TERMUX = bool(os.environ.get('TERMUX_VERSION')) or 'com.termux' in os.environ.get('PREFIX', '')
MUSIC_APPS = ('com.spotify.music', 'com.google.android.apps.youtube.music', 'com.google.android.youtube',
              'app.revanced.android.apps.youtube.music', 'com.amazon.mp3', 'com.apple.android.music',
              'com.jio.media.jiobeats', 'com.gaana', 'com.wynk.music', 'deezer.android.app', 'com.aspiro.tidal',
              'com.soundcloud.android', 'org.schabi.newpipe', 'com.maxrave.simpmusic', 'it.vfsfitvnm.vimusic')


class AndroidSource:
    """Android, in Termux. Exact: the system's media sessions (`dumpsys media_session`), which need
    shell rights through Shizuku's `rish`, root, or Termux's own wireless-debugging ADB connection.
    Basic: the media notification via Termux:API (title and artist; timing estimated)."""
    STATE = re.compile(r'state=PlaybackState \{state=(\d+), position=(-?\d+),.*?speed=([\d.]+), updated=(\d+)')

    def __init__(self):
        self.run, self.cur, self.mode = None, None, None
        tries = [(['rish', '-c'], 'rish'), (['su', '-c'], 'su')]
        for pre, tool in tries:
            if shutil.which(tool) and self._ok(pre + ['dumpsys media_session']):
                self.run, self.mode = pre, 'shell'
                break
        if not self.run and shutil.which('adb'):
            r = subprocess.run(['adb', 'get-state'], capture_output=True, text=True, timeout=5)
            if r.stdout.strip() == 'device':
                self.run, self.mode = ['adb', 'shell'], 'shell'
        if not self.run:
            if not shutil.which('termux-notification-list'):
                raise RuntimeError('on Android, follow mode needs Termux:API (pkg install termux-api, plus the '
                                   'Termux:API app with Notification access), or Shizuku\'s rish for exact timing')
            self.mode = 'notify'
            self.last, self.last_at, self.track_at = None, 0.0, 0.0

    def _ok(self, cmd):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
            return r.returncode == 0 and 'Sessions Stack' in r.stdout
        except (OSError, subprocess.TimeoutExpired):
            return False

    @staticmethod
    def parse_sessions(text):
        """dumpsys media_session -> [{package, state, pos (s), speed, updated (ms), title, artist, album}]"""
        out, cur = [], None
        for line in text.splitlines():
            m = re.match(r'^\s+package=(\S+)', line)
            if m:
                cur = {'package': m[1], 'state': 0, 'title': '', 'artist': '', 'album': ''}
                out.append(cur)
                continue
            if cur is None:
                continue
            m = AndroidSource.STATE.search(line)
            if m:
                cur.update(state=int(m[1]), pos=int(m[2]) / 1000, speed=float(m[3]), updated=int(m[4]))
            m = re.search(r'metadata:.*?description=(.*)$', line)
            if m and m[1].strip() not in ('null', ''):
                parts = m[1].split(', ')
                cur['title'] = parts[0]
                cur['artist'] = parts[1] if len(parts) > 1 and parts[1] != 'null' else ''
                cur['album'] = ', '.join(parts[2:]) if len(parts) > 2 and parts[2] != 'null' else ''
        return out

    @staticmethod
    def boot_ms():
        try:
            return time.clock_gettime(time.CLOCK_BOOTTIME) * 1000  # the clock 'updated' is measured on
        except (AttributeError, OSError):
            with open('/proc/uptime') as f:
                return float(f.read().split()[0]) * 1000

    def snapshot(self, want):
        if self.mode == 'notify':
            return self._notify(want)
        r = subprocess.run(self.run + ['dumpsys media_session'], capture_output=True, text=True, timeout=4)
        ss = [x for x in self.parse_sessions(r.stdout) if x['title'] and (not want or want in x['package'])]
        if not ss:
            return None
        music = lambda x: 0 if x['package'] in MUSIC_APPS else 1
        pick = (next((x for x in ss if x['package'] == self.cur and x['state'] == 3), None)
                or min((x for x in ss if x['state'] == 3), key=music, default=None)
                or next((x for x in ss if x['package'] == self.cur), None) or min(ss, key=music))
        self.cur = pick['package']
        on = pick['state'] == 3
        pos = pick.get('pos', 0.0)
        if on and pick.get('updated'):
            pos += (self.boot_ms() - pick['updated']) / 1000 * pick.get('speed', 1.0)
        return dict(playing=on, pos=pos, length=0.0, title=pick['title'], artist=pick['artist'],
                    album=pick['album'], art='', name=pick['package'].split('.')[-1])

    def _notify(self, want):
        now = time.monotonic()
        if now - self.last_at < 1.0:  # termux-notification-list is slow: ask once a second
            f = self.last
        else:
            self.last_at = now
            r = subprocess.run(['termux-notification-list'], capture_output=True, text=True, timeout=6)
            try:
                ns = json.loads(r.stdout or '[]')
            except ValueError:
                ns = []
            ns = [n for n in ns if n.get('packageName') in MUSIC_APPS or (want and want in n.get('packageName', ''))]
            ns = [n for n in ns if n.get('title') and (not want or want in n.get('packageName', ''))]
            f = None
            if ns:
                n = ns[0]
                key = (n.get('title'), n.get('content', ''))
                if not self.last or (self.last['title'], self.last['artist']) != key:
                    self.track_at = now  # a new song: assume it just started
                f = dict(playing=True, title=key[0], artist=key[1], album='', art='',
                         name=n['packageName'].split('.')[-1], length=0.0)
            self.last = f
        if not f:
            return None
        return dict(f, pos=now - self.track_at, approx=True)

    def control(self, cmd, *a):
        if self.mode != 'shell':
            return
        key = {'play': 'play', 'pause': 'pause', 'next': 'next', 'previous': 'previous'}.get(cmd)
        if key:
            subprocess.run(self.run + [f'cmd media_session dispatch {key}'], capture_output=True, timeout=4)


def media_source():
    if TERMUX:
        return AndroidSource()
    if os.name == 'nt':
        return WindowsSource()
    if sys.platform == 'darwin':
        return MacSource()
    return PlayerctlSource()


class Follow:
    """Follows what another app is playing: the Spotify app, YouTube / YouTube Music / Amazon Music /
    Apple Music in a browser, or their desktop apps, on Linux, Windows and macOS."""

    def __init__(self, player, source=None):
        self.want = (player or '').lower()
        self.src = source or media_source()
        self.pos, self.t0, self.playing, self.length = 0.0, time.monotonic(), False, 0.0
        self.track, self.name, self.alive, self.cmd, self.proc = None, '', False, 'follow', None
        self.art, self.approx = '', False
        self.stop = False
        self.todo = queue.Queue()  # play / pause / seek requests, run on the follow thread
        threading.Thread(target=self._loop, daemon=True).start()

    def now(self):
        return self.pos + (time.monotonic() - self.t0 if self.playing else 0.0)

    def _loop(self):
        while not self.stop:
            while not self.todo.empty():
                try:
                    self.src.control(*self.todo.get_nowait())
                except Exception:
                    pass
            try:
                f = self.src.snapshot(self.want)
            except Exception:
                f = None
            if not f or not f.get('title'):
                self.alive, self.playing = False, False
            else:
                self.alive = True
                title, artist = tidy_track(f['title'], f.get('artist', ''))
                pos = f['pos'] if f.get('pos') is not None else self.now()
                playing = bool(f['playing'])
                track = (title, artist, f.get('album') or '')
                off = pos - self.now()
                if track != self.track or playing != self.playing or abs(off) > 0.35:
                    self.pos, self.t0 = pos, time.monotonic()  # a real jump: follow it at once
                elif abs(off) > 0.04:  # small drift: ease it in instead of jumping
                    self.pos, self.t0 = self.now() + off * 0.5, time.monotonic()
                self.playing, self.name, self.art = playing, f.get('name', ''), f.get('art') or ''
                self.approx = bool(f.get('approx'))
                ln = f.get('length') or 0.0
                self.length = ln if 0 < ln < 6 * 3600 else 0.0  # browsers report a huge number while loading
                self.track = track
            time.sleep(0.4)

    def _run(self, *a):
        self.todo.put(a)

    def play(self):
        self._run('play')
        self.pos, self.t0, self.playing = self.now(), time.monotonic(), True

    def pause(self):
        self._run('pause')
        self.pos, self.playing = self.now(), False

    def seek(self, s, end):
        s = max(0.0, min(s, end) if end else s)
        self._run('position', s)
        self.pos, self.t0 = s, time.monotonic()

    def ended(self):
        return False


# ---------- drawing helpers ----------
def fold(s):
    s = s.translate(str.maketrans('‘’´`“”–—…', "''''\"\"--.")).replace('...', '.')
    return ''.join(c for c in unicodedata.normalize('NFKD', s.upper()) if not unicodedata.combining(c))


def word_spans(text):
    """Return words and where each one starts in the line's progress, weighted by length."""
    ws = text.split()
    tot = sum(len(w) + 1 for w in ws) or 1
    at, c = [], 0
    for w in ws:
        at.append(c / tot)
        c += len(w) + 1
    return ws, at


def wrap_words(ws, width, size):
    """Greedy wrap. size(word) is its width; returns rows of word indexes or None."""
    rows, cur, used = [], [], 0
    for i, w in enumerate(ws):
        n = size(w)
        if n > width:
            return None
        gap = size(' ') if cur else 0
        if cur and used + gap + n > width:
            rows.append(cur)
            cur, used, gap = [], 0, 0
        cur.append(i)
        used += gap + n
    if cur:
        rows.append(cur)
    return rows


def small_shape(text, width):
    """Plain text rows: list of rows, each a list of (char, word index)."""
    ws, _ = word_spans(hinglish(text))
    rows = wrap_words(ws, width, len) or [[i] for i in range(len(ws))]
    out = []
    for r in rows:
        cells = []
        for k, i in enumerate(r):
            if k:
                cells.append((' ', -1))
            cells += [(ch, i) for ch in ws[i][:width]]
        out.append(cells)
    return out


def big_width(w, font=None):
    font = font or FONT
    return 2 if w == ' ' else sum(len(font[c][0]) + 1 for c in w) - 1


def sextant(b):
    """The 2x3-pixel block character for six bits (bit 0 top-left ... bit 5 bottom-right)."""
    if b in (0, 63, 21, 42):
        return {0: ' ', 63: '█', 21: '▌', 42: '▐'}[b]
    return chr(0x1FB00 + b - 1 - (b > 21) - (b > 42))


def half_blocks(px, owner):
    """Pixel rows -> terminal rows of half-block cells (1x2 pixels per cell)."""
    if len(px) % 2:
        px = px + [[False] * len(owner)]
    return [[(' ▀▄█'[px[y][x] + 2 * px[y + 1][x]], owner[x]) for x in range(len(owner))]
            for y in range(0, len(px), 2)]


def sextant_blocks(px, owner):
    """Pixel rows -> terminal rows of sextant cells (2x3 pixels per cell)."""
    w = len(owner) + len(owner) % 2
    px = [r + [False] * (w - len(r)) for r in px]
    px += [[False] * w] * (-len(px) % 3)
    owner = owner + [-1] * (w - len(owner))
    out = []
    for y in range(0, len(px), 3):
        cells = []
        for x in range(0, w, 2):
            b = sum(1 << (dy * 2 + dx) for dy in range(3) for dx in range(2) if px[y + dy][x + dx])
            cells.append((sextant(b), owner[x] if owner[x] >= 0 else owner[x + 1]))
        out.append(cells)
    return out


# Lines the 3x5 font can't draw (Hindi and other scripts) are drawn with a real font, shaped
# properly by Pillow (raqm), and turned into the same block pixels. Sizes are font pixels.
BIG_PX, MINI_PX = 13, 10
_fonts = {}


def script_font(ch, size):
    key = (ord(ch) >> 7, size)
    if key not in _fonts:
        _fonts[key] = None
        try:
            from PIL import ImageFont, features
            try:
                path = subprocess.run(['fc-match', '-f', '%{file}', f':charset={ord(ch):x}:weight=bold'],
                                      capture_output=True, text=True, timeout=5).stdout.strip()
            except OSError:  # no fontconfig (Windows, macOS): try the usual bold fonts
                path = next((f for f in (os.path.expandvars(r'%WINDIR%\Fonts\segoeuib.ttf'),
                                         os.path.expandvars(r'%WINDIR%\Fonts\arialbd.ttf'),
                                         '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
                                         '/Library/Fonts/Arial Bold.ttf', '/system/fonts/Roboto-Bold.ttf',
                                         '/system/fonts/Roboto-Regular.ttf') if os.path.exists(f)), '')
            eng = ImageFont.Layout.RAQM if features.check('raqm') else ImageFont.Layout.BASIC
            _fonts[key] = ImageFont.truetype(path, size, layout_engine=eng)
        except Exception:
            pass
    return _fonts[key]


def raster_rows(text, width, size):
    """Like pixel_rows, for any script: (pixel rows, word index per column) per wrapped row."""
    text = hinglish(text)
    ws = text.split()
    odd = next((c for c in text if ord(c) > 0x2FF and not unicodedata.combining(c)), 'A')
    font = script_font(odd, size)
    if not ws or not font:
        return None
    from PIL import Image, ImageDraw
    rows = wrap_words(ws, width, lambda w: int(font.getlength(w)) + 1)
    if rows is None:
        return None
    out = []
    for r in rows:
        line = ' '.join(ws[i] for i in r)
        x0, y0, x1, y1 = font.getbbox(line)
        im = Image.new('L', (x1 + 4, y1 + 4), 0)
        ImageDraw.Draw(im).text((2, 2), line, font=font, fill=255)
        bb = im.getbbox()
        if not bb:
            return None
        ref = font.getbbox('Hdkgjpqy' + odd)  # same top and bottom for every row: a shared baseline
        im = im.crop((bb[0], min(bb[1], ref[1] + 2), bb[2], max(bb[3], ref[3] + 2)))
        w, h = im.size
        data = im.load()
        px = [[data[x, y] > 100 for x in range(w)] for y in range(h)]
        starts, at = [], 0  # where each word begins, to light words one by one
        for k, i in enumerate(r):
            starts.append((int(font.getlength(' '.join(ws[j] for j in r[:k]) + (' ' if k else ''))) - bb[0] + 2, i))
        owner = [max((i for s, i in starts if s <= x), default=r[0]) for x in range(w)]
        out.append((px, owner))
    return out


def mini_shape(text, width):
    """Small pixel letters: two terminal rows per text row (other scripts: drawn smaller)."""
    for font in (FONT,):  # FONT_L (1.2x larger) is available but not used
        rows = pixel_rows(text, width * 2, font)
        if rows is not None and len(rows) <= 3:
            if TERMUX:  # Termux's font has no sextant characters: half blocks, one row taller
                return [cells for px, owner in rows for cells in half_blocks(px[:6], owner)]
            return [cells for px, owner in rows for cells in sextant_blocks(px[:6], owner)]
    rows = raster_rows(text, width, MINI_PX)
    if rows is None or len(rows) > 3:
        return None
    return [cells for px, owner in rows for cells in half_blocks(px, owner) + [[]]][:-1]


def big_shape(text, width):
    """Large half-block letters, three terminal rows per text row; None if it can't fit."""
    rows = None
    for font in (FONT,):
        rows = pixel_rows(text, width, font)
        if rows is not None and len(rows) <= 3:
            break
        rows = None
    if rows is None:
        rows = raster_rows(text, width, BIG_PX)
        if rows is None or len(rows) > 2:
            return None
    out = []
    for n, (px, owner) in enumerate(rows):
        if n:
            out.append([])
        out += half_blocks(px[:6] if len(px) <= 7 else px, owner)
    return out


def big_shape_pop(text, width, pop, half=0):
    """The current line: drawn with a real bold font turned into block pixels (the pixel font if
    Pillow is missing). The word being sung, `pop`, lifts a pixel for a moment."""
    rows = None
    for size, most in ((BIG_PX, 2), (11, 2), (9, 2), (9, 3)):  # as big as fits on two rows (three on phones)
        rows = raster_rows(text, width, size)
        if rows and len(rows) <= most:
            break
        rows = None
    if rows:
        out = []
        for n, (px, owner) in enumerate(rows):
            px = [[False] * len(owner)] + [r[:] for r in px] + [[False] * len(owner)] * half
            if pop >= 0:
                for x, o in enumerate(owner):
                    if o == pop:
                        for y in range(len(px) - 1):
                            px[y][x] = px[y + 1][x]
                        px[-1][x] = False
            if half:
                px = [[False] * len(owner)] + px[:-1]
            if n:
                out.append([])
            out += half_blocks(px, owner)
        return out
    a = pixel_rows(text, width, FONT)
    if a is None or len(a) > 4:
        return None
    b = pixel_rows(text, width, FONT_T)
    out = []
    for n, ((pa, owner), (pb, _)) in enumerate(zip(a, b)):
        rows = [[False] * len(owner)] + [r[:] for r in pa[:5]]  # normal letters sit on rows 1-5
        if pop >= 0:
            for x, o in enumerate(owner):
                if o == pop:
                    for y in range(6):
                        rows[y][x] = pb[y][x]
        if half:  # one pixel lower: half a cell
            rows = [[False] * len(owner)] + rows
        if n:
            out.append([])
        out += half_blocks(rows, owner)
    return out


def pixel_rows(text, width, font=None):
    """Lay text out in the pixel font: per wrapped row, (pixel rows, word index per column)."""
    font = font or FONT
    ws = fold(hinglish(text)).split()
    if not ws or any(c not in font for w in ws for c in w):
        return None
    rows = wrap_words(ws, width, lambda w: big_width(w, font))
    if rows is None:
        return None
    gh = len(font['A'])
    out = []
    for n, r in enumerate(rows):
        px = [[] for _ in range(gh + 1)]  # glyph rows plus an empty one
        owner = []
        for k, i in enumerate(r):
            if k:
                for row in px:
                    row += [False, False]
                owner += [-1, -1]
            for j, ch in enumerate(ws[i]):
                g = font[ch]
                if j:
                    for row in px:
                        row.append(False)
                    owner.append(-1)
                for y in range(gh):
                    px[y] += [c == '#' for c in g[y]]
                px[gh] += [False] * len(g[0])
                owner += [i] * len(g[0])
        out.append((px, owner))
    return out


def mix(a, b, k):
    return (int(a[0] + (b[0] - a[0]) * k), int(a[1] + (b[1] - a[1]) * k), int(a[2] + (b[2] - a[2]) * k))


def mixf(a, b, k):
    return tuple(a[n] + (b[n] - a[n]) * k for n in range(3))


def c256(c):
    r, g, b = (round(v / 255 * 5) for v in c)
    return 16 + 36 * r + 6 * g + b


def sgr(bg, fg):
    if TRUECOLOR:
        return f'\x1b[48;2;{bg[0]};{bg[1]};{bg[2]};38;2;{fg[0]};{fg[1]};{fg[2]}m'
    return f'\x1b[48;5;{c256(bg)};38;5;{c256(fg)}m'


WHITE = (255, 255, 255)


# ---------- the app ----------
class App:
    def __init__(self, text, src, audio, follow=None, dirs=(), web=True):
        self.meta, self.lines, synced = parse(text)
        self.src, self.audio = src, audio
        self.dirs, self.web, self.empty, self.pending, self.track = list(dirs), web, '', None, None
        self.clock = follow or Clock(audio)
        if not self.meta.get('ti'):
            base = os.path.splitext(os.path.basename(audio or src or 'Untitled'))[0]
            parts = base.split(' - ', 1)
            self.meta['ar'], self.meta['ti'] = (parts[0], parts[1]) if len(parts) == 2 else (self.meta.get('ar', ''), base)
        self.theme = -1  # -1 = colours from the album art (falls back to a theme until it loads)
        self.fallback = sum(map(ord, self.meta.get('ti', ''))) % len(THEMES)
        self.album_pal, self.art_seen = None, None
        self.seen, self.seen_at, self.looked_len = None, 0.0, -1
        self.anim, self.anim_for, self.lay_key, self.lay = {}, None, None, {}
        if audio:
            self.load_art(audio)
        self.pal = self.target_pal()
        self.off, self.scroll, self.act = 0.0, None, -1
        self.sync = -1
        self.msg, self.msg_until = '', 0.0
        self.cache = {}
        self.running = True
        rnd = random.Random(7)
        self.dots = [(rnd.random(), rnd.random(), rnd.uniform(0.004, 0.02)) for _ in range(60)]
        if follow:
            self.meta, self.lines, synced = {'ti': 'Waiting for music', 'ar': ''}, [], True
            self.empty = 'Start a song in your browser or music app'
        elif audio and not self.clock.cmd:
            self.say('No audio player found, so this runs on a silent clock. Install one: sudo apt install mpv', 8)
        if not synced and not follow:
            self.start_sync()
        elif not audio:
            self.say('Silent demo clock. Pass an audio file and its .lrc to play a real song.', 6)

    def say(self, m, secs=3.5):
        self.msg, self.msg_until = m, time.monotonic() + secs

    # ----- colours -----
    def load_art(self, src):
        def work():
            pal = album_palette(art_pixels(src))
            if self.art_seen == src or not isinstance(self.clock, Follow):
                self.album_pal = pal
        self.art_seen = src
        threading.Thread(target=work, daemon=True).start()

    def target_pal(self):
        if self.theme < 0 and self.album_pal:
            return self.album_pal
        _, b, p = THEMES[self.theme if self.theme >= 0 else self.fallback]
        return b, p

    def theme_name(self):
        if self.theme < 0:
            return 'album colours' if self.album_pal else THEMES[self.fallback][0]
        return THEMES[self.theme][0]

    def lyrics_length(self):
        """The song length the lyrics were saved for, else the last line plus a little."""
        try:
            v = float(getattr(self, 'lyr_meta', {}).get('length', 0))
            if 30 < v < 1200:
                return v
        except ValueError:
            pass
        ts = [t for t, _ in self.lines if math.isfinite(t)]
        return max(ts) + 10 if ts else 0.0

    def length(self):
        if isinstance(self.clock, Follow):
            n = self.clock.length
            ll = self.lyrics_length()
            # browsers sometimes report nothing, nonsense, or the previous song's length:
            # trust the length the lyrics were matched to when the two disagree
            if not n or n > 1200 or (ll and abs(n - ll) > 20):
                return ll or n or 3600.0
            return n
        if self.clock.length:
            return self.clock.length
        if self.sync >= 0:
            return 3600.0
        ts = [t for t, _ in self.lines if math.isfinite(t)]
        return (max(ts) if ts else 0) + 8

    # ----- looking lyrics up -----
    def lookup(self, title, artist, album, length):
        self.lines, self.cache, self.scroll, self.act, self.sync = [], {}, None, -1, -1
        self.meta = {'ti': title, 'ar': artist}
        self.looked_len = length or 0
        self.fallback = sum(map(ord, title)) % len(THEMES)
        self.empty = 'Looking for lyrics…'
        key = (title, artist)

        def work():
            self.pending = (key, find_lyrics(title, artist, album, length, self.dirs, self.web))
        threading.Thread(target=work, daemon=True).start()

    def take(self, text, src):
        meta, lines, synced = parse(text)
        self.lyr_meta = meta
        if not synced and lines:
            n, end = len(lines), self.length()
            end = end if end < 3600 else n * 4 + 8
            for k, l in enumerate(lines):
                l[0] = end * 0.05 + k * end * 0.88 / n
            self.say(f'Only untimed lyrics found ({src}), so lines are spaced evenly. Press s to time them.', 7)
        elif lines:
            self.say(f'Lyrics from {src}', 4)
        self.lines, self.cache, self.scroll, self.act = lines, {}, None, -1
        self.empty = '' if lines else 'Instrumental'

    def poll(self):
        c = self.clock
        if isinstance(c, Follow):
            if not c.alive:
                if self.track is not None or not self.lines:
                    self.track, self.lines = None, []
                    self.meta = {'ti': 'Waiting for music', 'ar': ''}
                    self.empty = 'Start a song in your browser or music app'
            elif c.track and c.track[:2] != self.track:
                # wait (briefly) for the player to report the song's length: it picks the right lyrics version
                now = time.monotonic()
                if self.seen != c.track[:2]:
                    self.seen, self.seen_at = c.track[:2], now
                if c.length > 0 or now - self.seen_at > 3:
                    self.track = c.track[:2]
                    self.lookup(c.track[0], c.track[1], c.track[2], c.length)
            elif c.track and self.looked_len == 0 and c.length > 0:
                self.lookup(c.track[0], c.track[1], c.track[2], c.length)  # length arrived late: pick again
            if c.alive and c.art and c.art != self.art_seen:
                self.load_art(c.art)
        if self.pending:
            key, (text, src) = self.pending
            self.pending = None
            if key == self.track or not isinstance(c, Follow):
                if text is None:
                    self.empty = f'No lyrics: {src}'
                    if 'lrclib' in src:
                        self.say(f'Tip: save "{key[1]} - {key[0]}.lrc" in {self.dirs[0] if self.dirs else "~/Music/lyrics"}', 10)
                else:
                    self.take(text, src)

    # ----- tap to sync -----
    def start_sync(self):
        self.lines = [[math.inf, w] for _, w in self.lines if w]
        if not self.lines:
            self.say('There are no lyrics to time.')
            return
        self.sync, self.off, self.cache = 0, 0.0, {}
        self.clock.pause()
        self.clock.seek(0, 0)
        self.clock.play()

    def mark(self):
        self.lines[self.sync][0] = max(0.0, self.clock.now() - 0.15)
        self.sync += 1
        if self.sync >= len(self.lines):
            self.finish_sync()

    def finish_sync(self):
        self.lines = tidy([l for l in self.lines if math.isfinite(l[0])])
        self.sync, self.cache = -1, {}
        if self.track and self.dirs:
            base = os.path.join(self.dirs[0], safe_name(f'{self.track[1]} - {self.track[0]}'))
            os.makedirs(self.dirs[0], exist_ok=True)
        else:
            base = os.path.splitext(self.src)[0] if self.src else os.path.join(os.getcwd(), 'synced')
        path = base + ('.synced.lrc' if self.src and self.src.lower().endswith('.lrc') else '.lrc')
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(to_lrc(self.meta, self.lines))
            self.say(f'Timed lyrics saved to {path}', 6)
        except OSError as e:
            self.say(f'Could not save the .lrc file: {e.strerror}', 6)

    # ----- keys -----
    def key(self, data):
        i = 0
        while i < len(data):
            seq = data[i:i + 3]
            if seq in (b'\x1b[A', b'\x1b[B', b'\x1b[C', b'\x1b[D'):
                self.arrow(seq[2:3])
                i += 3
                continue
            if data[i:i + 1] == b'\x1b' and seq[1:2] in (b'[', b'O'):
                i += 3  # other escape sequence: ignore
                continue
            self.char(data[i:i + 1])
            i += 1

    def arrow(self, k):
        c, end = self.clock, self.length()
        if k in b'CD':
            c.seek(c.now() + (5 if k == b'C' else -5), end)
        elif self.sync < 0 and self.lines:
            j = max(0, min(len(self.lines) - 1, self.act + (1 if k == b'B' else -1)))
            c.seek(self.lines[j][0] - self.off + 0.02, end)

    def char(self, k):
        c = self.clock
        if k in (b'q', b'Q', b'\x1b'):
            self.running = False
        elif k == b' ':
            if self.sync >= 0:
                self.mark()
            else:
                c.pause() if c.playing else (c.seek(0, 0) if c.now() >= self.length() and not isinstance(c, Follow) else None, c.play())
        elif k in (b'\r', b'\n') and self.sync >= 0:
            self.mark()
        elif k in (b'd', b'D') and self.sync >= 0:
            self.finish_sync()
        elif k in (b'+', b'=', b']'):
            self.off = round(self.off + 0.1, 2)
            self.say(f'Lyrics offset {self.off:+.1f}s (lines show earlier)')
        elif k in (b'-', b'_', b'['):
            self.off = round(self.off - 0.1, 2)
            self.say(f'Lyrics offset {self.off:+.1f}s')
        elif k in (b'c', b'C'):
            seq = [-1] + list(range(len(THEMES)))
            self.theme = seq[(seq.index(self.theme) + 1) % len(seq)]
            self.say(f'Colours: {self.theme_name()}')
        elif k in (b's', b'S') and self.sync < 0:
            self.start_sync()
        elif k in (b'n', b'N', b'p', b'P') and isinstance(c, Follow):
            c._run('next' if k in b'nN' else 'previous')

    # ----- drawing -----
    def shape(self, i, active, width, pop=-1, half=0):
        key = (i, active, width, pop if active else -1, half if active else 0)
        if key not in self.cache:
            t, w = self.lines[i]
            if not w:
                s = [[('●', 0), (' ', -1), (' ', -1), ('●', 1), (' ', -1), (' ', -1), ('●', 2)]]
            elif active:
                s = big_shape_pop(w, width, pop, half) or big_shape(w, width)
            else:
                s = self.one_row(w, width)
            if w:
                s = s or small_shape(w, width)
            self.cache[key] = s
        return self.cache[key]

    def layout(self, focus, W, width, small_w, top, bottom):
        """Where each nearby line sits: the current one centred, its neighbours scattered
        around it at random (but repeatable) spots that do not overlap."""
        key = (focus, W, bottom, id(self.lines), len(self.lines))
        if key == self.lay_key:
            return self.lay
        if getattr(self, 'homes_for', None) != key[1:]:
            self.homes, self.homes_for = {}, key[1:]
        self.homes.pop(focus - 1, None)  # the line just sung finds a new spot (usually above)
        mid = top + (bottom - top) // 2
        lay, rects = {}, []
        if 0 <= focus < len(self.lines):
            shp = self.shape(focus, True, width)
            h, w = len(shp), max((len(r) for r in shp), default=0)
            x, y = (W - w) // 2, mid - (h + 1) // 2
            lay[focus] = (x, y)
            rects.append((0, y - 2, W, y + h + 2))  # keep a clear band above and below the main line
        back, ahead = (1, 2) if W < 70 else (2, 3)  # narrow screens (phones): fewer floating lines
        near = [i for i in range(max(0, focus - back), min(len(self.lines), focus + ahead + 1))
                if i != focus and self.lines[i][1]]
        for i in sorted(near, key=lambda i: abs(i - focus) + (0.5 if i < focus else 0)):
            shp = self.shape(i, False, small_w)
            h, w = len(shp), max((len(r) for r in shp), default=0)
            home = self.homes.get(i)
            if home:
                r = (home[0] - 3, home[1] - 1, home[0] + w + 3, home[1] + h + 1)
                if all(r[2] <= q[0] or r[0] >= q[2] or r[3] <= q[1] or r[1] >= q[3] for q in rects):
                    lay[i] = home
                    rects.append(r)
                    continue
            rnd = random.Random(i * 7919 + W * 31 + bottom + len(self.homes))
            for _ in range(80):
                below = (i > focus) == (rnd.random() < 0.8)  # coming lines mostly below, past ones above
                y0, y1 = (mid + 1, bottom - h) if below else (top, mid - h)
                if y1 < y0:
                    y0, y1 = top, bottom - h
                if y1 < y0 or W - w - 3 < 2:
                    break
                x, y = rnd.randint(2, W - w - 3), rnd.randint(y0, y1)
                r = (x - 3, y - 1, x + w + 3, y + h + 1)
                if all(r[2] <= q[0] or r[0] >= q[2] or r[3] <= q[1] or r[1] >= q[3] for q in rects):
                    lay[i] = self.homes[i] = (x, y)
                    rects.append(r)
                    break
        self.lay_key, self.lay = key, lay
        return lay

    def one_row(self, w, width):
        """A background line on one row of small pixel letters, cut short with … if too wide."""
        words = w.split()
        for n in range(len(words), 0, -1):
            s = mini_shape(' '.join(words[:n]) + ('' if n == len(words) else ' …'), 10 ** 4)
            if s and max(len(r) for r in s) <= width:
                return s
        return small_shape(w, width)[:1]

    def bg_grid(self, W, H, t, BW, BH):
        tb, tp = self.target_pal()  # glide toward the new colours over a second or two
        k = 0.06
        self.pal = (mixf(self.pal[0], tb, k), [mixf(a, b, k) for a, b in zip(self.pal[1], tp)])
        base, pal = self.pal
        cols, rows = (W + BW - 1) // BW, (H + BH - 1) // BH
        aspect = W / max(1, 2 * H)
        blobs = []
        for i, c in enumerate(pal):
            a = t * (0.07 + i * 0.023) + i * 1.7
            blobs.append((0.5 + math.cos(a) * 0.36, 0.5 + math.sin(a * 1.3 + i) * 0.32,
                          0.48 + 0.1 * math.sin(t * 0.11 + i), c))
        grid = []
        for j in range(rows):
            v = (j + 0.5) * BH / H
            row = []
            for i in range(cols):
                u = (i + 0.5) * BW / W
                col = base
                for x, y, rad, c in blobs:
                    d = math.hypot((u - x) * aspect, v - y) / rad
                    if d < 1:
                        col = mix(col, c, (1 - d) ** 2 * 0.7)
                # darken toward the edges, keep text readable, quantize for long colour runs
                vig = 0.62 - 0.18 * ((u - 0.5) ** 2 + (v - 0.5) ** 2)
                row.append(tuple(int(ch * vig) // 5 * 5 for ch in col))
            grid.append(row)
        return grid

    def frame(self, W, H, wall):
        BW, BH = 4, 2
        t = self.clock.now()
        lt = t + self.off
        end = self.length()
        bgc = self.bg_grid(W, H, wall, BW, BH)
        cells = [[None] * W for _ in range(H)]  # (char, alpha) alpha = how far toward white

        def put(y, x, s, a):
            if 0 <= y < H:
                for k, ch in enumerate(s):
                    if 0 <= x + k < W:
                        cells[y][x + k] = (ch, a)

        # drifting specks
        for n, (x, y, sp) in enumerate(self.dots):
            yy = (y - wall * sp) % 1
            put(int(yy * H), int(x * W), '·' if n % 3 else '˙', 0.18)

        margin = max(2, min(10, W // 12))
        width = max(10, W - 2 * margin)
        top, bottom = 5, H - 2  # rows 1-3: pixel title; last row: keys and progress bar
        area = bottom - top

        # which line is current
        act = -1
        for i, (lt0, _) in enumerate(self.lines):
            if lt0 <= lt:
                act = i
            else:
                break
        if 0 <= self.act < len(self.lines) and act == self.act - 1 and lt > self.lines[self.act][0] - 0.6:
            act = self.act  # a small correction from the player must not flip back a line
        dt = min(0.25, max(0.0, wall - getattr(self, 'last_wall', wall)))
        self.last_wall = wall
        changed = act != self.act
        if changed:
            self.act = act

        focus = self.sync if self.sync >= 0 else act
        glow = None  # (x0, y0, x1, y1, strength) around the current line
        small_w = max(16, min(width, int(W * (0.8 if W < 70 else 0.42))))  # phones: use more of the width
        lay = self.layout(focus, W, width, small_w, top, bottom)
        if self.anim_for is not self.lines:
            self.anim, self.anim_for, self.moves = {}, self.lines, {}
        if changed and 0 <= focus < len(self.lines) and focus in lay:
            # a fast line, or one arriving mid-move: swap it in at the centre instead of flying it in
            nxt = self.lines[focus + 1][0] if focus + 1 < len(self.lines) else math.inf
            if nxt - self.lines[focus][0] < 0.8 or wall - getattr(self, 'swap_at', -9) < 0.45:
                tx, ty = lay[focus]
                self.anim[focus] = [float(tx), float(ty), max(0.5, self.anim.get(focus, [0, 0, 0])[2])]
                self.moves[focus] = (float(tx), float(ty), tx, ty, wall)
            self.swap_at = wall
        fade_in, fade_out = 1 - math.exp(-dt * 4), math.exp(-dt * 4)
        for i, (tx, ty) in lay.items():
            # each move takes a fixed 0.4 s with an ease-out curve, so lines arrive on time
            # instead of creeping the last few cells; a new target starts from where the line is
            p = self.anim.setdefault(i, [float(tx), float(ty), 0.0])
            m = self.moves.get(i)
            if m is None or m[2:4] != (tx, ty):
                m = self.moves[i] = (p[0], p[1], tx, ty, wall)
            k = min(1.0, (wall - m[4]) / 0.4)
            e = 1 - (1 - k) ** 3
            p[0], p[1] = m[0] + (m[2] - m[0]) * e, m[1] + (m[3] - m[1]) * e
            p[2] += (1 - p[2]) * fade_in
        for i in list(self.anim):  # lines no longer near the current one fade out
            if i not in lay:
                self.anim[i][2] *= fade_out * (0.6 if i == focus - 1 else 1)
                if self.anim[i][2] < 0.03:
                    del self.anim[i]
                    self.moves.pop(i, None)

        # word progress on the current line
        lit_at = None
        if act >= 0:
            t0, w = self.lines[act]
            nxt = self.lines[act + 1][0] if act + 1 < len(self.lines) else math.inf
            stop = nxt if math.isfinite(nxt) else t0 + 5
            if w:
                ws, at = word_spans(w)
                span = min(stop - t0, max(1.6, len(ws) * 0.42))
                p = (lt - t0) / max(span, 0.1)
                n = sum(p >= a for a in at)
                la, ln_, lt_ = getattr(self, 'lit_state', (-1, 0, 0))
                if la == act and n < ln_ and lt > lt_ - 1.0:
                    n = ln_  # only a real backwards seek turns words off again
                self.lit_state = (act, n, lt)
                lit_at = [k < n for k in range(len(at))]
                if getattr(self, 'pop_word', None) != (act, n):
                    self.pop_word, self.pop_t = (act, n), wall
            else:
                p = (lt - t0) / max(stop - t0, 0.1)
                lit_at = [p > k / 3 + 0.05 for k in range(3)]

        for i in sorted(self.anim, key=lambda i: i == focus):  # the current line is drawn last, on top
            if i >= len(self.lines):
                continue
            t0, w = self.lines[i]
            px, py, vis = self.anim[i]
            pop = -1
            if i == act and self.sync < 0 and w and lit_at and any(lit_at) and wall - getattr(self, 'pop_t', -9) < 0.28:
                pop = sum(lit_at) - 1  # the word that just lit stands a pixel taller for a moment
            half = 0
            if i == focus:  # the big line moves in half-cell (one pixel) steps
                y2 = int(round(py * 2))
                Y, half = y2 // 2, y2 % 2
            else:
                Y = int(round(py))
            shp = self.shape(i, i == focus, width if i == focus else small_w, pop, half)
            X = int(round(px))
            d = i - focus
            if self.sync >= 0:
                base_a = 0.9 if i == self.sync else (0.3 if math.isfinite(t0) else 0.18)
            elif i == focus:
                base_a = 0.42
            else:  # the next line a little brighter, older lines dimmer
                base_a = (0.3 if d == 1 else max(0.09, 0.22 - 0.05 * abs(d))) * (0.7 if d < 0 else 1)
            pts = []
            for r, cells_row in enumerate(shp):
                yy = Y + r
                if not top <= yy < bottom:
                    continue
                for x in range(X - 2, X + len(cells_row) + 2):  # keep specks off the words
                    if 0 <= x < W and cells[yy][x] and 0 <= cells[yy][x][1] < 0.3:
                        cells[yy][x] = None
                fade = min(1.0, (yy - top + 1) / 2, (bottom - yy) / 2)
                for x, (ch, wi) in enumerate(cells_row):
                    if ch == ' ':
                        continue
                    if i == act and self.sync < 0 and lit_at is not None and wi >= 0:
                        a = (1.0 if wi == pop or wi == sum(lit_at) - 1 else 0.9) if lit_at[wi] else 0.42
                        if not w and lit_at[wi]:
                            a = 0.75 + 0.25 * math.sin(wall * 3)
                    else:
                        a = base_a
                    pts.append((yy, X + x, ch, a * vis * fade))
            if i == focus and pts and all(c in '▀▄█' for _, _, c, _ in pts):
                # soft shadow: the letters' pixels moved half a cell down and one column right,
                # drawn faintly only in cells that hold no letter
                lit = {(xx, 2 * yy + b) for yy, xx, ch, _ in pts for b in (0, 1) if ch in ('▀█', '▄█')[b]}
                taken = {(xx, yy) for yy, xx, _, _ in pts}
                sh = {}
                for x_, py in lit:
                    cell = (x_ + 1, (py + 1) // 2)
                    if cell not in taken:
                        sh[cell] = sh.get(cell, 0) | (1 if (py + 1) % 2 == 0 else 2)
                for (x_, yy), b in sh.items():
                    if yy < bottom:
                        put(yy, x_, ' ▀▄█'[b], -0.35 * vis)
                glow = (min(p[1] for p in pts), min(p[0] for p in pts),
                        max(p[1] for p in pts), max(p[0] for p in pts), vis)
            for yy, xx, ch, a in pts:
                put(yy, xx, ch, a)

        if not self.lines and self.empty:
            put(top + area // 2, max(margin, (W - len(self.empty)) // 2), self.empty[:width], 0.8)

        for yy in (0, 1, 2, 3, H - 1):  # no specks on the title or the key line
            cells[yy] = [None] * W

        # header: song title in small pixel letters, artist beside it, status on the right
        title = self.meta.get('ti') or 'Untitled'
        artist = self.meta.get('ar') or ''
        right = self.theme_name()
        if self.off:
            right = f'offset {self.off:+.1f}s   ' + right
        if isinstance(self.clock, Follow) and self.clock.name:
            right = f'following {self.clock.name}   ' + right
            if self.clock.approx:
                right = 'approximate timing: [ ] to nudge   ' + right
        room = max(10, W - 2 * margin - len(right) - 4)
        key = (title, room)
        if getattr(self, 'title_key', None) != key:
            big = big_shape(title, room)  # the lyric's own pixel letters, else the smaller ones
            self.title_key, self.title_shape = key, big if big and len(big) == 3 else self.one_row(title, room)
        tw = max((len(r) for r in self.title_shape), default=0)
        for r, row in enumerate(self.title_shape[:3]):
            for x, (ch, _) in enumerate(row):
                if ch != ' ':
                    put(r + 1, margin + x, ch, 0.95)
        if artist and margin + tw + 3 + len(artist) < W - margin - len(right) - 3:
            put(min(2, len(self.title_shape) - 1) + 1, margin + tw + 3, artist, 0.55)
        put(1, W - margin - len(right), right, 0.4)

        # bottom line: key help (or a message) on the left, progress bar on the right
        tl, tr = fmt(t), '-' + fmt(end - t)
        bw = max(6, min(28, W // 6))
        k = 0 if not end else min(1.0, max(0.0, t / end))
        filled = int(k * bw)
        y = H - 1
        x0 = W - margin - (len(tl) + bw + len(tr) + 4)
        put(y, x0, tl, 0.5)
        put(y, x0 + len(tl) + 2, '─' * filled, 0.75)
        put(y, x0 + len(tl) + 2 + filled, '•' if self.clock.playing else '‖', 0.95)
        put(y, x0 + len(tl) + 3 + filled, '─' * max(0, bw - filled - 1), 0.22)
        put(y, x0 + len(tl) + bw + 4, tr, 0.5)
        if self.sync >= 0:
            line = f'Press Enter or space as line {self.sync + 1} of {len(self.lines)} starts   d done   q quit'
            a = 0.95
        elif time.monotonic() < self.msg_until:
            line, a = self.msg, 0.9
        else:
            line = 'space pause   ←/→ seek   ↑/↓ lines   +/- offset   s re-time   c colours   q quit'
            a = 0.42
        put(H - 1, margin, line[:max(0, x0 - margin - 3)], a)

        # build the escape-coded frame
        out = ['\x1b[?2026h\x1b[H']
        GX, GY = 12, 3  # how far the glow spreads around the current line (columns, rows)
        if glow:
            gcol = mix(max(self.pal[1], key=sum), WHITE, 0.3)
            gk = 0.3 * glow[4] * (0.92 + 0.08 * math.sin(wall * 2.2))
        for yy in range(H):
            brow, crow = bgc[yy // BH], cells[yy]
            last = None
            gdy = max(glow[1] - yy, 0, yy - glow[3]) / GY if glow else 9
            if gdy < 1:  # this row is in the glow: colour each cell on its own
                for x in range(W):
                    d = math.hypot(max(glow[0] - x, 0, x - glow[2]) / GX, gdy)
                    bg = brow[x // BW]
                    if d < 1:
                        bg = mix(bg, gcol, round(gk * (1 - d) ** 2 * 40) / 40)
                    c = crow[x]
                    if c is None:
                        ch, fg = ' ', bg
                    else:
                        ch, a = c
                        fg = mix(bg, WHITE, round(a * 20) / 20) if a >= 0 else mix(bg, (0, 0, 0), -a)
                    if (bg, fg) != last:
                        out.append(sgr(bg, fg))
                        last = (bg, fg)
                    out.append(ch)
                out.append('\x1b[0m')
                if yy < H - 1:
                    out.append('\r\n')
                continue
            for x0 in range(0, W, BW):
                bg = brow[x0 // BW]
                seg = crow[x0:x0 + BW]
                if not any(seg):
                    if last != (bg, None):
                        out.append(sgr(bg, bg))
                        last = (bg, None)
                    out.append(' ' * len(seg))
                    continue
                for c in seg:
                    if c is None:
                        key, ch = (bg, None), ' '
                        fg = bg
                    else:
                        ch, a = c
                        fg = mix(bg, WHITE, round(a * 20) / 20) if a >= 0 else mix(bg, (0, 0, 0), -a)
                        key = (bg, fg)
                    if key != last:
                        out.append(sgr(bg, fg))
                        last = key
                    out.append(ch)
            out.append('\x1b[0m')
            if yy < H - 1:
                out.append('\r\n')
        rows = ''.join(out[1:]).split('\r\n')
        if getattr(self, 'prev_rows', None) is None or len(self.prev_rows) != len(rows) or self.prev_w != W:
            self.prev_rows, self.prev_w = [None] * len(rows), W
        diff = ['\x1b[?2026h']
        name = self.meta.get('ti') or ''
        if getattr(self, 'osc_title', None) != name:  # window title: pixelglow — song
            self.osc_title = name
            diff.append('\x1b]0;pixelglow' + (' — ' + re.sub(r'[\x00-\x1f\x7f]', '', name) if name else '') + '\x07')
        for y, row in enumerate(rows):
            if row != self.prev_rows[y]:
                diff.append(f'\x1b[{y + 1};1H' + row)
                self.prev_rows[y] = row
        diff.append('\x1b[?2026l')
        return ''.join(diff)

    def tick(self):
        c = self.clock
        self.poll()
        if isinstance(c, Follow):
            return
        if c.ended() and time.monotonic() - c.spawned < 2 and c.now() < self.length() - 2:
            c.cmd, c.proc = None, None  # the player quit at once: carry on silently
            self.say('The audio player could not start, so this runs on a silent clock. Check your sound output.', 8)
        if c.playing and self.sync < 0 and (c.now() >= self.length() or c.ended()):
            c.pause()
            c.pos = min(c.pos, self.length())


def fmt(s):
    s = max(0, int(s)) if math.isfinite(s) else 0
    return f'{s // 60}:{s % 60:02d}'


def pick_files(args):
    lyr = audio = None
    for a in args:
        if a.lower().endswith(('.lrc', '.txt')):
            lyr = a
        else:
            audio = a
    if audio and not lyr:
        guess = os.path.splitext(audio)[0] + '.lrc'
        lyr = guess if os.path.exists(guess) else None
    if lyr and not audio:
        base = os.path.splitext(lyr)[0]
        audio = next((base + e for e in AUDIO_EXT if os.path.exists(base + e)), None)
    return lyr, audio


def tags(path):
    try:
        r = subprocess.run(['ffprobe', '-v', 'quiet', '-show_entries', 'format_tags=title,artist,album',
                            '-of', 'json', path], capture_output=True, text=True, timeout=5)
        t = {k.lower(): v for k, v in json.loads(r.stdout).get('format', {}).get('tags', {}).items()}
    except Exception:
        t = {}
    if not t.get('title'):
        base = os.path.splitext(os.path.basename(path))[0]
        a, _, b = base.partition(' - ')
        t.update({'artist': a, 'title': b} if b else {'title': base})
    return t.get('title', ''), t.get('artist', ''), t.get('album', '')


class Terminal:
    """Raw keys and screen output on Linux, macOS and Windows."""

    def __init__(self):
        self.win = os.name == 'nt'
        if self.win:
            import ctypes, msvcrt
            self.m = msvcrt
            k = ctypes.windll.kernel32
            k.SetConsoleOutputCP(65001)
            h, mode = k.GetStdHandle(-11), ctypes.c_uint32()
            if k.GetConsoleMode(h, ctypes.byref(mode)):
                k.SetConsoleMode(h, mode.value | 0x0004)  # understand colour/escape codes
        else:
            import termios, tty
            self.termios, self.fd = termios, sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)

    def write(self, s):
        sys.stdout.buffer.write(s if isinstance(s, bytes) else s.encode('utf-8'))
        sys.stdout.buffer.flush()

    def read(self, wait):
        if not self.win:
            return os.read(self.fd, 64) if select.select([self.fd], [], [], wait)[0] else b''
        end, out = time.monotonic() + wait, b''
        while True:
            while self.m.kbhit():
                ch = self.m.getwch()
                if ch in ('\x00', '\xe0'):  # arrow keys
                    out += {'H': b'\x1b[A', 'P': b'\x1b[B', 'M': b'\x1b[C', 'K': b'\x1b[D'}.get(self.m.getwch(), b'')
                else:
                    out += ch.encode('utf-8', 'ignore')
            if out or time.monotonic() >= end:
                return out
            time.sleep(0.01)

    def close(self):
        if not self.win:
            self.termios.tcsetattr(self.fd, self.termios.TCSADRAIN, self.old)


def main():
    ap = argparse.ArgumentParser(description='Synced lyrics in your terminal.', usage=__doc__)
    ap.add_argument('files', nargs='*')
    ap.add_argument('-f', '--follow', action='store_true')
    ap.add_argument('--player')
    ap.add_argument('--lyrics-dir', default=os.path.expanduser('~/Music/lyrics'))
    ap.add_argument('--no-web', action='store_true')
    o = ap.parse_args()
    dirs = [o.lyrics_dir]
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.exit('pixelglow: run this in a terminal.')
    if o.follow or o.player:
        try:
            src = media_source()
        except RuntimeError as e:
            sys.exit(f'pixelglow: {e}')
        app = App('', None, None, follow=Follow(o.player, src), dirs=dirs, web=not o.no_web)
        audio = None
    else:
        lyr, audio = pick_files(o.files)
        for p in (lyr, audio):
            if p and not os.path.exists(p):
                sys.exit(f'pixelglow: cannot find {p}')
        text = DEMO
        if lyr:
            with open(lyr, encoding='utf-8', errors='replace') as f:
                text = f.read()
        elif audio:
            title, artist, album = tags(audio)
            print(f'Looking up lyrics for {artist + " - " if artist else ""}{title}…', flush=True)
            text, src = find_lyrics(title, artist, album, probe(audio), dirs, not o.no_web)
            if text is None:
                sys.exit(f'pixelglow: no lyrics ({src}). Put "{os.path.splitext(os.path.basename(audio))[0]}.lrc" '
                         'beside the audio, or pass a .lrc or .txt file too.')
            text = f'[ti:{title}]\n[ar:{artist}]\n' + text
        app = App(text, lyr, audio, dirs=dirs)
        if audio and not lyr and app.sync >= 0:  # web gave untimed lines: space them out
            app.sync = -1
            app.take(text, 'lrclib.net')

    term = Terminal()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    term.write(b'\x1b[22;0t\x1b]0;pixelglow\x07\x1b[?1049h\x1b[?25l\x1b[2J')  # save title, set ours
    try:
        if app.sync < 0 and not isinstance(app.clock, Follow):
            if not audio:
                app.clock.pos = 18.5  # open mid-song so the demo shows off at once
            app.clock.play()
        fps, start = 30, time.monotonic()
        while app.running:
            t0 = time.monotonic()
            W, H = shutil.get_terminal_size((80, 24))
            if W >= 30 and H >= 10:
                app.tick()
                term.write(app.frame(W, H, t0 - start))
            else:
                term.write(b'\x1b[H\x1b[2J\x1b[0mMake the window bigger')
                app.prev_rows = None  # redraw everything once it is big enough again
            keys = term.read(max(0.0, 1 / fps - (time.monotonic() - t0)))
            if keys:
                app.key(keys)
    except KeyboardInterrupt:
        pass
    finally:
        if isinstance(app.clock, Follow):
            app.clock.stop = True
        else:
            app.clock.pause()
        term.close()
        term.write(b'\x1b[0m\x1b[?25h\x1b[?1049l\x1b[23;0t')  # restore the old title


if __name__ == '__main__':
    main()
