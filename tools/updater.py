"""The mod's self-update from its GitHub releases (config/update.json: "repo", "check").

Two halves, in two processes:
    the mod process   stage_latest() in a background thread at start (Mod.start_update_check): asks GitHub for the
                      latest release, downloads the zip of this build's kind (exe or source), checks its SHA-256
                      against GitHub's own digest and the release's SHA256SUMS.txt, unpacks it into update/<version>/
                      and checks every file against the zip's manifest.json; only then writes update/ready.json. The
                      title screen then says 'Update <version> ready' and F6 asks the supervisor to install it.
    the supervisor    apply() before it starts the mod process (at every start, and when the mod exits with
                      build_helper.UPDATE_EXIT): moves each file of the new version into place, the old one renamed
                      aside to <name>.hdold (Windows lets a running exe be renamed, not overwritten), and keeps a
                      journal. The new mod process calls mark_healthy() once it is up; settle() then deletes the old
                      files, and a mod process that ended before that rolls the update back (rollback(): the old
                      files return) and the version is skipped from then on (state 'bad').

Never touched: data/, logs/, dump/, update/ itself, and the player's settings (manifest entries marked keep: placed
only when missing). A source checkout (a .git folder) never updates itself: it is the developer's working tree.
Nothing is installed without the player: the download waits for F6 or the next start (ask first).
"""
import hashlib
import json
import logging
import os
import shutil
import sys
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

log = logging.getLogger('update')

FORMAT = 1                          # manifest.json's format (make_release writes it); another one is not installed
MANIFEST = 'manifest.json'          # in the zip's top folder and, once installed, in the mod's folder
SUMS = 'SHA256SUMS.txt'             # the release asset make_release.py --publish attaches
OLD = '.hdold'                      # a replaced file, kept until the new version has started (rollback)
UA = {'User-Agent': 'HolyDiver-updater', 'Accept': 'application/vnd.github+json'}   # no personal details
TIMEOUT = 15                        # seconds per request
MAX_ZIP = 400 * 1024 * 1024         # a bigger download is not a release of this mod
MAX_UNPACKED = 1024 * 1024 * 1024
NEVER = ('data', 'logs', 'dump', 'update')   # top folders an update never writes or removes


def update_dir(root=None):
    return os.path.join(root or paths.ROOT, 'update')


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def parse_version(text):
    """'v0.9166' / '0.9166' / '1.0.2' -> (0, 9166) / (1, 0, 2); None when it is no version."""
    try:
        return tuple(int(p) for p in str(text).strip().lstrip('vV').split('.'))
    except ValueError:
        return None


def newer(candidate, current):
    a, b = parse_version(candidate), parse_version(current)
    return a is not None and b is not None and a > b


def build_kind(frozen=None):
    """'exe' for the PyInstaller build, 'source' for the Python one: each updates from its own zip."""
    return 'exe' if (paths.FROZEN if frozen is None else frozen) else 'source'


def asset_name(version, kind):
    return ('HolyDiver-%s-win64.zip' if kind == 'exe' else 'HolyDiver-%s.zip') % version


def load_config(root=None):
    try:
        with open(os.path.join(root or paths.ROOT, 'config', 'update.json'), encoding='utf-8') as f:
            cfg = json.load(f)
    except FileNotFoundError:
        cfg = {}
    except Exception:
        log.warning('config/update.json unreadable: updates off', exc_info=True)
        return {'check': False}
    return {'repo': cfg.get('repo'), 'check': cfg.get('check', True) is not False}


def is_checkout(root=None):
    """A git working tree (the developer's): never overwritten by an update."""
    return os.path.exists(os.path.join(root or paths.ROOT, '.git'))


def disabled_reason(root=None, cfg=None):
    """Why this install does not update itself, None when it does."""
    root = root or paths.ROOT
    if is_checkout(root):
        return 'a source checkout (git): update it with git'
    cfg = load_config(root) if cfg is None else cfg
    if not cfg.get('check'):
        return 'off in config/update.json ("check": false)'
    if not cfg.get('repo'):
        return 'no "repo" in config/update.json'
    return None


# ---- state: update/state.json (the GitHub ETag, the release it answered, a version that failed to start) ----

def load_state(root=None):
    try:
        with open(os.path.join(update_dir(root), 'state.json'), encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except Exception:
        log.warning('update/state.json unreadable: starting it again', exc_info=True)
        return {}


def save_state(state, root=None):
    os.makedirs(update_dir(root), exist_ok=True)
    _write_json(os.path.join(update_dir(root), 'state.json'), state)


def _write_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


# ---- the mod process: find, download, check, stage ----

def http_get(url, headers=None, timeout=TIMEOUT):
    """(status, headers, body) of a GET; a 304 is returned, not raised."""
    req = urllib.request.Request(url, headers=dict(UA, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as ex:
        if ex.code == 304:
            return 304, dict(ex.headers), b''
        raise


def latest_release(repo, state, get=http_get):
    """The repo's latest release (GitHub API, JSON), asked with the last ETag: an unchanged answer (304) does not
    count against GitHub's 60 requests an hour and returns the release remembered in `state`."""
    head = {'If-None-Match': state['etag']} if state.get('etag') and state.get('release') else {}
    status, headers, body = get('https://api.github.com/repos/%s/releases/latest' % repo, head)
    if status == 304:
        return state['release']
    rel = json.loads(body.decode('utf-8'))
    keep = {'tag_name': rel.get('tag_name'), 'assets': [
        {k: a.get(k) for k in ('name', 'size', 'digest', 'browser_download_url')} for a in rel.get('assets') or []]}
    state['etag'] = headers.get('ETag') or headers.get('Etag')
    state['release'] = keep
    return keep


def pick(release, kind):
    """(version, the zip asset of this kind, the SHA256SUMS asset or None), None when the release has no zip of it."""
    version = (release.get('tag_name') or '').lstrip('vV')
    if parse_version(version) is None:
        return None
    assets = {a.get('name'): a for a in release.get('assets') or []}
    zip_asset = assets.get(asset_name(version, kind))
    return (version, zip_asset, assets.get(SUMS)) if zip_asset else None


def expected_sha256(asset, sums_text=None):
    """The zip's SHA-256 from GitHub's digest ('sha256:<hex>') and the release's SHA256SUMS.txt; both must agree
    when both are there. ValueError when neither says it, or they disagree."""
    found = []
    digest = asset.get('digest') or ''
    if digest.startswith('sha256:'):
        found.append(digest[7:].lower())
    for line in (sums_text or '').splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip('*') == asset.get('name'):
            found.append(parts[0].lower())
    if not found:
        raise ValueError('no SHA-256 for %s (no GitHub digest, not in %s)' % (asset.get('name'), SUMS))
    if len(set(found)) > 1:
        raise ValueError('%s: GitHub digest and %s disagree' % (asset.get('name'), SUMS))
    return found[0]


def download(url, dest, limit=MAX_ZIP, timeout=60):
    """Stream `url` into `dest` (through dest.part, renamed when complete); ValueError past `limit` bytes."""
    part = dest + '.part'
    n = 0
    req = urllib.request.Request(url, headers={'User-Agent': UA['User-Agent']})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(part, 'wb') as f:
        for chunk in iter(lambda: r.read(1 << 20), b''):
            n += len(chunk)
            if n > limit:
                raise ValueError('download larger than %d MB' % (limit >> 20))
            f.write(chunk)
    os.replace(part, dest)
    return n


def _member_path(name):
    """The zip member's path under the zip's top folder ('HolyDiver-0.9170/tools/x.py' -> 'tools/x.py'); '' for the
    top folder itself. ValueError for a path that could leave the folder it is unpacked into."""
    name = name.replace('\\', '/')
    if name.startswith('/') or ':' in name:
        raise ValueError('absolute path in the zip: %r' % name)
    parts = [p for p in name.split('/') if p]
    if any(p in ('.', '..') for p in parts):
        raise ValueError('path leaving the folder in the zip: %r' % name)
    return '/'.join(parts[1:])


def unpack(zip_path, dest, limit=MAX_UNPACKED):
    """Unpack the release zip's top folder into `dest`, refusing unsafe paths, links and oversize contents.
    Returns the manifest (dict)."""
    total = 0
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        tops = {i.filename.replace('\\', '/').split('/')[0] for i in infos}
        if len(tops) != 1:
            raise ValueError('the zip has %d top folders, a release has one' % len(tops))
        for info in infos:
            rel = _member_path(info.filename)
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('link in the zip: %r' % info.filename)
            total += info.file_size
            if total > limit:
                raise ValueError('the zip unpacks to more than %d MB' % (limit >> 20))
            if not rel or info.is_dir():
                continue
            out = os.path.join(dest, *rel.split('/'))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(info) as src, open(out, 'wb') as f:
                shutil.copyfileobj(src, f)
    with open(os.path.join(dest, MANIFEST), encoding='utf-8') as f:
        return json.load(f)


def _manifest_rel_ok(rel):
    try:
        if _member_path('x/' + rel) != rel:
            return False
    except ValueError:
        return False
    return rel.split('/')[0] not in NEVER and rel != MANIFEST


def check_tree(folder, manifest, version=None, kind=None):
    """What is wrong with an unpacked release (empty list when nothing): the manifest's format, version and kind,
    each file's presence and SHA-256, and no file the manifest does not list."""
    bad = []
    if manifest.get('format') != FORMAT:
        return ['manifest format %r, this updater reads %r' % (manifest.get('format'), FORMAT)]
    if version is not None and manifest.get('version') != version:
        bad.append('manifest version %r, release %r' % (manifest.get('version'), version))
    if kind is not None and manifest.get('kind') != kind:
        bad.append('manifest kind %r, this build %r' % (manifest.get('kind'), kind))
    files = manifest.get('files') or {}
    if not files:
        bad.append('the manifest lists no files')
    for rel, info in files.items():
        if not _manifest_rel_ok(rel):
            bad.append('manifest path not allowed: %r' % rel)
            continue
        path = os.path.join(folder, *rel.split('/'))
        if not os.path.isfile(path):
            bad.append('missing: %s' % rel)
        elif sha256_file(path) != (info.get('sha256') or '').lower():
            bad.append('SHA-256 mismatch: %s' % rel)
    for dirpath, _, fns in os.walk(folder):
        for fn in fns:
            rel = os.path.relpath(os.path.join(dirpath, fn), folder).replace(os.sep, '/')
            if rel != MANIFEST and rel not in files:
                bad.append('not in the manifest: %s' % rel)
    return bad


def staged(root=None):
    """update/ready.json: {'version', 'kind', 'dir'} of a checked release waiting to be installed, else None."""
    path = os.path.join(update_dir(root), 'ready.json')
    try:
        with open(path, encoding='utf-8') as f:
            ready = json.load(f)
    except FileNotFoundError:
        return None
    except Exception:
        log.warning('update/ready.json unreadable: dropped', exc_info=True)
        discard(root)
        return None
    return ready if os.path.isdir(ready.get('dir') or '') else None


def discard(root=None):
    """Drop a staged release (its folder, ready.json and the downloaded zips)."""
    d = update_dir(root)
    if not os.path.isdir(d):
        return
    for name in os.listdir(d):
        if name in ('state.json', 'journal.json', 'healthy.txt'):
            continue
        p = os.path.join(d, name)
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except OSError:
            log.warning('could not remove %s', p, exc_info=True)


def stage_latest(current, root=None, kind=None, get=http_get, fetch=download):
    """The mod process's half: the latest release, when newer than `current`, downloaded, checked and unpacked into
    update/<version>/. Returns the version ready to install, else None (each reason logged)."""
    root = root or paths.ROOT
    kind = kind or build_kind()
    why = disabled_reason(root)
    if why:
        log.info('updates: off, %s', why)
        return None
    ready = staged(root)
    if ready and newer(ready.get('version'), current) and ready.get('kind') == kind:
        log.info('update %s already downloaded and checked: F6 on the title screen or the next start installs it',
                 ready['version'])
        return ready['version']
    state = load_state(root)
    try:
        release = latest_release(load_config(root)['repo'], state, get)
    except Exception as ex:
        log.info('update check failed (offline?): %s', ex)
        return None
    finally:
        save_state(state, root)
    found = pick(release, kind)
    if not found:
        log.info('update check: the latest release (%s) has no %s zip', release.get('tag_name'), kind)
        return None
    version, zip_asset, sums_asset = found
    if not newer(version, current):
        log.info('update check: %s is the latest (GitHub: %s)', current, version)
        return None
    if version == state.get('bad'):
        log.info('update check: %s failed to start here before, skipped until a newer release', version)
        return None
    discard(root)
    d = update_dir(root)
    os.makedirs(d, exist_ok=True)
    try:
        sums = None
        if sums_asset:
            status, _, body = get(sums_asset['browser_download_url'], {'Accept': 'application/octet-stream'})
            sums = body.decode('utf-8', 'replace') if status == 200 else None
        want = expected_sha256(zip_asset, sums)
        zpath = os.path.join(d, zip_asset['name'])
        log.info('update %s found: downloading %s (%.1f MB)', version, zip_asset['name'],
                 (zip_asset.get('size') or 0) / 1e6)
        fetch(zip_asset['browser_download_url'], zpath)
        got = sha256_file(zpath)
        if got != want:
            raise ValueError('%s: SHA-256 %s, the release says %s' % (zip_asset['name'], got, want))
        folder = os.path.join(d, version)
        manifest = unpack(zpath, folder)
        bad = check_tree(folder, manifest, version, kind)
        if bad:
            raise ValueError('the unpacked release fails its manifest: ' + '; '.join(bad[:5]))
        os.remove(zpath)
    except Exception as ex:
        log.warning('update %s not staged: %s', version, ex)
        discard(root)
        return None
    _write_json(os.path.join(d, 'ready.json'), {'version': version, 'kind': kind, 'dir': folder})
    log.info('update %s downloaded and checked: F6 on the title screen or the next start installs it', version)
    return version


# ---- the supervisor: install, keep or roll back ----

def installed_manifest(root=None):
    try:
        with open(os.path.join(root or paths.ROOT, MANIFEST), encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except Exception:
        log.warning('installed manifest.json unreadable', exc_info=True)
        return None


def _aside(path):
    """Rename `path` to path.hdold (path.hdold1, ... when an older one cannot be removed): a running exe or DLL can
    be renamed, not overwritten."""
    n = 0
    while True:
        bak = path + OLD + (str(n) if n else '')
        if os.path.exists(bak):
            try:
                os.remove(bak)
            except OSError:
                n += 1
                continue
        os.replace(path, bak)
        return bak


def journal(root=None):
    try:
        with open(os.path.join(update_dir(root), 'journal.json'), encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except Exception:
        log.warning('update/journal.json unreadable', exc_info=True)
        return None


def apply(current, root=None, kind=None):
    """Install the staged release, if newer than `current` and still matching its manifest. Each replaced file is
    renamed aside and recorded in update/journal.json for rollback(). Returns the installed version, else None.
    A failure part way puts every file back."""
    root = root or paths.ROOT
    ready = staged(root)
    if not ready:
        return None
    if is_checkout(root):
        log.warning('update %s not installed: a git checkout is never overwritten', ready.get('version'))
        discard(root)
        return None
    version, folder = ready.get('version'), ready.get('dir')
    if not newer(version, current) or ready.get('kind') != (kind or build_kind()):
        log.info('staged update %s dropped (running %s)', version, current)
        discard(root)
        return None
    try:
        with open(os.path.join(folder, MANIFEST), encoding='utf-8') as f:
            new = json.load(f)
        bad = check_tree(folder, new, version, kind or build_kind())
    except Exception as ex:
        bad = ['manifest unreadable: %s' % ex]
    if bad:
        log.warning('staged update %s dropped: %s', version, '; '.join(bad[:5]))
        discard(root)
        return None
    old = installed_manifest(root) or {}
    entries = []
    jpath = os.path.join(update_dir(root), 'journal.json')
    record = {'version': version, 'from': current, 'entries': entries}
    try:
        for rel, info in sorted(new['files'].items()):
            dst = os.path.join(root, *rel.split('/'))
            if info.get('keep') and os.path.exists(dst):
                continue                                         # the player's settings
            bak = _aside(dst) if os.path.exists(dst) else None
            entries.append([rel, bak])
            _write_json(jpath, record)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(os.path.join(folder, *rel.split('/')), dst)
        for rel in sorted(set(old.get('files') or {}) - set(new['files'])):
            dst = os.path.join(root, *rel.split('/'))
            if _manifest_rel_ok(rel) and not (old['files'][rel].get('keep')) and os.path.exists(dst):
                entries.append([rel, _aside(dst)])               # dropped by the new version
                _write_json(jpath, record)
        dst = os.path.join(root, MANIFEST)
        entries.append([MANIFEST, _aside(dst) if os.path.exists(dst) else None])
        _write_json(jpath, record)
        shutil.move(os.path.join(folder, MANIFEST), dst)
    except Exception:
        log.exception('installing update %s failed: putting the files back', version)
        rollback(root, mark_bad=False)
        discard(root)
        return None
    try:
        os.remove(os.path.join(update_dir(root), 'healthy.txt'))
    except FileNotFoundError:
        pass
    discard(root)
    log.info('update %s installed over %s (%d files); the old files stay until it has started', version, current,
             len(entries))
    return version


def mark_healthy(version, root=None):
    """The new mod process is up (build_helper: once Mod has started): settle() keeps the update."""
    if journal(root) is None:
        return
    with open(os.path.join(update_dir(root), 'healthy.txt'), 'w', encoding='utf-8') as f:
        f.write(str(version))


def healthy(root=None):
    try:
        with open(os.path.join(update_dir(root), 'healthy.txt'), encoding='utf-8') as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def settle(root=None):
    """After the mod process of an installed update ends: 'kept' when it reached mark_healthy (the old files are
    deleted), 'rolled back' when it did not, None when no update was pending."""
    j = journal(root)
    if j is None:
        return None
    if healthy(root) == j.get('version'):
        for rel, bak in j.get('entries') or []:
            if bak:
                try:
                    os.remove(bak)
                except OSError:
                    pass                                         # still running (the supervisor's exe): clean_old later
        os.remove(os.path.join(update_dir(root), 'journal.json'))
        os.remove(os.path.join(update_dir(root), 'healthy.txt'))
        log.info('update %s kept', j.get('version'))
        return 'kept'
    log.warning('update %s ended before it was up: going back to %s', j.get('version'), j.get('from'))
    rollback(root)
    return 'rolled back'


def rollback(root=None, mark_bad=True):
    """Put back every file the journal replaced (newest first) and remember the version as bad."""
    root = root or paths.ROOT
    j = journal(root)
    if j is None:
        return
    for rel, bak in reversed(j.get('entries') or []):
        dst = os.path.join(root, *rel.split('/'))
        try:
            if os.path.exists(dst):
                os.remove(dst)
            if bak:
                os.replace(bak, dst)
        except OSError:
            log.exception('rollback: could not restore %s', rel)
    if mark_bad:
        state = load_state(root)
        state['bad'] = j.get('version')
        save_state(state, root)
    for name in ('journal.json', 'healthy.txt'):
        try:
            os.remove(os.path.join(update_dir(root), name))
        except FileNotFoundError:
            pass
    log.info('rolled back to %s', j.get('from'))


def clean_old(root=None):
    """Delete the *.hdold files an earlier, kept update left (the ones a running exe held). Only with no update
    pending: those are the rollback."""
    root = root or paths.ROOT
    if journal(root) is not None or is_checkout(root):
        return 0
    n = 0
    for dirpath, dirs, fns in os.walk(root):
        if os.path.normcase(dirpath) == os.path.normcase(root):
            dirs[:] = [d for d in dirs if d not in NEVER and not d.startswith('.')]
        for fn in fns:
            if OLD in fn:
                try:
                    os.remove(os.path.join(dirpath, fn))
                    n += 1
                except OSError:
                    pass
    return n
