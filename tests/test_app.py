import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from app import App


class ScheduleTests(unittest.TestCase):
    def test_old_schedule_is_discarded(self):
        class Fake:
            active = True
            generation = 4
            calls = 0
            def schedule(self):
                self.calls += 1
        fake = Fake()
        stale = App.schedule_guarded(fake, 3)
        current = App.schedule_guarded(fake, 4)
        stale()
        self.assertEqual(fake.calls, 0)
        current()
        self.assertEqual(fake.calls, 1)
        fake.active = False
        current()
        self.assertEqual(fake.calls, 1)


if __name__ == '__main__':
    unittest.main()
