"""The info panel's art (tools/panel_art.py): the generated icons and plate, and the shipped PNGs.
python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import panel_art as PA  # noqa: E402


class Art(unittest.TestCase):
    def test_every_image_is_hard_edged_and_sized(self):
        for name in PA.GENERATORS:
            img = PA.load(name, 40, art_dir=tempfile.mkdtemp())
            self.assertEqual(img.size, PA.size_of(name, 40), name)
            alphas = set(img.getchannel('A').getdata())
            self.assertLessEqual(alphas, {0, 255}, name)           # the overlay window has no partial alpha
            self.assertIn(255, alphas, name)
            self.assertIn(0, alphas, name)

    def test_a_png_in_the_art_folder_replaces_the_generated_one(self):
        from PIL import Image
        d = tempfile.mkdtemp()
        Image.new('RGBA', (30, 30), (200, 0, 0, 255)).save(os.path.join(d, 'icon_rosary.png'))
        img = PA.load('icon_rosary', 60, art_dir=d)
        self.assertEqual(img.size, (60, 60))
        self.assertEqual(img.getpixel((5, 5)), (200, 0, 0, 255))

    def test_the_shipped_pngs_exist_and_are_what_the_overlay_loads(self):
        """assets/panel holds the exported PNGs of PA.SHIPPED (no generator run at start-up); make_release ships the
        same list, and the PNGs match the generator's art (same size, hard alpha)."""
        from PIL import Image
        import make_release as MR
        for name in PA.SHIPPED:
            path = os.path.join(PA.ART_DIR, name + '.png')
            self.assertTrue(os.path.exists(path), path)
            self.assertIn('assets/panel/%s.png' % name, MR.ASSETS)
            with Image.open(path) as im:
                self.assertEqual(im.mode, 'RGBA', name)
                self.assertEqual(im.size, PA.GENERATORS[name](24 * PA.MASTER).size, name)
                alphas = set(im.getchannel('A').getdata())
                self.assertLessEqual(alphas, {0, 255}, name)
        self.assertEqual(PA.load('icon_rosary', 22).size, (22, 22))

    def test_the_frames_are_nine_sliced_to_any_size(self):
        """The plate is the panel frame 9-sliced to the window's size with the speed bay set in: hard alpha, the
        corners kept, whatever the size or scale; the shipped frame PNGs match the generator."""
        from PIL import Image
        d = tempfile.mkdtemp()
        for w, h, k in ((330, 74, 1.0), (440, 100, 1.33), (250, 56, 0.75)):
            img = PA.draw_plate(w, h, k, (w - 86, 8, w - 8, h - 8), d)
            self.assertEqual(img.size, (w, h))
            self.assertLessEqual(set(img.getchannel('A').getdata()), {0, 255})
            self.assertEqual(img.getpixel((0, 0))[3], 0)               # the cut corner is transparent
            self.assertEqual(img.getpixel((w // 2, h // 2))[3], 255)
        for name, (w, h, corner, style) in PA.FRAMES.items():
            with Image.open(os.path.join(PA.ART_DIR, name + '.png')) as im:
                self.assertEqual(im.size, (w, h), name)
                self.assertLessEqual(set(im.getchannel('A').getdata()), {0, 255}, name)

    def test_no_demon_is_left(self):
        self.assertFalse([n for n in PA.GENERATORS if 'demon' in n])
        self.assertFalse(os.path.exists(os.path.join(ROOT, 'assets', 'demon')))
        self.assertFalse(os.path.exists(os.path.join(ROOT, 'tools', 'demon.py')))


class PlateCache(unittest.TestCase):
    """Every plaque is a plate now: the cache must never drop a plate drawn in the current frame (Tk blanks the
    canvas items of a PhotoImage that is let go, and a static screen is not redrawn)."""

    def setUp(self):
        from PIL import ImageTk
        self._saved = (PA.draw_plate, ImageTk.PhotoImage)
        PA.draw_plate = lambda w, h, k, socket, art_dir: (w, h)
        ImageTk.PhotoImage = lambda img, master=None: object()

    def tearDown(self):
        from PIL import ImageTk
        PA.draw_plate, ImageTk.PhotoImage = self._saved

    def test_plates_of_this_frame_survive_a_clear(self):
        im = PA.Images(None)
        im.new_frame()
        drawn = [im.plate(100 + i, 40, 1.0, None) for i in range(60)]        # more sizes than the cap, one frame
        self.assertEqual([im.plate(100 + i, 40, 1.0, None) for i in range(60)], drawn)

    def test_a_new_frame_lets_the_old_sizes_go(self):
        im = PA.Images(None)
        im.new_frame()
        for i in range(60):
            im.plate(100 + i, 40, 1.0, None)
        im.new_frame()
        im.plate(500, 40, 1.0, None)
        self.assertLessEqual(sum(1 for c in im.cache if c[0] == 'plate'), 49)


if __name__ == '__main__':
    unittest.main()
