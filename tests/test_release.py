"""Release packaging: every runtime module ships (a module missing from make_release.TOOLS is left out of both zips
and the exe, and the release breaks on the player's machine only)."""
import glob
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import make_release as MR  # noqa: E402


class Whitelist(unittest.TestCase):
    def test_every_tool_module_is_shipped(self):
        modules = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, 'tools', '*.py'))}
        self.assertEqual(modules - {'make_release'}, set(MR.TOOLS))

    def test_shipped_files_exist(self):
        for rel in MR.FILES:
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)
