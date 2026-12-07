"""Update check: at start, ask GitHub whether a newer release exists, and say so in the log. Nothing is downloaded or
replaced: the player downloads the new release from the releases page.

The repository is set in config/update.json: {"repo": "owner/name"}. Each GitHub release must have a tag like
"v1.0.1" and the archives made by tools/make_release.py attached. Only GitHub is contacted, and only the public
release info is requested.
"""
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, FROZEN  # noqa: E402
CFG = os.path.join(ROOT, 'config', 'update.json')
UA = {'User-Agent': 'KORRIDOR-Helper-updater', 'Accept': 'application/vnd.github+json'}


def current_version():
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    from version import __version__
    return __version__


def vtuple(v):
    return tuple(int(x) for x in re.findall(r'\d+', v or '')[:4]) or (0,)


def repo():
    try:
        r = json.load(open(CFG, encoding='utf-8')).get('repo', '').strip()
        return r if re.fullmatch(r'[\w.-]+/[\w.-]+', r) else None
    except (OSError, ValueError):
        return None


def check(timeout=6):
    """Newest release if it is newer than this one: dict(version, notes, url, size, sha256, name) or None."""
    rp = repo()
    if not rp:
        return None
    req = urllib.request.Request('https://api.github.com/repos/%s/releases/latest' % rp, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rel = json.load(r)
    ver = (rel.get('tag_name') or '').lstrip('vV')
    if vtuple(ver) <= vtuple(current_version()):
        return None
    # the exe build updates from the -win64 archive, the source install from the plain one
    # (the exe archive is named KORRIDOR_Helper-...: the 1.0.0-1.0.1 updaters only know "korridor-helper" and must
    # not pick it; GitHub lists assets by name, so their order cannot be relied on)
    def norm(n):
        return n.lower().replace('_', '-')
    asset = next((a for a in rel.get('assets', []) if norm(a['name']).endswith('.zip')
                  and 'korridor-helper' in norm(a['name'])
                  and (('-win64' in norm(a['name'])) == FROZEN)), None)
    if not asset:
        return None
    dig = asset.get('digest') or ''
    return dict(version=ver, notes=(rel.get('body') or '').strip(), url=asset['browser_download_url'],
                size=asset.get('size', 0), sha256=dig.split(':', 1)[1] if dig.startswith('sha256:') else None,
                name=asset['name'])

