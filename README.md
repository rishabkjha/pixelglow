# pixelglow

Synced lyrics in your terminal, drawn with text characters only: a big pixel-font
current line in the centre with a glow and shadow, the lines around it scattered in a
smaller pixel font, over a slowly drifting backdrop coloured from the album art.

It can follow whatever is playing in your browser or music app (Apple Music web
player, Spotify web, YouTube Music, Rhythmbox…) through MPRIS, or play a local audio file
itself.

## Install

Needs Python 3 (standard library only) and, depending on what you use:

```bash
sudo apt install playerctl mpv ffmpeg
```

- `playerctl`: follow mode
- `mpv` (or `ffplay`): playing local audio files
- `ffmpeg`: reading cover art colours (Pillow is used instead if installed)

## Usage

```bash
python3 pixelglow.py --follow                 # follow what is playing and fetch its lyrics
python3 pixelglow.py --follow --player brave  # follow only one player (see: playerctl -l)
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
| + / - | shift lyrics earlier / later |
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

Lyrics found online are cached in `~/.cache/pixelglow`.

Looks best in a truecolor terminal such as GNOME Terminal.
