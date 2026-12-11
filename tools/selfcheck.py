"""Self-check after a game update: is everything the helper relies on still there?

Automatic, no game files leave the machine:
  1. every (Class, field) the code reads from memory still exists in the game metadata (scanned from tools/*.py);
  2. catalog sanity: items, shops, boss patterns, catacomb map;
  3. what changed against the previous catalog (items added / removed / repriced / rebalanced);
  4. what the Holy calculator cannot see: bonus types it reads (holy.BONUS_TYPES) that the game's BonusType
     enum no longer has;
  5. (optional) the running game: memory reading works (state, save, a level when you are in one);
  6. the enums the code reads by number (live.GAME_STATES, crowd.GAME_DAMAGE_TYPES) against the game's, and the Unity
     version against the one the native offsets were checked on (gamebuild.UNITY_CHECKED);
  7. safe mode: `off`, the memory writers (WRITERS) whose fields, enum or engine the checks above found changed:
     build_helper hands it to game_writer.GameWriter, which leaves them alone until a check passes again (or the
     mod runs with --trust-update).
Result: logs/selfcheck.txt + a short summary for the helper's status line. `python tools/selfcheck.py [--live]`
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)

FIELD_RE = [re.compile(r"\b(?:num|ptr|off|static|fields)\(\s*[^,()]*,?\s*'(\w+)',\s*'(\w+)'"),
            re.compile(r"\b(?:off|static)\(\s*'(\w+)',\s*'(\w+)'")]
LAYOUT_RE = re.compile(r"block_layout\(\s*'(\w+)',\s*dict\(([^)]*)\)")     # esp_scene's packed reads: fields as keys
LAYOUT_KEY = re.compile(r"(\w+)\s*=")
SKIP_CLASSES = {'ItemConfig'}            # read through learned subclasses as well; checked via the catalog
# the memory writers and what they rely on: fields (all must exist), enums read by number, the Unity engine version
WRITERS = {
    'rosary': dict(name='Rosaries (difficulty, F1)', enums=('GameState',),
                   fields=(('Data', 'saveFile'), ('SaveFile', 'currentGameSave'), ('GameSave', 'itemIDs'),
                           ('GameSave', 'started'), ('ItemConfig', 'ItemId'), ('MainManager', 'gameState'))),
    'speed': dict(name='game speed', enums=('GameState',), unity=True, fields=(('MainManager', 'gameState'),)),
}


def _index():
    """Packed with the exe (no .py sources there): fields scanned at build time."""
    from paths import BUNDLE
    try:
        return json.load(open(os.path.join(BUNDLE, 'selfcheck_index.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None


def write_index(path):
    """Build step: save what the checks would scan from the sources."""
    json.dump(dict(fields=sorted(used_fields(force_source=True))), open(path, 'w', encoding='utf-8'))


def used_fields(force_source=False):
    """(Class, field) pairs the runtime code reads, scanned from the source (dev tools excluded)."""
    if not force_source and not glob.glob(os.path.join(TOOLS, '*.py')):
        idx = _index()
        return {tuple(p) for p in idx['fields']} if idx else set()
    pairs = set()
    for p in glob.glob(os.path.join(TOOLS, '*.py')):
        src = open(p, encoding='utf-8').read()
        for rx in FIELD_RE:
            for cls, field in rx.findall(src):
                if cls[0].isupper() and cls not in SKIP_CLASSES:
                    pairs.add((cls, field))
        for cls, body in LAYOUT_RE.findall(src):
            pairs.update((cls, field) for field in LAYOUT_KEY.findall(body))
    return pairs


def enum_changes(types, name, ours):
    """(errors, warns) of the game's enum `name` against ours ({value: member}): a member that moved or vanished is an
    error (every read of it is wrong), one the game added is a warning."""
    t = types.get(name)
    if t is None:
        return ['enum %s no longer in the game' % name], []
    game = t.get('consts') or {}
    errors = ['%s.%s is %s in the game, %d here' % (name, m, game[m] if m in game else 'gone', v)
              for v, m in sorted(ours.items()) if game.get(m) != v]
    new = sorted(m for m in game if m not in ours.values())
    return errors, ['%s has new members: %s' % (name, ', '.join(new))] if new else []


def unity_change(unity):
    """A warning when the game's Unity branch is not the one the native offsets were checked on, else None."""
    import gamebuild
    branch = gamebuild.unity_branch(unity)
    if branch and branch != gamebuild.UNITY_CHECKED:
        return ('Unity %s, the native offsets (unitynative, heapscan, esp_scene) and the speed finder were checked on '
                '%s' % (unity, gamebuild.UNITY_CHECKED))
    return None


def _enum_of(error):
    """The enum an enum_changes error is about: 'GameState' of 'GameState.pause is 3 ...' and of 'enum GameState ...'."""
    return error.split(' ')[1] if error.startswith('enum ') else error.split('.')[0]


def writers_off(types, unity, enum_errors):
    """{writer: reason} for every memory writer (WRITERS) that must stay off: a field it writes or reads gone, an
    enum it reads by number changed, or (speed) another Unity branch."""
    off = {}
    for key, w in WRITERS.items():
        why = ['%s.%s gone' % p for p in w['fields'] if p[0] not in types or not has_field(types, *p)]
        why += [e for e in enum_errors if _enum_of(e) in w['enums']]
        if w.get('unity') and unity_change(unity):
            why.append('Unity %s' % unity)
        if why:
            off[key] = '; '.join(why)
    return off


def metadata_fields():
    js = json.load(open(os.path.join(ROOT, 'dump', 'types.json'), encoding='utf-8'))
    types = {}
    for t in js:
        if t['image'] == 'Assembly-CSharp.dll':
            types[t['type']] = t
    return types


def has_field(types, cls, field):
    seen = 0
    while cls in types and seen < 10:
        if field in types[cls]['fields']:
            return True
        cls = types[cls]['parent']
        seen += 1
    return False


def holy_gaps(cat):
    """The bonus types the Holy calculator reads (holy.BONUS_TYPES) that the game no longer has: a game update renamed
    or dropped them, and the advice no longer sees what they did. Checked against the game's BonusType enum
    (cat.bonus_types) when the catalog has it, else against the bonuses items give."""
    import holy
    have = getattr(cat, 'bonus_types', None) or {b.get('type') for it in cat.items.values()
                                                 for b in it.get('bonuses') or ()}
    return [t for t in holy.BONUS_TYPES if t not in have]


def run(live=False):
    errors, warns, notes, off = [], [], [], {}
    import catalog as C
    try:
        cat = C.Catalog()
    except Exception as ex:
        return dict(errors=['cannot read the catalog: %s' % ex], warns=[], notes=[], off={})
    # 1. fields; 6. enums and the engine; 7. the writers they leave off
    try:
        types = metadata_fields()
        import crowd
        import gamebuild
        import live as L
        enum_errors = []
        for name, ours in (('GameState', L.GAME_STATES), ('DamageType', dict(enumerate(crowd.GAME_DAMAGE_TYPES)))):
            e, w = enum_changes(types, name, ours)
            enum_errors += e
            warns += w
        errors += enum_errors
        unity = (gamebuild.current() or {}).get('unity')
        if unity_change(unity):
            warns.append(unity_change(unity))
        off = writers_off(types, unity, enum_errors)
        for key, why in sorted(off.items()):
            errors.append('%s off until a check passes: %s' % (WRITERS[key]['name'], why))
        missing = sorted('%s.%s' % p for p in used_fields() if p[0] in types and not has_field(types, *p))
        gone = sorted({p[0] for p in used_fields() if p[0] not in types and not p[0].startswith(('List', 'System'))})
        if missing:
            errors.append('fields no longer in the game: ' + ', '.join(missing))
        if gone:
            warns.append('classes not found in the metadata (may be Unity / not Assembly-CSharp): ' + ', '.join(gone))
    except FileNotFoundError:
        warns.append('no dump/types.json: field check skipped (run update_data.py --force)')
        off = {k: 'no dump/types.json to check against' for k in WRITERS}
    # 2. catalog sanity
    if len(cat.items) < 100:
        errors.append('too few items in the catalog: %d' % len(cat.items))
    bad = [i for i, it in cat.items.items() if it['price'] < 0 or it['price'] > 1e6]
    if bad:
        errors.append('odd prices: %s' % ', '.join(bad[:8]))
    if len(cat.shops) < 5:
        warns.append('shops in the catalog: %d' % len(cat.shops))
    # 3. changes against the previous catalog
    prev_p = os.path.join(ROOT, 'data', 'catalog_prev.json')
    added = []
    if os.path.exists(prev_p):
        try:
            prev = {i['id']: i for i in json.load(open(prev_p, encoding='utf-8'))['items']}
            cur = {i['id']: i for i in json.load(open(os.path.join(ROOT, 'data', 'catalog.json'),
                                                     encoding='utf-8'))['items']}
            added, removed = sorted(set(cur) - set(prev)), sorted(set(prev) - set(cur))
            changed = sorted(k for k in set(cur) & set(prev)
                             if (cur[k]['price'], cur[k]['bonuses'], cur[k]['currency']) !=
                             (prev[k]['price'], prev[k]['bonuses'], prev[k]['currency']))
            if added:
                notes.append('new items: ' + ', '.join(cat.name(i) for i in added))
            if removed:
                notes.append('removed items: ' + ', '.join(removed))
            if changed:
                notes.append('changed (price/bonuses): ' + ', '.join(cat.name(i) for i in changed))
        except Exception as ex:
            warns.append('comparison with the previous catalog failed: %s' % ex)
    # 4. what the Holy calculator cannot see
    try:
        gaps = holy_gaps(cat)
        if gaps:
            warns.append('bonus types the Holy advice reads that the game no longer has: ' + ', '.join(gaps))
    except Exception as ex:
        warns.append('holy check failed: %s' % ex)
    # 5. the running game
    if live:
        try:
            import live as L
            lv = L.Live()
            lv.attach()
            st = lv.read()
            if st.get('started') is None:
                errors.append('the game is running, but the save in memory cannot be read (Data.saveFile)')
            else:
                notes.append('game memory readable: run %s' % ('ongoing' if st.get('started') else 'not in progress'))
            if st.get('in_level') and st.get('state') is None:
                errors.append('a level is running, but MainManager cannot be read')
        except Exception as ex:
            notes.append('the game is not running: live check skipped (%s)' % str(ex)[:60])
    return dict(errors=errors, warns=warns, notes=notes, off=off)


def report(res):
    lines = []
    for k, title in (('errors', 'ERRORS'), ('warns', 'Warnings'), ('notes', 'Changes')):
        if res[k]:
            lines.append(title + ':')
            lines += ['  - ' + x for x in res[k]]
    return '\n'.join(lines) or 'All fine.'


def summary(res):
    if res.get('off'):
        return ('game update: %s off until it is checked (logs\\selfcheck.txt)'
                % ', '.join(WRITERS[k]['name'] for k in sorted(res['off'])), 'bad')
    if res['errors']:
        return 'game update broke something: details in logs\\selfcheck.txt', 'bad'
    if res['warns']:
        return 'game updated: new content the helper cannot rate yet (logs\\selfcheck.txt)', 'warn'
    return None, 'ok'


def save(res):
    os.makedirs(os.path.join(ROOT, 'logs'), exist_ok=True)
    import time
    with open(os.path.join(ROOT, 'logs', 'selfcheck.txt'), 'w', encoding='utf-8') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M:%S\n') + report(res) + '\n')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if '--index' in sys.argv:
        write_index(sys.argv[sys.argv.index('--index') + 1])
        sys.exit(0)
    r = run(live='--live' in sys.argv)
    save(r)
    print(report(r))
    sys.exit(1 if r['errors'] else 0)
