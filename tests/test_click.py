import sys
import unittest
from pathlib import Path
from unittest.mock import patch, call
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))


@unittest.skipUnless(sys.platform == 'win32', 'Windows APIs required')
class ClickTests(unittest.TestCase):
    def exercise(self, is_child):
        import engine
        pid_by_handle = {42: (1, 10), 43: (2, 20)}
        with patch.object(engine, 'window_rect', return_value=(0, 0, 400, 300)), \
             patch.object(engine.win32gui, 'ScreenToClient', side_effect=lambda h, p: p), \
             patch.object(engine.win32gui, 'GetClientRect', return_value=(0, 0, 400, 300)), \
             patch.object(engine.win32gui, 'ChildWindowFromPointEx', side_effect=lambda h, p, f: 43 if h == 42 else 43), \
             patch.object(engine.win32gui, 'IsWindow', return_value=True), \
             patch.object(engine.win32gui, 'IsChild', return_value=is_child), \
             patch.object(engine.win32process, 'GetWindowThreadProcessId', side_effect=lambda h: pid_by_handle[h]), \
             patch.object(engine.win32gui, 'PostMessage') as post, \
             patch.object(engine.time, 'sleep') as sleep:
            if not is_child:
                with self.assertRaises(RuntimeError):
                    engine.click_connect(42, 10, (200, 140), (400, 300), (0, 0, 400, 300))
                post.assert_not_called()
                return
            engine.click_connect(42, 10, (200, 140), (400, 300), (0, 0, 400, 300))
            self.assertEqual([c.args[0] for c in post.call_args_list], [43, 43, 43])
            self.assertEqual([c.args[1] for c in post.call_args_list], [engine.win32con.WM_MOUSEMOVE, engine.win32con.WM_LBUTTONDOWN, engine.win32con.WM_LBUTTONUP])
            sleep.assert_called_once_with(.25)

    def test_valid_child_can_belong_to_another_process(self):
        self.exercise(True)

    def test_not_a_descendant_is_rejected(self):
        self.exercise(False)
