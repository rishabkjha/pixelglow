"""Tests for pixelglow's player backends and title cleanup, with each platform's output faked,
so the Windows and macOS code can be checked on any machine.  Run: python3 test_pixelglow.py"""
import asyncio, datetime, json, os, sys, types, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixelglow as P


class Proc:
    def __init__(self, out):
        self.stdout, self.returncode = out, 0


class TidyTrack(unittest.TestCase):
    def test_youtube(self):
        cases = {
            ('Seedhe Maut - KODAK (Official Music Video)', 'Seedhe Maut'): ('KODAK', 'Seedhe Maut'),
            ('The Neighbourhood - Sweater Weather (Official Video)', 'TheNeighbourhoodVEVO'):
                ('Sweater Weather', 'The Neighbourhood'),
            ('Daddy Issues', 'The Neighbourhood - Topic'): ('Daddy Issues', 'The Neighbourhood'),
            ('Tum Hi Ho [Lyric Video] | Aashiqui 2 | Arijit Singh', 'T-Series'): ('Tum Hi Ho', 'T-Series'),
            ('Blinding Lights (Lyrics)', 'The Weeknd'): ('Blinding Lights', 'The Weeknd'),
            ('Song ft. Someone', 'Artist'): ('Song', 'Artist'),
            ('Lavender Sunflower', 'Tory Lanez'): ('Lavender Sunflower', 'Tory Lanez'),
            ('Here Comes the Sun - Remastered 2009', 'The Beatles'): ('Here Comes the Sun - Remastered 2009', 'The Beatles'),
        }
        for (t, a), want in cases.items():
            self.assertEqual(P.tidy_track(t, a), want, t)


class Playerctl(unittest.TestCase):
    def rows(self, *rows):
        return Proc('\n'.join('\t'.join(r) for r in rows) + '\n')

    def test_picks_playing_spotify_first(self):
        with mock.patch.object(P.shutil, 'which', return_value='/usr/bin/playerctl'):
            src = P.PlayerctlSource()
        out = self.rows(
            ['brave', 'Playing', '1000000', '200000000', 'A', 'X', 'Al', '', 'brave.instance1'],
            ['spotify', 'Playing', '5000000', '180000000', 'B', 'Y', 'Bl', 'https://i.scdn.co/image/x', 'spotify'],
            ['firefox', 'Paused', '0', '100000000', 'C', 'Z', '', '', 'firefox.instance2'])
        with mock.patch.object(P.subprocess, 'run', return_value=out):
            f = src.snapshot('')
        self.assertEqual((f['title'], f['name'], f['pos'], f['length'], f['playing']), ('B', 'spotify', 5.0, 180.0, True))
        self.assertEqual(f['art'], 'https://i.scdn.co/image/x')

    def test_player_filter(self):
        with mock.patch.object(P.shutil, 'which', return_value='/usr/bin/playerctl'):
            src = P.PlayerctlSource()
        out = self.rows(['brave', 'Paused', '0', '1', 'A', 'X', '', '', 'brave.instance1'],
                        ['spotify', 'Playing', '0', '1', 'B', 'Y', '', '', 'spotify'])
        with mock.patch.object(P.subprocess, 'run', return_value=out):
            self.assertEqual(src.snapshot('brave')['title'], 'A')


class Mac(unittest.TestCase):
    def test_media_control(self):
        with mock.patch.object(P.shutil, 'which', side_effect=lambda n: '/opt/homebrew/bin/media-control' if n == 'media-control' else None):
            src = P.MacSource()
        now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=2)
        d = {'bundleIdentifier': 'com.google.Chrome', 'playing': True, 'title': 'KODAK', 'artist': 'Seedhe Maut',
             'album': 'KODAK - EP', 'duration': 363.2, 'elapsedTime': 10.0,
             'timestamp': now.isoformat().replace('+00:00', 'Z'), 'artworkData': 'aGVsbG8='}
        with mock.patch.object(P.subprocess, 'run', return_value=Proc(json.dumps(d))):
            f = src.snapshot('')
        self.assertEqual((f['title'], f['name'], f['length']), ('KODAK', 'chrome', 363.2))
        self.assertAlmostEqual(f['pos'], 12.0, delta=0.5)
        self.assertTrue(f['art'].startswith('file://'))

    def test_applescript(self):
        with mock.patch.object(P.shutil, 'which', side_effect=lambda n: '/usr/bin/osascript' if n == 'osascript' else None):
            src = P.MacSource()
        out = Proc('Spotify\tpaused\t3,5\t200.0\tA\tX\tAl\thttps://i.scdn.co/a\n'
                   'Music\tplaying\t42.25\t180.5\tB\tY\tBl\t\n')
        with mock.patch.object(P.subprocess, 'run', return_value=out) as run:
            f = src.snapshot('')
            self.assertEqual((f['title'], f['name'], f['pos'], f['playing']), ('B', 'music', 42.25, True))
            src.control('next')
            self.assertIn('tell application "Music" to next track', run.call_args[0][0][-1])
        with mock.patch.object(P.subprocess, 'run', return_value=out):
            self.assertEqual(src.snapshot('spotify')['pos'], 3.5)


class Windows(unittest.TestCase):
    def fake_winrt(self):
        """A stand-in for the pywinrt modules with one Spotify and one Edge session."""
        td = datetime.timedelta

        class Session:
            def __init__(self, app, status, title, pos):
                self.source_app_user_model_id, self.status, self.title, self.p = app, status, title, pos
                self.calls = []

            def get_playback_info(self):
                return types.SimpleNamespace(playback_status=self.status)

            async def try_get_media_properties_async(self):
                return types.SimpleNamespace(title=self.title, artist='Artist', album_title='Album', thumbnail=None)

            def get_timeline_properties(self):
                return types.SimpleNamespace(position=td(seconds=self.p), start_time=td(0), end_time=td(seconds=200),
                                             last_updated_time=datetime.datetime.now(datetime.timezone.utc))

            async def try_skip_next_async(self):
                self.calls.append('next')

            async def try_change_playback_position_async(self, ticks):
                self.calls.append(ticks)

        sessions = [Session('MSEdge', 5, 'Paused tab', 3), Session('Spotify.exe', 4, 'Playing song', 30)]

        class Manager:
            @staticmethod
            async def request_async():
                return types.SimpleNamespace(get_sessions=lambda: sessions)

        mods = {n: types.ModuleType(n) for n in ('winrt', 'winrt.windows', 'winrt.windows.media',
                                                  'winrt.windows.media.control')}
        mods['winrt.windows.media.control'].GlobalSystemMediaTransportControlsSessionManager = Manager
        return mods, sessions

    def test_gsmtc(self):
        mods, sessions = self.fake_winrt()
        with mock.patch.dict(sys.modules, mods):
            src = P.WindowsSource()
            f = src.snapshot('')
            self.assertEqual((f['title'], f['name'], f['length'], f['playing']), ('Playing song', 'spotify', 200.0, True))
            self.assertAlmostEqual(f['pos'], 30.0, delta=0.5)
            src.control('next')
            src.control('position', 12.5)
            self.assertEqual(sessions[1].calls, ['next', 125000000])
            self.assertEqual(src.snapshot('msedge')['title'], 'Paused tab')

    def test_missing_winrt(self):
        with mock.patch.dict(sys.modules, {'winrt': None, 'winsdk': None}):
            with self.assertRaises(RuntimeError):
                P.WindowsSource()


DUMPSYS = """MEDIA SESSION SERVICE (dumpsys media_session)
  Sessions Stack - have 2 sessions:
    com.google.android.youtube/YouTube (userId=0)
      ownerPid=4321, ownerUid=10150, userId=0
      package=com.google.android.youtube
      active=true
      state=PlaybackState {state=2, position=5000, buffered position=0, speed=0.0, updated=1000000, actions=1, custom actions=[], active item id=-1, error=null}
      metadata: size=7, description=Some video, Some channel, null
    com.spotify.music/spotify-media-session (userId=0)
      ownerPid=1234, ownerUid=10140, userId=0
      package=com.spotify.music
      active=true
      state=PlaybackState {state=3, position=81264, buffered position=0, speed=1.0, updated=%d, actions=1, custom actions=[], active item id=-1, error=null}
      metadata: size=12, description=KODAK, Seedhe Maut, KODAK - EP
"""


class Android(unittest.TestCase):
    def test_dumpsys(self):
        src = P.AndroidSource.__new__(P.AndroidSource)
        src.run, src.cur, src.mode = ['rish', '-c'], None, 'shell'
        now = P.AndroidSource.boot_ms()
        with mock.patch.object(P.subprocess, 'run', return_value=Proc(DUMPSYS % int(now - 2000))) as run:
            f = src.snapshot('')
            self.assertEqual((f['title'], f['artist'], f['album'], f['name'], f['playing']),
                             ('KODAK', 'Seedhe Maut', 'KODAK - EP', 'music', True))
            self.assertAlmostEqual(f['pos'], 83.26, delta=0.3)
            src.control('next')
            self.assertEqual(run.call_args[0][0], ['rish', '-c', 'cmd media_session dispatch next'])
            self.assertEqual(src.snapshot('youtube')['title'], 'Some video')

    def test_notifications(self):
        src = P.AndroidSource.__new__(P.AndroidSource)
        src.run, src.cur, src.mode, src.last, src.last_at, src.track_at = None, None, 'notify', None, 0.0, 0.0
        ns = [{'packageName': 'com.whatsapp', 'title': 'Mom', 'content': 'hi'},
              {'packageName': 'com.spotify.music', 'title': 'Swah!', 'content': 'Seedhe Maut & Badshah'}]
        with mock.patch.object(P.subprocess, 'run', return_value=Proc(json.dumps(ns))):
            f = src.snapshot('')
        self.assertEqual((f['title'], f['artist'], f['approx']), ('Swah!', 'Seedhe Maut & Badshah', True))
        self.assertLess(f['pos'], 0.5)

    def test_narrow_screen(self):
        app = P.App(P.DEMO, None, None)
        for k in range(40):
            app.clock.pos = 25 + k / 15
            app.frame(48, 30, k / 15)
        self.assertLessEqual(len([i for i in app.lay if i != app.act]), 3)


class TermuxInstaller(unittest.TestCase):
    def test_shortcut_with_logo(self):
        """Runs install-termux.sh with a fake HOME and PREFIX (pkg stubbed out)."""
        import stat, subprocess, tempfile
        here = os.path.dirname(os.path.abspath(__file__))
        with tempfile.TemporaryDirectory() as tmp:
            home, prefix, stubs = (os.path.join(tmp, d) for d in ('home', 'usr', 'stubs'))
            for d in (home, os.path.join(prefix, 'bin'), stubs):
                os.makedirs(d)
            with open(os.path.join(stubs, 'pkg'), 'w') as f:
                f.write('#!/bin/sh\nexit 0\n')
            os.chmod(os.path.join(stubs, 'pkg'), 0o755)
            env = dict(os.environ, HOME=home, PREFIX=prefix, PATH=stubs + os.pathsep + os.environ['PATH'])
            r = subprocess.run(['sh', os.path.join(here, 'install-termux.sh')], env=env,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            sc = os.path.join(home, '.shortcuts')
            icon = os.path.join(sc, 'icons', 'pixelglow.png')
            with open(os.path.join(sc, 'pixelglow')) as f:
                script = f.read()
            self.assertIn(os.path.join(prefix, 'bin', 'pixelglow') + ' --follow', script)
            self.assertTrue(script.startswith('#!/data/data/com.termux/files/usr/bin/'))
            with open(os.path.join(prefix, 'bin', 'pixelglow'), encoding='utf-8') as f:
                self.assertEqual(f.readline(), f'#!{prefix}/bin/python3\n')  # no /usr/bin/env on Android
            with open(icon, 'rb') as f:
                self.assertEqual(f.read(8), b'\x89PNG\r\n\x1a\n')
            for path, mode in ((sc, 0o700), (os.path.join(sc, 'icons'), 0o700), (os.path.join(sc, 'pixelglow'), 0o700)):
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), mode, path)
            dyn = os.path.join(home, '.termux', 'widget', 'dynamic_shortcuts', 'pixelglow')
            with open(dyn) as f:
                self.assertEqual(f.read(), script)
            self.assertTrue(os.access(dyn, os.X_OK))
            self.assertFalse(os.path.isdir(os.path.join(sc, 'tasks')))  # a foreground shortcut


class Hinglish(unittest.TestCase):
    def test_samples(self):
        for dv, want in [('हम भी बैठे खेले-खिलाए', 'ham bhi baithe khele-khilaaye'),
                         ('मौत भी नंगा नाच नचाए', 'maut bhi nanga naach nachaaye'),
                         ('जनम से जाति समझना', 'janam se jaati samajhna')]:
            self.assertEqual(P.hinglish(dv), want)


if __name__ == '__main__':
    unittest.main(verbosity=2)
