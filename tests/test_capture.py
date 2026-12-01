"""Exercise the graphics-capture lifecycle and PrintWindow fallback with mocks."""
import sys
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))


@unittest.skipUnless(sys.platform == 'win32', 'capture dependencies require Windows')
class CaptureTests(unittest.TestCase):
    def test_covered_window_uses_graphics_capture(self):
        import engine
        image = Mock()
        image.getextrema.return_value = ((10, 200), (10, 200), (10, 200))
        with patch.object(engine.win32gui, 'IsWindow', return_value=True), \
             patch.object(engine.win32gui, 'IsIconic', return_value=False), \
             patch.object(engine.win32process, 'GetWindowThreadProcessId', return_value=(1, 10)), \
             patch.object(engine, 'capture_graphics', return_value=image) as graphics, \
             patch.object(engine, 'capture_print_window') as legacy:
            self.assertIs(engine.capture_window(42, 10), image)
            graphics.assert_called_once_with(42)
            legacy.assert_not_called()

    def test_fallback_only_when_graphics_capture_fails(self):
        import engine
        image = object()
        with patch.object(engine.win32gui, 'IsWindow', return_value=True), \
             patch.object(engine.win32gui, 'IsIconic', return_value=False), \
             patch.object(engine.win32process, 'GetWindowThreadProcessId', return_value=(1, 10)), \
             patch.object(engine, 'capture_graphics', side_effect=RuntimeError('unavailable')), \
             patch.object(engine, 'capture_print_window', return_value=image):
            self.assertIs(engine.capture_window(42, 10), image)

    def test_minimized_is_not_treated_as_disconnected(self):
        import engine
        with patch.object(engine.win32gui, 'IsWindow', return_value=True), \
             patch.object(engine.win32gui, 'IsIconic', return_value=True), \
             patch.object(engine.win32process, 'GetWindowThreadProcessId', return_value=(1, 10)), \
             patch.object(engine, 'capture_graphics') as graphics:
            with self.assertRaises(RuntimeError):
                engine.capture_window(42, 10)
            graphics.assert_not_called()

    def test_minimized_restore_requires_opt_in(self):
        import engine
        image = Mock()
        image.getextrema.return_value = ((10, 200), (10, 200), (10, 200))
        with patch.object(engine.win32gui, 'IsWindow', return_value=True), \
             patch.object(engine.win32gui, 'IsIconic', return_value=True), \
             patch.object(engine.win32process, 'GetWindowThreadProcessId', return_value=(1, 10)), \
             patch.object(engine, 'capture_graphics', return_value=image), \
             patch.object(engine, 'restore_in_background') as restore:
            self.assertIs(engine.capture_window(42, 10, restore_minimized=True), image)
            restore.assert_called_once_with(42)

    def test_snapshot_rejects_window_move_during_capture(self):
        import engine
        with patch.object(engine.win32gui, 'IsWindow', return_value=True), \
             patch.object(engine.win32gui, 'IsIconic', return_value=False), \
             patch.object(engine.win32process, 'GetWindowThreadProcessId', return_value=(1, 10)), \
             patch.object(engine, 'window_rect', side_effect=[(0, 0, 100, 100), (10, 0, 110, 100)]), \
             patch.object(engine, 'capture_window', return_value=object()):
            with self.assertRaises(RuntimeError):
                engine.capture_window_snapshot(42, 10)
