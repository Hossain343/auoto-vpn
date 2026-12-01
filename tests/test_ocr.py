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
        for name, expected in [('connected', State.CONNECTED), ('disconnected', State.DISCONNECTED), ('disconnecting', State.DISCONNECTING), ('cancel-synthetic', State.CONNECTING)]:
            with self.subTest(name=name), Image.open(fixtures / (name + '.png')) as image:
                text = recognize(image)
                self.assertEqual(classify(text), expected, f'OCR output: {text!r}')


if __name__ == '__main__':
    unittest.main()

@unittest.skipUnless(sys.platform == 'win32', 'Windows OCR is only available on Windows')
class ButtonLocationTests(unittest.TestCase):
    def test_connect_label_in_window_layout(self):
        from PIL import Image
        from engine import recognize_lines
        from automation import connect_point
        from status import State, classify
        image = Image.new('RGB', (1138, 745), '#001633')
        with Image.open(Path(__file__).parent / 'fixtures' / 'disconnected.png') as label:
            image.paste(label, (500, 475))
        x, y = int(image.width * .2), int(image.height * .12)
        area = image.crop((x, y, int(image.width * .8), int(image.height * .8)))
        lines = recognize_lines(area)
        self.assertEqual(classify('\n'.join(line[0] for line in lines)), State.DISCONNECTED)
        mapped = [(t, l+x, top+y, r+x, bottom+y) for t, l, top, r, bottom in lines]
        point = connect_point(mapped, *image.size)
        self.assertIsNotNone(point, repr(mapped))
        self.assertTrue(525 <= point[0] <= 615 and 300 <= point[1] <= 400, point)

    def test_user_screenshot_button_position(self):
        from PIL import Image
        from engine import recognize_lines
        from automation import connect_point
        from status import State, classify
        image = Image.new('RGB', (1134, 744), '#001633')
        with Image.open(Path(__file__).parent / 'fixtures' / 'disconnected-new.png') as crop:
            image.paste(crop, (461, 241))
        x, y = int(image.width * .2), int(image.height * .12)
        area = image.crop((x, y, int(image.width * .8), int(image.height * .8)))
        lines = recognize_lines(area)
        self.assertEqual(classify('\n'.join(line[0] for line in lines)), State.DISCONNECTED)
        mapped = [(t, l+x, top+y, r+x, bottom+y) for t, l, top, r, bottom in lines]
        point = connect_point(mapped, *image.size)
        self.assertIsNotNone(point, repr(mapped))
        # Circle is centered at ~568,356 and has ~94 px radius in this screenshot.
        self.assertLess((point[0] - 568)**2 + (point[1] - 356)**2, 55**2, point)
