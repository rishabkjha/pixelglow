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


class Hinglish(unittest.TestCase):
    def test_samples(self):
        for dv, want in [('हम भी बैठे खेले-खिलाए', 'ham bhi baithe khele-khilaaye'),
                         ('मौत भी नंगा नाच नचाए', 'maut bhi nanga naach nachaaye'),
                         ('जनम से जाति समझना', 'janam se jaati samajhna')]:
            self.assertEqual(P.hinglish(dv), want)


if __name__ == '__main__':
    unittest.main(verbosity=2)
