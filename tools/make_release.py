"""Build the release archives:
  dist/HolyDiver-<version>-win64.zip  - the exe build (PyInstaller): nothing to install, for most players
  dist/HolyDiver-<version>.zip        - the source build: needs Python, for those who prefer to read the code

Only what a player needs. No logs, personal settings or game data (catalog,
texts and address cache are extracted from the player's own game on first run).
Each zip holds manifest.json (updater.py: every file's SHA-256; the config files are the player's, an update places
them only when missing) and dist/SHA256SUMS.txt lists the zips' SHA-256; --publish attaches it, so the mod's updater
checks a download against it and against GitHub's own digest.
python tools/make_release.py [--no-exe] [--publish]
"""
import os
import shutil
import subprocess
import sys
import json
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from version import __version__  # noqa: E402
import updater  # noqa: E402

TOOLS = ['build_helper', 'game_writer', 'catalog', 'holy', 'target', 'survival', 'advice', 'gamespeed', 'panel_art', 'esp', 'esp_log', 'esp_style', 'plans', 'esp_save', 'esp_scene', 'esp_level', 'esp_panel', 'esp_shop', 'esp_secrets', 'title_banner', 'live', 'memreader', 'unitynative', 'overlay', 'heapscan', 'update_data', 'gamebuild', 'gamepath', 'selfcheck', 'decisions', 'runlog', 'digest', 'spikes', 'crowd', 'boss', 'run_report', 'pool', 'runframes', 'il2cpp_code', 'dump_metadata', 'cheat_sheet',
         'extract_catalog', 'extract_text', 'player_settings', 'unity_assets', 'version', 'paths', 'updater']
DOCS = ['README.md']
# config/difficulty.ini is not shipped: the title screen's picker writes the player's choice into it, so the repo copy
# holds the developer's last pick; the mod writes the default (easy) on first launch (game_writer.load_difficulty)
# config/target.ini likewise: the title screen's left / right picker writes it, target.load writes the default (holy)
CONFIG = ['config/update.json', 'config/speed.ini']
ASSETS = ['assets/fonts/PirataOne-Regular.ttf', 'assets/fonts/OFL-PirataOne.txt',   # overlay display font (SIL OFL,
          'assets/fonts/Cinzel-VariableFont.ttf', 'assets/fonts/OFL-Cinzel.txt']      # licence shipped alongside) and numerals
ASSETS += ['assets/panel/%s.png' % n for n in ('icon_rosary', 'icon_speed', 'icon_weight', 'panel_frame', 'speed_frame')]   # the panel's icons
ASSETS += ['assets/panel/icon_look_%s.png' % n for n in ('armor', 'hp', 'lightning', 'echo', 'shadow', 'burst', 'scar',
                                                        'fire', 'plague', 'destroyer', 'pierce')]   # the build icons
                                                                                    # (panel_art.SHIPPED)
FILES = ['holydiver.bat', 'install.bat', 'requirements.txt'] + DOCS + CONFIG + ASSETS
EMPTY_DIRS = ['logs', 'dump', 'data']
EXE_NAME = 'HolyDiver'
KEEP = set(CONFIG)                    # the player's settings: an update places them only when missing
SUMS = 'SHA256SUMS.txt'


def manifest(files, kind):
    """manifest.json of one build: {rel: absolute path} -> each file's SHA-256 and size; KEEP files marked keep."""
    out = {}
    for rel, src in sorted(files.items()):
        out[rel] = {'sha256': updater.sha256_file(src), 'size': os.path.getsize(src)}
        if rel in KEEP:
            out[rel]['keep'] = True
    return {'format': updater.FORMAT, 'version': __version__, 'kind': kind, 'files': out}


def write_manifest(z, top, files, kind):
    z.writestr('%s/%s' % (top, updater.MANIFEST), json.dumps(manifest(files, kind), indent=1))
# imported inside functions or by name: listed so PyInstaller packs them for sure
HIDDEN = ['esp', 'gamespeed', 'panel_art', 'PIL', 'PIL.ImageTk', 'holy', 'target', 'survival', 'advice', 'selfcheck', 'update_data', 'dump_metadata', 'extract_catalog', 'player_settings',
          'extract_text', 'memreader', 'il2cpp_code', 'gamepath', 'heapscan', 'version', 'paths', 'live',
          'unitynative', 'overlay', 'unity_assets', 'updater', 'gamebuild', 'numpy', 'pefile', 'capstone']


def source_zip():
    name = 'HolyDiver-%s' % __version__
    out = os.path.join(ROOT, 'dist', name + '.zip')
    missing, files = [], {}
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel in FILES + ['tools/%s.py' % t for t in TOOLS]:
            src = os.path.join(ROOT, rel)
            if not os.path.exists(src):
                missing.append(rel)
                continue
            z.write(src, '%s/%s' % (name, rel))
            files[rel] = src
        write_manifest(z, name, files, 'source')
        for d in EMPTY_DIRS:
            z.writestr('%s/%s/' % (name, d), '')
    if missing:
        print('MISSING:', missing)
        sys.exit(1)
    return out


def exe_zip():
    """PyInstaller one-folder build (one-file exes unpack to %TEMP% on every start and trip antiviruses more)."""
    work = os.path.join(ROOT, 'build')
    dist = os.path.join(work, 'dist')
    index = os.path.join(work, 'selfcheck_index.json')
    os.makedirs(work, exist_ok=True)
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'selfcheck.py'), '--index', index], check=True)
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--console', '--name', EXE_NAME,
           '--paths', os.path.join(ROOT, 'tools'), '--distpath', dist, '--workpath', os.path.join(work, 'tmp'),
           '--specpath', work, '--add-data', index + os.pathsep + '.', '--collect-all', 'capstone',
           '--exclude-module', 'matplotlib', '--exclude-module', 'pytest']
    for h in HIDDEN:
        cmd += ['--hidden-import', h]
    cmd.append(os.path.join(ROOT, 'tools', 'build_helper.py'))
    subprocess.run(cmd, check=True, cwd=work)
    app = os.path.join(dist, EXE_NAME)
    for rel in DOCS + CONFIG + ASSETS:
        os.makedirs(os.path.dirname(os.path.join(app, rel)) or app, exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), os.path.join(app, rel))
    with open(os.path.join(app, 'version.txt'), 'w', encoding='utf-8') as f:
        f.write(__version__ + '\n')
    name = 'HolyDiver-%s-win64' % __version__
    out = os.path.join(ROOT, 'dist', name + '.zip')
    files = {}
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for dirpath, _, fns in os.walk(app):
            for fn in fns:
                src = os.path.join(dirpath, fn)
                rel = os.path.relpath(src, app).replace(os.sep, '/')
                z.write(src, '%s/%s' % (name, rel))
                files[rel] = src
        write_manifest(z, name, files, 'exe')
        for d in EMPTY_DIRS:
            z.writestr('%s/%s/' % (name, d), '')
    return out


def main():
    import selfcheck
    res = selfcheck.run()
    selfcheck.save(res)
    print(selfcheck.report(res))
    if res['errors']:
        print('Self-check failed: no release.')
        sys.exit(1)
    os.makedirs(os.path.join(ROOT, 'dist'), exist_ok=True)
    outs = [source_zip()]
    if '--no-exe' not in sys.argv:
        outs.append(exe_zip())
    for o in outs:
        print(o, '%.1f MB' % (os.path.getsize(o) / 1e6))
    sums = write_sums(outs)
    if '--publish' in sys.argv:
        publish(outs + [sums])


def write_sums(zips):
    """dist/SHA256SUMS.txt: '<sha256>  <zip name>' per zip (the format sha256sum writes)."""
    path = os.path.join(ROOT, 'dist', SUMS)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for z in zips:
            f.write('%s  %s\n' % (updater.sha256_file(z), os.path.basename(z)))
    return path


def git_dirty():
    """Uncommitted changes (git status --porcelain), '' when clean or git is missing."""
    try:
        return subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ''


def git_out(args):
    """A git command's output in the repo, '' when git or the command fails."""
    try:
        return subprocess.run(['git'] + args, cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ''


def notes_for(version, log=None):
    """The release text users see before updating: the commit messages since the previous release tag (v*; the git
    history is the changelog), without the Co-Authored-By lines. log: the git log text (tests); else read from git."""
    if log is None:
        prev = git_out(['describe', '--tags', '--abbrev=0', '--match', 'v*', 'HEAD'])
        log = git_out(['log', '--format=%B', (prev + '..HEAD') if prev else '-20'])
    lines = [ln.rstrip() for ln in log.splitlines() if not ln.startswith('Co-Authored-By')]
    text = '\n'.join(lines)
    while '\n\n\n' in text:
        text = text.replace('\n\n\n', '\n\n')
    return text.strip() or 'Holy Diver %s' % version


def publish(zips):
    """GitHub release via the gh CLI: tag v<version>, the archives attached, notes from the commits (notes_for).
    Needs `gh auth login` once and config/update.json -> {"repo": "owner/name"}."""
    import json
    repo = json.load(open(os.path.join(ROOT, 'config', 'update.json'), encoding='utf-8')).get('repo')
    if not repo:
        print('config/update.json: set "repo": "owner/name"')
        sys.exit(1)
    dirty = git_dirty()
    if dirty:
        print('Uncommitted changes: commit them first, a release must match a commit.\n' + dirty)
        sys.exit(1)
    notes = notes_for(__version__)
    gh = shutil.which('gh') or r'C:\Program Files\GitHub CLI\gh.exe'
    cmd = [gh, 'release', 'create', 'v' + __version__] + list(zips) + [
        '--repo', repo, '--title', 'Holy Diver ' + __version__, '--notes', notes]
    print('gh release create v%s ...' % __version__)
    subprocess.run(cmd, check=True)


if __name__ == '__main__':
    main()
