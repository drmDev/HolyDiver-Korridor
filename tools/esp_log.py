"""The overlay's logger: per-frame code logs each distinct error once (AGENTS.md)."""
import logging
import sys

log = logging.getLogger('overlay')
_logged = set()


def log_once(what):
    """Log the exception being handled, once per distinct (what, error): this code runs every frame."""
    et, ev, _ = sys.exc_info()
    key = (what, et.__name__ if et else '', str(ev))
    if key not in _logged:
        if len(_logged) > 500:
            _logged.clear()
        _logged.add(key)
        log.warning('%s failed', what, exc_info=True)


def guarded(what, fn, default=None):
    """fn(), or `default` when it raises (logged once as `what`): one feature's failure must not cost the frame."""
    try:
        return fn()
    except Exception:
        log_once(what)
        return default
