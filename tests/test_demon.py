"""The demon advisor: which advice he says (tools/demon.py) and his placeholder art (tools/demon_art.py)."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import demon as DM  # noqa: E402
import demon_art as DA  # noqa: E402


class Voice(unittest.TestCase):
    def frame(self, v, now, *lines):
        v.begin()
        for src, bubble in lines:
            v.say(src, bubble)
        return v.pick(now)

    def test_most_urgent_wins(self):
        v = DM.Voice()
        got = self.frame(v, 0, ('news', 'Ahh, Holy. Delicious.'), ('gate', 'Take the left.'), ('danger', "You're dying!"))
        self.assertEqual(got.source, 'danger')

    def test_a_line_that_goes_quiet_is_held_briefly(self):
        v = DM.Voice()
        self.frame(v, 0, ('news', 'Ahh, Holy. Delicious.'), ('gate', 'Take the left.'))
        self.assertEqual(self.frame(v, 0.5, ('news', 'Ahh, Holy. Delicious.')).source, 'gate')     # gate flickered out
        self.assertEqual(self.frame(v, DM.HOLD + 0.1, ('news', 'Ahh, Holy. Delicious.')).source, 'news')

    def test_more_urgent_interrupts_at_once(self):
        v = DM.Voice()
        self.frame(v, 0, ('gate', 'Take the left.'))
        self.assertEqual(self.frame(v, 0.1, ('gate', 'Take the left.'), ('danger', "You're dying!")).source, 'danger')

    def test_same_feature_updates_its_words(self):
        v = DM.Voice()
        self.frame(v, 0, ('shop', 'Buy it.'))
        self.assertEqual(self.frame(v, 0.1, ('shop', 'Reroll the shop.')).bubble, 'Reroll the shop.')

    def test_silence(self):
        self.assertIsNone(self.frame(DM.Voice(), 0))


class News(unittest.TestCase):
    """He talks about the build only when it changes, and is quiet otherwise (no 'stay the course' filler)."""
    OPEN = dict(state='open', name='Open build', strength=0, rows=[('Pivot', 'Aura · Holy Bash', False)])
    LEAN = dict(state='leaning', name='Elemental spread', strength=0, rows=[('Commit', 'Aura · Lightning', False)])
    COMMIT1 = dict(state='committed', name='Elemental spread', strength=1, rows=[('Seek', 'Lightning', False)])
    COMMIT2 = dict(COMMIT1, strength=2)

    def test_the_first_build_seen_is_not_news(self):
        self.assertIsNone(DM.BuildNews().update(self.COMMIT1, now=0))

    def test_changes_are_news_for_a_while_then_quiet(self):
        n = DM.BuildNews()
        n.update(self.OPEN, now=0)
        lean = n.update(self.LEAN, now=1)
        self.assertEqual(lean['row'], 'Commit')
        self.assertIn('Elemental spread', lean['bubble'])
        self.assertIsNone(n.update(self.LEAN, now=1 + DM.NEWS_SECONDS + 0.1))
        self.assertEqual(n.update(self.COMMIT1, now=20)['row'], 'Seek')
        deeper = n.update(self.COMMIT2, now=40)
        self.assertIn(deeper['bubble'], [l.format(name='Elemental spread') for l in DM.LINES['news_deeper']])
        self.assertIsNone(n.update(dict(self.COMMIT2), now=40 + DM.NEWS_SECONDS + 1))

    def test_a_step_back_in_depth_is_not_news(self):
        n = DM.BuildNews()
        n.update(self.COMMIT2, now=0)
        self.assertIsNone(n.update(self.COMMIT1, now=1))


class Flavor(unittest.TestCase):
    def test_same_situation_same_words_and_filled(self):
        a = DM.flavor('gate', 'rune_aura', rune='Aura')
        self.assertEqual(a, DM.flavor('gate', 'rune_aura', rune='Aura'))
        self.assertNotIn('{', a)
        self.assertIn('Aura', a)

    def test_every_line_fills(self):
        for kind, lines in DM.LINES.items():
            for i in range(len(lines)):
                text = lines[i].format(rune='Holy Collapse', alt='Plague', n=5, gem='Armor', name='Holy', what='holy gem', where='on the right')
                self.assertNotIn('{', text)
                self.assertLessEqual(len(text), 32, text)          # one line in the bubble


class Art(unittest.TestCase):
    def test_every_image_is_hard_edged_and_sized(self):
        for name in DA.GENERATORS:
            img = DA.load(name, 40, art_dir=tempfile.mkdtemp())
            self.assertEqual(img.size, DA.size_of(name, 40), name)
            alphas = set(img.getchannel('A').getdata())
            self.assertLessEqual(alphas, {0, 255}, name)           # the overlay window has no partial alpha
            self.assertIn(255, alphas, name)
            self.assertIn(0, alphas, name)

    def test_a_png_in_the_art_folder_replaces_the_generated_one(self):
        from PIL import Image
        d = tempfile.mkdtemp()
        Image.new('RGBA', (30, 60), (200, 0, 0, 255)).save(os.path.join(d, 'demon.png'))
        img = DA.load('demon', 120, art_dir=d)
        self.assertEqual(img.size, (60, 120))
        self.assertEqual(img.getpixel((5, 5)), (200, 0, 0, 255))

    def test_the_shipped_pngs_exist_and_are_what_the_overlay_loads(self):
        """assets/demon holds the exported PNGs of DA.SHIPPED (no generator run at start-up); make_release ships the
        same list, and the PNGs match the generator's art (same size, hard alpha)."""
        from PIL import Image
        import make_release as MR
        for name in DA.SHIPPED:
            path = os.path.join(DA.ART_DIR, name + '.png')
            self.assertTrue(os.path.exists(path), path)
            self.assertIn('assets/demon/%s.png' % name, MR.ASSETS)
            with Image.open(path) as im:
                self.assertEqual(im.mode, 'RGBA', name)
                gen = DA.GENERATORS[name](DA.DEMON_H * DA.MASTER if name.startswith('demon') else 24 * DA.MASTER)
                self.assertEqual(im.size, gen.size, name)
                alphas = set(im.getchannel('A').getdata())
                self.assertLessEqual(alphas, {0, 255}, name)
        self.assertEqual(DA.load('icon_rosary', 22).size, (22, 22))


class ShopLines(unittest.TestCase):
    def test_skip_and_reroll_talk_about_build_gear_not_value(self):
        """The mod judges build gear only: 'Rubbish', 'Junk' or 'keep your gold' claim a value it no longer weighs."""
        for kind in ('shop_skip', 'shop_reroll'):
            for line in DM.LINES[kind]:
                self.assertFalse(any(w in line.lower() for w in ('rubbish', 'junk', 'gold')), line)
                self.assertTrue(any(w in line.lower() for w in ('gear', 'build')), line)


if __name__ == '__main__':
    unittest.main()
