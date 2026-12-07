"""F5 hot reload: the supervisor restarts the mod process while it exits with RELOAD_EXIT."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import build_helper as BH  # noqa: E402


class ChildCommand(unittest.TestCase):
    def test_source_runs_python_with_the_script_and_arguments(self):
        self.assertEqual(BH.child_command(['--x'], frozen=False, exe='py.exe', script='bh.py'), ['py.exe', 'bh.py', '--x'])

    def test_frozen_runs_the_exe_itself(self):
        self.assertEqual(BH.child_command(['--x'], frozen=True, exe='KH.exe'), ['KH.exe', '--x'])


class Supervise(unittest.TestCase):
    def test_restarts_on_reload_exit_and_returns_the_final_code(self):
        import signal
        import tempfile
        d = tempfile.mkdtemp()
        count = os.path.join(d, 'n')
        # child: counts its starts; asks for a reload twice, then exits with 7. It must see KH_CHILD set.
        code = ('import os,sys; assert os.environ.get(%r) == "1"; p=%r; '
                'n=int(open(p).read()) if os.path.exists(p) else 0; open(p,"w").write(str(n+1)); '
                'sys.exit(%d if n < 2 else 7)' % (BH.CHILD_ENV, count, BH.RELOAD_EXIT))
        real, old_int = BH.child_command, signal.getsignal(signal.SIGINT)
        BH.child_command = lambda: [sys.executable, '-c', code]
        try:
            self.assertEqual(BH.supervise(), 7)
        finally:
            BH.child_command = real
            signal.signal(signal.SIGINT, old_int)
        self.assertEqual(open(count).read(), '3')


if __name__ == '__main__':
    unittest.main()
