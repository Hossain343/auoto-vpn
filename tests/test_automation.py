import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from automation import connect_point, next_delay, parse_interval, retry_due
from status import State


class AutomationTests(unittest.TestCase):
    def test_connect_point_matches_example_and_checks_location(self):
        point = connect_point([('Connect', 524, 484, 615, 504)], 1138, 745)
        self.assertEqual(point, (570, 365))
        for lines in [[], [('Connect', 5, 5, 90, 40)], [('Connecting', 524, 484, 615, 504)], [('Connect', 524, 484, 615, 504), ('Connect', 524, 484, 615, 504)]]:
            self.assertIsNone(connect_point(lines, 1138, 745))

    def test_only_disconnected_with_button_and_cooldown(self):
        point = (100, 100)
        self.assertTrue(retry_due(State.DISCONNECTED, point, 10, None))
        self.assertFalse(retry_due(State.DISCONNECTED, point, 12.99, 10))
        self.assertTrue(retry_due(State.DISCONNECTED, point, 13, 10))
        self.assertFalse(retry_due(State.DISCONNECTED, point, 13.99, 10, 4))
        self.assertTrue(retry_due(State.DISCONNECTED, point, 14, 10, 4))
        self.assertFalse(retry_due(State.DISCONNECTED, None, 100, None))
        for state in (State.CONNECTED, State.CONNECTING, State.DISCONNECTING, State.UNKNOWN):
            self.assertFalse(retry_due(state, point, 100, 10))

    def test_retry_schedule(self):
        self.assertEqual(next_delay(20, State.DISCONNECTED, (1, 1), 101, 100), 2)
        self.assertEqual(next_delay(20, State.DISCONNECTED, (1, 1), 101, 100, 7), 6)
        self.assertEqual(next_delay(20, State.DISCONNECTED, (1, 1), 110, 100, 7), .1)
        self.assertEqual(next_delay(2, State.DISCONNECTED, (1, 1), 101, 100), 2)
        self.assertEqual(next_delay(20, State.CONNECTING, None, 101, 100), 20)
        self.assertEqual(next_delay(20, State.DISCONNECTED, None, 101, 100), 20)

    def test_interval_bounds(self):
        self.assertEqual(parse_interval('5'), 5)
        self.assertEqual(parse_interval('1.5'), 1.5)
        for value in ('', 'abc', 'nan', 'inf', '-1', '0.25', '3601'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_interval(value)
