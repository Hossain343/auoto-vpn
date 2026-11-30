"""OCR regression tests using cropped status labels from the provided screenshots."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))


@unittest.skipUnless(sys.platform == 'win32', 'Windows OCR is only available on Windows')
class ScreenshotOcrTests(unittest.TestCase):
    def test_cropped_status_labels(self):
        from PIL import Image
        from engine import recognize
        from status import State, classify
        fixtures = Path(__file__).parent / 'fixtures'
        for name, expected in [('connected', State.CONNECTED), ('disconnected', State.DISCONNECTED), ('disconnecting', State.DISCONNECTING)]:
            with self.subTest(name=name), Image.open(fixtures / (name + '.png')) as image:
                text = recognize(image)
                self.assertEqual(classify(text), expected, f'OCR output: {text!r}')


if __name__ == '__main__':
    unittest.main()
