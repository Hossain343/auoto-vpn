"""Keep observation and click errors separate, and don't click after OFF."""
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))


@unittest.skipUnless(sys.platform == 'win32', 'application imports Windows APIs')
class ScanTests(unittest.TestCase):
    def setUp(self):
        import app
        self.app_module = app
        self.app = app.App.__new__(app.App)
        self.app.lock = threading.Lock()
        self.app.active = True
        self.app.generation = 3
        self.app.last_attempt = None
        self.target = (42, 10, (20, 30), (100, 100), (0, 0, 100, 100))

    def test_click_error_does_not_erase_disconnected_status(self):
        from status import State
        with patch.object(self.app_module, 'check_vpn', return_value=(State.DISCONNECTED, 'seen', self.target)), \
             patch.object(self.app_module, 'windows', return_value=[(42, 10, 'Hotspot Shield VPN - Wifi Proxy')]), \
             patch.object(self.app_module, 'click_connect', side_effect=RuntimeError('test failure')):
            state, detail, target = self.app.scan_and_act(3, False)
            self.assertEqual(state, State.DISCONNECTED)
            self.assertIn('test failure', detail)
            self.assertEqual(target, self.target)
            self.assertIsNotNone(self.app.last_attempt)

    def test_inactive_generation_never_clicks(self):
        from status import State
        with patch.object(self.app_module, 'check_vpn', return_value=(State.DISCONNECTED, 'seen', self.target)), \
             patch.object(self.app_module, 'click_connect') as click:
            self.app.active = False
            self.app.scan_and_act(3, False)
            self.app.active = True
            self.app.scan_and_act(2, False)
            click.assert_not_called()

    def test_reading_error_is_unknown(self):
        from status import State
        with patch.object(self.app_module, 'check_vpn', side_effect=RuntimeError('OCR failed')):
            state, detail, target = self.app.scan_and_act(3, False)
            self.assertEqual(state, State.UNKNOWN)
            self.assertIn('OCR failed', detail)
            self.assertIsNone(target)
