# pixelglow

Synced lyrics in your terminal, drawn with text characters only: a big pixel-font
current line in the centre with a glow and shadow, the lines around it scattered in a
smaller pixel font, over a slowly drifting backdrop coloured from the album art.

It follows whatever is playing: the Spotify app, YouTube, YouTube Music, Amazon Music
or Apple Music in a browser, or their desktop apps, on Linux, Windows 11 and macOS. It can
also play a local audio file itself. YouTube titles such as "Artist - Song (Official
Video)" are cleaned up before the lyrics are looked up.

## Install

Needs Python 3.10+ (standard library only), plus a little per system.

### Linux

```bash
sudo apt install playerctl mpv ffmpeg
```

`playerctl` reads what any player is playing (MPRIS); when several play at once, the
Spotify app comes first, then browsers. `--player NAME` picks one (see `playerctl -l`).

### Windows 11 (untested on real hardware)

```powershell
pip install winrt-runtime winrt-Windows.Media.Control winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Storage.Streams
```

Run it in Windows Terminal (`python pixelglow.py --follow`). It reads the system media
controls, the same ones the volume flyout shows: the Spotify, Amazon Music and Apple Music
apps, and YouTube / YouTube Music / Amazon Music tabs in Edge, Chrome or Firefox.
`--player spotify` or `--player msedge` picks one.

### macOS (untested on real hardware)

Spotify and the Music app work as they are (macOS asks once to allow your terminal to
control them). For players in a browser (YouTube, YouTube Music, Amazon Music):

```bash
brew install media-control
```

Use iTerm2, WezTerm, kitty or Ghostty for full colour; Terminal.app works with 256 colours.

### Find it in your app search

Each installer adds pixelglow to the system's app search with its icon, plus a
`pixelglow` command:

| System | Run from this folder | Where it shows up |
| --- | --- | --- |
| Linux | `./install-linux.sh` | Activities / app search, `pixelglow --follow` |
| Windows 11 (untested) | `powershell -ExecutionPolicy Bypass -File install-windows.ps1` | Start menu search; asks before installing the Python packages |
| macOS (untested) | `sh install-macos.sh` | Spotlight and Launchpad (`~/Applications/pixelglow.app`) |
| Android / Termux | `sh install-termux.sh` | the `pixelglow` command, and a Termux:Widget home-screen shortcut |

### The big lyric font

The current line is drawn with a real bold font (Noto Sans Bold via `fc-match` on Linux; Segoe UI or Arial Bold on Windows and macOS),
rendered by Pillow and turned into block pixels. Without Pillow (`pip install pillow`,
or `sudo apt install python3-pil`) or a font, it falls back to the built-in 3x5 pixel font,
which works everywhere.

### Android, in Termux (installed and run on one phone; exact sync untested)

1. Install **Termux** and **Termux:API** from [F-Droid](https://f-droid.org) (not the Play
   Store versions); **Termux:Widget** too if you want a home-screen shortcut.
2. Give Termux:API notification access: Settings › Apps › Special access ›
   Notification access › Termux:API.
3. In Termux:

   ```bash
   pkg upgrade -y   # skipping this can break git ("libcrypto.so not found")
   pkg install git
   git clone https://github.com/rishabkjha/pixelglow && cd pixelglow
   sh install-termux.sh
   pixelglow --follow
   ```

How it knows what's playing:

- **Basic, works as above:** reads the media notification of Spotify, YouTube Music,
  YouTube, Amazon Music, Apple Music, JioSaavn and others. Android doesn't share the
  position this way, so timing is estimated from when the song started; it shows
  "approximate timing", and `[` / `]` nudge the lyrics into place.
- **Exact sync:** with shell rights, pixelglow reads Android's media sessions (title, artist,
  play/pause and the exact position) and can play, pause and skip. Any one of these works:
  [Shizuku](https://shizuku.rikka.app) started over Wireless debugging, with its `rish`
  exported to Termux; root (`su`); or Termux connected to the phone's own wireless debugging
  (`pkg install android-tools`, then `adb pair` and `adb connect` to `localhost`).

**Home-screen icon with the pixelglow logo:** with Termux:Widget installed, long-press the
home screen › Widgets › Termux:Widget › **Termux shortcut** (the 1×1 one), and pick
`pixelglow`. The installer puts the logo in `~/.shortcuts/icons/`, so that shortcut shows it
(the bigger list widget shows names only). If your phone doesn't offer the 1×1 one, open the
Termux:Widget app, tap **CREATE SHORTCUTS**, then long-press the Termux:Widget app icon and
drag `pixelglow` to the home screen. On Android 12 and later, if tapping it does
nothing, allow Termux "Display over other apps" in Android's settings.
After updating (`git pull`), run `sh install-termux.sh` again.

Turn the phone sideways for bigger lyrics; in portrait the current line wraps to more rows
and fewer lines float around it. The installer adds extra keys (`[ ] - + ↑ ← ↓ → space n p
c q`) to Termux's key bar.

### Optional, everywhere

- `mpv` (or `ffplay`): playing local audio files
- `ffmpeg` or Pillow: album colours from the cover art

## Usage

```bash
python3 pixelglow.py --follow                 # follow what is playing and fetch its lyrics
python3 pixelglow.py --follow --player spotify # follow only one player
python3 pixelglow.py song.mp3                 # play a song, lyrics from song.lrc or online
python3 pixelglow.py song.mp3 song.lrc        # play a song with its timed lyrics
python3 pixelglow.py song.mp3 words.txt       # untimed lyrics: tap to time them
python3 pixelglow.py                          # demo on a silent clock
```

Options: `--lyrics-dir DIR` (your own `Artist - Title.lrc` files, default `~/Music/lyrics`),
`--no-web` (never look lyrics up online).

### Keys

| Key | Action |
| --- | --- |
| space | pause / play |
| ← / → | seek 5 s |
| ↑ / ↓ | previous / next line |
| + / - or ] / [ | shift lyrics earlier / later |
| s | re-time the lyrics by tapping |
| c | cycle colours (album colours, then built-in themes) |
| n / p | next / previous track (follow mode) |
| q | quit |

## Lyrics sources

1. Your own `.lrc` files in `--lyrics-dir`.
2. [LRCLIB](https://lrclib.net): picks the version whose length matches the song,
   since the same song is often listed as an album cut and a longer video cut.
3. NetEase Cloud Music, when LRCLIB has nothing, only untimed lyrics, or no version
   of the right length (it covers many live versions).

Hindi lines in Devanagari are shown in English letters (Hinglish), the way lyrics are
usually typed, so they can use the pixel font. Other scripts are drawn with a system
font (needs Pillow) and turned into the same block pixels.

Lyrics found online are cached in `~/.cache/pixelglow` (`%LOCALAPPDATA%\pixelglow` on
Windows, `~/Library/Caches/pixelglow` on macOS).

## Tests

```bash
python3 test_pixelglow.py
```

They fake each system's player output, so the Windows and macOS code is checked on any machine.

