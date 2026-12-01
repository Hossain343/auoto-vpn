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
        self.app.retry_interval = 3.0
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

    def test_screenshot_through_ocr_and_click_decision(self):
        from PIL import Image
        from status import State
        image = Image.new('RGB', (1134, 744), '#001633')
        with Image.open(Path(__file__).parent / 'fixtures' / 'disconnected-new.png') as crop:
            image.paste(crop, (461, 241))
        item = (42, 10, 'Hotspot Shield VPN - Wifi Proxy')
        with patch.object(self.app_module, 'windows', return_value=[item]), \
             patch.object(self.app_module, 'capture_window_snapshot', return_value=(image, (0, 0, 1134, 744))), \
             patch.object(self.app_module, 'click_connect') as click:
            state, detail, target = self.app.scan_and_act(3, False)
            self.assertEqual(state, State.DISCONNECTED)
            click.assert_called_once()
            point = click.call_args.args[2]
            self.assertLess((point[0] - 568)**2 + (point[1] - 356)**2, 55**2, point)
            self.assertIsNotNone(target)

    def test_cancel_via_ocr_does_not_click(self):
        from PIL import Image
        from status import State
        image = Image.new('RGB', (1000, 700), 'white')
        item = (42, 10, 'Hotspot Shield VPN - Wifi Proxy')
        lines = [('Cancel', 200, 300, 260, 325), ('Connect', 200, 400, 260, 425)]
        with patch.object(self.app_module, 'windows', return_value=[item]), \
             patch.object(self.app_module, 'capture_window_snapshot', return_value=(image, (0, 0, 1000, 700))), \
             patch.object(self.app_module, 'recognize_lines', return_value=lines), \
             patch.object(self.app_module, 'click_connect') as click:
            state, _, target = self.app.scan_and_act(3, False)
            self.assertEqual(state, State.CONNECTING)
            self.assertIsNone(target)
            click.assert_not_called()

    def test_repeat_click_after_configured_delay_only_if_still_disconnected(self):
        from status import State
        clock = [100.0]
        with patch.object(self.app_module, 'check_vpn', return_value=(State.DISCONNECTED, 'seen', self.target)) as check, \
             patch.object(self.app_module, 'windows', return_value=[(42, 10, 'Hotspot Shield VPN - Wifi Proxy')]), \
             patch.object(self.app_module, 'click_connect') as click, \
             patch.object(self.app_module.time, 'monotonic', side_effect=lambda: clock[0]):
            self.app.scan_and_act(3, False)
            self.assertEqual(click.call_count, 1)
            clock[0] = 102.99
            self.app.scan_and_act(3, False)
            self.assertEqual(click.call_count, 1)
            clock[0] = 103.0
            self.app.scan_and_act(3, False)
            self.assertEqual(click.call_count, 2)
            clock[0] = 110.0
            check.return_value = (State.CONNECTING, 'Cancel', None)
            self.app.scan_and_act(3, False)
            self.assertEqual(click.call_count, 2)
