#!/usr/bin/env python3
"""lyricglow: synced lyrics in your terminal, drawn with text characters only.

  python3 lyricglow.py                      demo lyrics on a silent clock
  python3 lyricglow.py song.mp3 song.lrc    play a song with its timed lyrics
  python3 lyricglow.py song.mp3             looks for song.lrc beside it
  python3 lyricglow.py song.mp3 words.txt   plain lyrics: press Enter as each
                                            line starts, saved as words.lrc
  python3 lyricglow.py --follow             follow what is playing in your browser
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
~/.cache/lyricglow. Audio plays through mpv or ffplay; follow mode needs
playerctl (sudo apt install mpv playerctl). Needs only the Python standard
library. Looks best in a truecolor terminal such as Ubuntu's own Terminal.
"""
import argparse, json, math, os, random, re, threading, urllib.error, urllib.parse, urllib.request, select, shutil, signal, subprocess, sys, termios, time, tty, unicodedata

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

THEMES = [  # name, base colour, four drifting colour blobs
    ('dusk', (40, 24, 62), [(255, 120, 90), (140, 60, 210), (40, 140, 210), (250, 190, 110)]),
    ('ocean', (8, 30, 52), [(0, 180, 200), (40, 90, 230), (120, 220, 200), (20, 60, 150)]),
    ('ember', (44, 12, 14), [(255, 96, 40), (220, 40, 90), (255, 176, 60), (130, 20, 70)]),
    ('orchid', (36, 14, 44), [(240, 80, 200), (120, 80, 255), (255, 150, 200), (80, 40, 170)]),
    ('night', (16, 16, 24), [(96, 96, 130), (60, 60, 90), (150, 150, 180), (40, 40, 64)]),
]
TRUECOLOR = os.environ.get('COLORTERM', '').lower() in ('truecolor', '24bit') or 'direct' in os.environ.get('TERM', '')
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
LRCLIB = os.environ.get('LYRICGLOW_API', 'https://lrclib.net/api')
CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'lyricglow')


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
    req = urllib.request.Request(url, headers={'User-Agent': 'lyricglow/1.1 (terminal lyrics player)'})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def web_lyrics(title, artist, album, length):
    """Ask LRCLIB. Returns (lrc text, note) or None. Raises on network trouble."""
    dur = int(round(length)) if length else None
    hit = lrclib('get', {'track_name': title, 'artist_name': artist, 'album_name': album, 'duration': dur})
    if not hit or not (hit.get('syncedLyrics') or hit.get('plainLyrics') or hit.get('instrumental')):
        found = []
        for t in dict.fromkeys([title, clean_title(title)]):
            found = lrclib('search', {'track_name': t, 'artist_name': artist}) or []
            if found:
                break
        if not found:
            return None
        def score(h):
            off = abs((h.get('duration') or 0) - (length or 0)) if length else 0
            return (not h.get('syncedLyrics'), off > 4, off)
        hit = sorted(found, key=score)[0]
    if hit.get('instrumental') and not hit.get('syncedLyrics'):
        return '', 'instrumental'
    text = hit.get('syncedLyrics') or hit.get('plainLyrics') or ''
    return text, 'lrclib.net'


def find_lyrics(title, artist, album, length, dirs, web=True):
    """Local folders and cache first, then the web. Returns (text, source) or (None, reason)."""
    got = local_lyrics(dirs + [CACHE], title, artist)
    if got:
        return got[0], 'saved file ' + got[1]
    if not web:
        return None, 'no local .lrc file'
    try:
        got = web_lyrics(title, artist, album, length)
    except Exception as e:  # offline, timeout, blocked
        return None, f'could not reach lrclib.net ({type(e).__name__})'
    if not got:
        return None, 'not found on lrclib.net'
    text, src = got
    if text:
        try:
            os.makedirs(CACHE, exist_ok=True)
            with open(os.path.join(CACHE, safe_name(f'{artist} - {title}') + '.lrc'), 'w', encoding='utf-8') as f:
                f.write(f'[ti:{title}]\n[ar:{artist}]\n' + text)
        except OSError:
            pass
    return text, src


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


class Follow:
    """Follows another player (browser, Apple Music web player, Rhythmbox...) through playerctl."""
    FMT = '{{status}}\t{{position}}\t{{mpris:length}}\t{{xesam:title}}\t{{xesam:artist}}\t{{xesam:album}}\t{{playerName}}'

    def __init__(self, player):
        self.base = ['playerctl'] + (['-p', player] if player else [])
        self.pos, self.t0, self.playing, self.length = 0.0, time.monotonic(), False, 0.0
        self.track, self.name, self.alive, self.cmd, self.proc = None, '', False, 'follow', None
        self.stop = False
        threading.Thread(target=self._loop, daemon=True).start()

    def now(self):
        return self.pos + (time.monotonic() - self.t0 if self.playing else 0.0)

    def _loop(self):
        while not self.stop:
            try:
                r = subprocess.run(self.base + ['metadata', '--format', self.FMT],
                                   capture_output=True, text=True, timeout=2)
                f = (r.stdout.rstrip('\n').split('\t') + [''] * 7)[:7] if r.returncode == 0 else None
            except Exception:
                f = None
            if not f or not f[3]:
                self.alive, self.playing = False, False
            else:
                self.alive = True
                st, pos, ln, title, artist, album, name = f
                try:
                    pos = int(float(pos)) / 1e6
                except ValueError:
                    pos = self.now()
                playing = st == 'Playing'
                track = (title, artist, album)
                if track != self.track or playing != self.playing or abs(pos - self.now()) > 0.35:
                    self.pos, self.t0 = pos, time.monotonic()
                self.playing, self.name = playing, name
                try:
                    self.length = int(float(ln)) / 1e6
                except ValueError:
                    self.length = 0.0
                self.track = track
            time.sleep(0.4)

    def _run(self, *a):
        try:
            subprocess.Popen(self.base + list(a), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def play(self):
        self._run('play')
        self.pos, self.t0, self.playing = self.now(), time.monotonic(), True

    def pause(self):
        self._run('pause')
        self.pos, self.playing = self.now(), False

    def seek(self, s, end):
        s = max(0.0, min(s, end) if end else s)
        self._run('position', f'{s:.2f}')
        self.pos, self.t0 = s, time.monotonic()

    def ended(self):
        return False


# ---------- drawing helpers ----------
def fold(s):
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
    ws, _ = word_spans(text)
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


def big_width(w):
    return 2 if w == ' ' else sum(len(FONT[c][0]) + 1 for c in w) - 1


def big_shape(text, width):
    """Large half-block letters, three terminal rows per text row; None if it can't fit."""
    ws = fold(text).split()
    if not ws or any(c not in FONT for w in ws for c in w):
        return None
    rows = wrap_words(ws, width, big_width)
    if rows is None or len(rows) > 3:
        return None
    out = []
    for n, r in enumerate(rows):
        px = [[] for _ in range(6)]  # 5 pixel rows plus an empty one
        owner = []
        for k, i in enumerate(r):
            if k:
                for row in px:
                    row += [False, False]
                owner += [-1, -1]
            for j, ch in enumerate(ws[i]):
                g = FONT[ch]
                if j:
                    for row in px:
                        row.append(False)
                    owner.append(-1)
                for y in range(5):
                    px[y] += [c == '#' for c in g[y]]
                px[5] += [False] * len(g[0])
                owner += [i] * len(g[0])
        if n:
            out.append([])
        for y in (0, 2, 4):
            out.append([(' ▀▄█'[px[y][x] + 2 * px[y + 1][x]], owner[x]) for x in range(len(owner))])
    return out


def mix(a, b, k):
    return (int(a[0] + (b[0] - a[0]) * k), int(a[1] + (b[1] - a[1]) * k), int(a[2] + (b[2] - a[2]) * k))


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
        self.theme = sum(map(ord, self.meta.get('ti', ''))) % len(THEMES)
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

    def length(self):
        if isinstance(self.clock, Follow):
            return self.clock.length or 3600.0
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
        self.theme = sum(map(ord, title)) % len(THEMES)
        self.empty = 'Looking for lyrics…'
        key = (title, artist)

        def work():
            self.pending = (key, find_lyrics(title, artist, album, length, self.dirs, self.web))
        threading.Thread(target=work, daemon=True).start()

    def take(self, text, src):
        meta, lines, synced = parse(text)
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
                self.track = c.track[:2]
                self.lookup(c.track[0], c.track[1], c.track[2], c.length)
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
        elif k in (b'+', b'='):
            self.off = round(self.off + 0.1, 2)
            self.say(f'Lyrics offset {self.off:+.1f}s (lines show earlier)')
        elif k in (b'-', b'_'):
            self.off = round(self.off - 0.1, 2)
            self.say(f'Lyrics offset {self.off:+.1f}s')
        elif k in (b'c', b'C'):
            self.theme = (self.theme + 1) % len(THEMES)
            self.say(f'Colours: {THEMES[self.theme][0]}')
        elif k in (b's', b'S') and self.sync < 0:
            self.start_sync()
        elif k in (b'n', b'N', b'p', b'P') and isinstance(c, Follow):
            c._run('next' if k in b'nN' else 'previous')

    # ----- drawing -----
    def shape(self, i, active, width):
        key = (i, active, width)
        if key not in self.cache:
            t, w = self.lines[i]
            if not w:
                s = [[('●', 0), (' ', -1), (' ', -1), ('●', 1), (' ', -1), (' ', -1), ('●', 2)]]
            else:
                s = (big_shape(w, width) if active else None) or small_shape(w, width)
            self.cache[key] = s
        return self.cache[key]

    def bg_grid(self, W, H, t, BW, BH):
        _, base, pal = THEMES[self.theme]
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
        top, bottom = 2, H - 4
        area = bottom - top

        # which line is current
        act = -1
        for i, (lt0, _) in enumerate(self.lines):
            if lt0 <= lt:
                act = i
            else:
                break
        if act != self.act:
            self.act = act

        # vertical layout
        ys, y = [], 0
        for i in range(len(self.lines)):
            ys.append(y)
            y += len(self.shape(i, i == act, width)) + 1
        target = (ys[max(act, 0)] if ys else 0) - int(area * 0.3)
        if self.scroll is None:
            self.scroll = float(target)
        self.scroll += (target - self.scroll) * 0.22
        if abs(target - self.scroll) < 0.4:
            self.scroll = float(target)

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
                lit_at = [p >= a for a in at]
            else:
                p = (lt - t0) / max(stop - t0, 0.1)
                lit_at = [p > k / 3 + 0.05 for k in range(3)]

        for i, (t0, w) in enumerate(self.lines):
            shp = self.shape(i, i == act, width)
            row0 = top + ys[i] - int(round(self.scroll))
            if row0 + len(shp) < top or row0 > bottom:
                continue
            d = i - act
            base_a = max(0.13, 0.46 - 0.08 * min(abs(d), 4)) * (0.85 if d < 0 else 1)
            if not math.isfinite(t0):
                base_a = 0.6 if i == self.sync else 0.14
            for r, cells_row in enumerate(shp):
                yy = row0 + r
                if not top <= yy < bottom:
                    continue
                for x in range(margin - 2, margin + len(cells_row) + 2):  # keep specks off the words
                    if 0 <= x < W and cells[yy][x] and cells[yy][x][1] < 0.3:
                        cells[yy][x] = None
                fade = min(1.0, (yy - top + 1) / 3, (bottom - yy) / 4)
                for x, (ch, wi) in enumerate(cells_row):
                    if ch == ' ':
                        if cells[yy][margin + x] and cells[yy][margin + x][1] < 0.3:
                            cells[yy][margin + x] = None
                        continue
                    if i == act and lit_at is not None and wi >= 0:
                        a = 1.0 if lit_at[wi] else 0.42
                        if not w and lit_at[wi]:
                            a = 0.75 + 0.25 * math.sin(wall * 3)
                    else:
                        a = base_a
                    put(yy, margin + x, ch, a * fade)

        if not self.lines and self.empty:
            put(top + int(area * 0.3), margin, self.empty[:width], 0.8)

        for yy in (0, H - 3, H - 1):  # no specks on the header, bar or key line
            cells[yy] = [None] * W

        # header
        title = self.meta.get('ti') or 'Untitled'
        artist = self.meta.get('ar') or ''
        put(0, margin, title[:W - 2 * margin], 0.95)
        if artist:
            put(0, margin + len(title) + 2, ('·  ' + artist)[:max(0, W - 2 * margin - len(title) - 2)], 0.55)
        right = THEMES[self.theme][0]
        if self.off:
            right = f'offset {self.off:+.1f}s   ' + right
        if isinstance(self.clock, Follow) and self.clock.name:
            right = f'following {self.clock.name}   ' + right
        if W - margin - len(right) > margin + len(title) + len(artist) + 6:
            put(0, W - margin - len(right), right, 0.4)

        # progress bar
        tl, tr = fmt(t), '-' + fmt(end - t)
        bw = max(4, W - 2 * margin - len(tl) - len(tr) - 4)
        k = 0 if not end else min(1.0, max(0.0, t / end))
        filled = int(k * bw)
        y = H - 3
        put(y, margin, tl, 0.7)
        put(y, margin + len(tl) + 2, '━' * filled, 0.9)
        put(y, margin + len(tl) + 2 + filled, '●' if self.clock.playing else '‖', 1.0)
        put(y, margin + len(tl) + 3 + filled, '─' * max(0, bw - filled - 1), 0.3)
        put(y, W - margin - len(tr), tr, 0.7)

        # bottom line: message, sync prompt or key help
        if self.sync >= 0:
            line = f'Press Enter or space as line {self.sync + 1} of {len(self.lines)} starts   d done   q quit'
            a = 0.95
        elif time.monotonic() < self.msg_until:
            line, a = self.msg, 0.9
        else:
            line = 'space pause   ←/→ seek   ↑/↓ lines   +/- offset   s re-time   c colours   q quit'
            a = 0.42
        put(H - 1, margin, line[:W - 2 * margin], a)

        # build the escape-coded frame
        out = ['\x1b[?2026h\x1b[H']
        for yy in range(H):
            brow, crow = bgc[yy // BH], cells[yy]
            last = None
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
                        fg = mix(bg, WHITE, round(a * 20) / 20)
                        key = (bg, fg)
                    if key != last:
                        out.append(sgr(bg, fg))
                        last = key
                    out.append(ch)
            out.append('\x1b[0m')
            if yy < H - 1:
                out.append('\r\n')
        out.append('\x1b[?2026l')
        return ''.join(out)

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
        sys.exit('lyricglow: run this in a terminal.')
    if o.follow or o.player:
        if not shutil.which('playerctl'):
            sys.exit('lyricglow: follow mode needs playerctl. Install it: sudo apt install playerctl')
        app = App('', None, None, follow=Follow(o.player), dirs=dirs, web=not o.no_web)
        audio = None
    else:
        lyr, audio = pick_files(o.files)
        for p in (lyr, audio):
            if p and not os.path.exists(p):
                sys.exit(f'lyricglow: cannot find {p}')
        text = DEMO
        if lyr:
            with open(lyr, encoding='utf-8', errors='replace') as f:
                text = f.read()
        elif audio:
            title, artist, album = tags(audio)
            print(f'Looking up lyrics for {artist + " - " if artist else ""}{title}…', flush=True)
            text, src = find_lyrics(title, artist, album, probe(audio), dirs, not o.no_web)
            if text is None:
                sys.exit(f'lyricglow: no lyrics ({src}). Put "{os.path.splitext(os.path.basename(audio))[0]}.lrc" '
                         'beside the audio, or pass a .lrc or .txt file too.')
            text = f'[ti:{title}]\n[ar:{artist}]\n' + text
        app = App(text, lyr, audio, dirs=dirs)
        if audio and not lyr and app.sync >= 0:  # web gave untimed lines: space them out
            app.sync = -1
            app.take(text, 'lrclib.net')

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    os.write(1, b'\x1b[?1049h\x1b[?25l\x1b[2J')
    try:
        tty.setcbreak(fd)
        if app.sync < 0 and not isinstance(app.clock, Follow):
            if not audio:
                app.clock.pos = 18.5  # open mid-song so the demo shows off at once
            app.clock.play()
        fps, start = 15, time.monotonic()
        while app.running:
            t0 = time.monotonic()
            W, H = shutil.get_terminal_size((80, 24))
            if W >= 30 and H >= 10:
                app.tick()
                os.write(1, app.frame(W, H, t0 - start).encode())
            else:
                os.write(1, b'\x1b[H\x1b[2J\x1b[0mMake the window bigger')
            wait = max(0.0, 1 / fps - (time.monotonic() - t0))
            if select.select([fd], [], [], wait)[0]:
                app.key(os.read(fd, 64))
    except KeyboardInterrupt:
        pass
    finally:
        if isinstance(app.clock, Follow):
            app.clock.stop = True
        else:
            app.clock.pause()
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        os.write(1, b'\x1b[0m\x1b[?25h\x1b[?1049l')


if __name__ == '__main__':
    main()
