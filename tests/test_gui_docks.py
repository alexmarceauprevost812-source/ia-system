import unittest

try:
    from PIL import Image
    from ios_ia import gui_docks
except ImportError:  # Pillow absent
    Image = None


@unittest.skipIf(Image is None, "Pillow requis")
class DockPictureTests(unittest.TestCase):
    def test_tint_keeps_shape_and_changes_color(self):
        icon = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
        icon.putpixel((4, 4), (250, 250, 250, 255))
        blue = gui_docks.tint(icon, "bleu ciel")
        self.assertEqual(blue.getpixel((0, 0))[3], 0)
        r, g, b, a = blue.getpixel((4, 4))
        self.assertEqual(a, 255)
        self.assertGreater(b, r)
        self.assertEqual(gui_docks.tint(icon, "originale").getpixel((4, 4)), (250, 250, 250, 255))

    def test_round_and_tile_sizes(self):
        self.assertEqual(gui_docks.round_picture("A", 58).size, (116, 116))
        self.assertEqual(gui_docks.letter_tile("⚡", 58).size, (58, 58))


if __name__ == "__main__":
    unittest.main()
