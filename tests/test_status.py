import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from status import State, classify, target_windows


class StatusTests(unittest.TestCase):
    def test_screenshot_connected(self):
        self.assertEqual(classify('Hotspot Shield VPN - Wifi Proxy\n01:36:59\nStop\nDownloaded, MB\nUploaded, MB\nVirtual Address\nHome'), State.CONNECTED)

    def test_screenshot_disconnecting(self):
        self.assertEqual(classify('Hotspot Shield VPN - Wifi Proxy\nDisconnecting\nHow was your connection?'), State.DISCONNECTING)

    def test_screenshot_disconnected(self):
        self.assertEqual(classify('Hotspot Shield VPN - Wifi Proxy\nConnect\nHow was your connection?'), State.DISCONNECTED)

    def test_connecting_and_explicit_words(self):
        for text, state in [('Connecting', State.CONNECTING), ('Connected', State.CONNECTED), ('Disconnected', State.DISCONNECTED), ('CONNECT', State.DISCONNECTED), ('STOP', State.CONNECTED)]:
            with self.subTest(text=text):
                self.assertEqual(classify(text), state)

    def test_cancel_means_connecting_and_suppresses_connect(self):
        for text in ['Cancel', 'CANCEL', 'Connect\nCancel', 'Stop\nCancel']:
            with self.subTest(text=text):
                self.assertEqual(classify(text), State.CONNECTING)
        self.assertEqual(classify('Disconnecting\nCancel'), State.DISCONNECTING)
        self.assertEqual(classify('cancellation'), State.UNKNOWN)

    def test_spaced_transition_ocr(self):
        for text, expected in [('Con necting...', State.CONNECTING), ('D i s c o n n e c t i n g', State.DISCONNECTING), ('CONNECT-ING', State.CONNECTING), ('connection', State.UNKNOWN)]:
            with self.subTest(text=text):
                self.assertEqual(classify(text), expected)

    def test_transition_wins_over_other_controls(self):
        self.assertEqual(classify('Connecting\nStop'), State.CONNECTING)
        self.assertEqual(classify('Disconnecting\nConnect'), State.DISCONNECTING)

    def test_unknown_not_a_guess(self):
        for text in ['', 'Home\nconnection failed', 'Connect\nStop', 'Connected\nDisconnected', 'Connecting\nDisconnecting', 'reconnect stopover']:
            with self.subTest(text=text):
                self.assertEqual(classify(text), State.UNKNOWN)

    def test_window_matching(self):
        items = [(1, 10, 'Hotspot Shield VPN - Wifi Proxy'), (2, 20, 'Hotspot Shield'), (3, 30, 'About Hotspot Shield - Browser'), (4, 40, 'My Hotspot Shield notes')]
        self.assertEqual(target_windows(items), items[:1])
        self.assertEqual(target_windows(items[1:]), [items[1]])
        others = [(5, 50, 'Hotspot Shield | وضعیت اتصال'), (6, 60, 'Hotspot Shield - VPN Status Monitor'), (7, 70, 'VPN Status Monitor | وضعیت اتصال')]
        self.assertEqual(target_windows(others), [])
        self.assertEqual(target_windows(items[:1] + others), items[:1])
        self.assertEqual(target_windows([items[0], (8, 80, 'Hotspot Shield VPN - Wifi Proxy')]), [items[0], (8, 80, 'Hotspot Shield VPN - Wifi Proxy')])
        self.assertEqual(target_windows([]), [])


if __name__ == '__main__':
    unittest.main()
