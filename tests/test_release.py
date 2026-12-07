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


class Docs(unittest.TestCase):
    def test_readme_names_the_report_script_and_has_no_stray_control_characters(self):
        with open(os.path.join(ROOT, 'README.md'), encoding='utf-8', newline='') as f:
            text = f.read()
        backslash, cr = chr(92), chr(13)
        self.assertIn('tools' + backslash + 'run_report.py', text)    # a scripted edit once made that backslash-r a CR
        self.assertNotIn(cr, text.replace(cr + chr(10), chr(10)))
