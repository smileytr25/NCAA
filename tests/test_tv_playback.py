import unittest

from utility import tv_playback

DUMP = """101871.92 120268.23
    topResumedActivity=ActivityRecord{a5f6c1 u0 com.cbs.ott/com.paramount.android.pplus.player.tv.impl.integration.ui.VideoPlayerActivity t1058}
7 sessions listeners.
      package=com.netflix.ninja
      active=true
      state=PlaybackState {state=PAUSED(2), position=5000, buffered position=0, speed=0.0, updated=101000000, actions=0, custom actions=[], active item id=-1, error=null}
      package=com.cbs.ott
      active=true
      state=PlaybackState {state=PLAYING(3), position=1564, buffered position=0, speed=1.0, updated=101824460, actions=879, custom actions=[], active item id=-1, error=null}
      package=com.android.bluetooth
      active=false
      state=PlaybackState {state=ERROR(7), position=0, buffered position=0, speed=0.0, updated=99513607, actions=0, custom actions=[], active item id=-1, error=Bluetooth audio disconnected}
"""


class TvPlaybackTests(unittest.TestCase):
    def test_follows_the_app_in_front_and_runs_its_position_on(self):
        state = tv_playback.parse(DUMP, 1_000_000)
        self.assertEqual((state['package'], state['state'], state['speed'], state['at']), ('com.cbs.ott', 'PLAYING', 1.0, 1_000_000))
        self.assertEqual(state['position'], 1564 + (101871920 - 101824460))  # published at 1.564s, 47.46s ago

    def test_a_paused_player_stays_put_and_nothing_playing_is_none(self):
        paused = DUMP.replace('com.cbs.ott/', 'com.netflix.ninja/')
        state = tv_playback.parse(paused, 5)
        self.assertEqual((state['package'], state['position'], state['speed']), ('com.netflix.ninja', 5000, 0.0))
        self.assertIsNone(tv_playback.parse(DUMP.replace('active=true', 'active=false'), 5))
        self.assertIsNone(tv_playback.parse('', 5))

    def test_reads_are_cached_and_a_silent_tv_is_none(self):
        calls = []

        class Tv:
            def __init__(self, host):
                pass

            def call(self, *args, timeout=None):
                calls.append(args)
                return DUMP
        tv_playback._cache.clear()
        clock = iter([100.0, 100.2, 100.5]).__next__
        self.assertEqual(tv_playback.read('tv', make_tv=Tv, clock=clock)['package'], 'com.cbs.ott')
        self.assertEqual(tv_playback.read('tv', make_tv=Tv, clock=clock)['package'], 'com.cbs.ott')
        self.assertEqual(len(calls), 1)
        tv_playback._cache.clear()

        class Off(Tv):
            def call(self, *args, timeout=None):
                raise OSError('gone')
        self.assertIsNone(tv_playback.read('tv2', make_tv=Off, clock=iter([1.0, 1.1]).__next__))


if __name__ == '__main__':
    unittest.main()
