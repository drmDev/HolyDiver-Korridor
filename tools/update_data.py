"""Rebuild everything derived from the game files when the game was updated (read-only on the game).

Checks the installed game's fingerprint (gamebuild.py: GameAssembly.dll's SHA-1) against data/game_build.json, the build
the data was made from; on mismatch re-dumps metadata, catalog, PlayerSettings and the class-slot cache. The same when
the mod's own extraction changed (DATA_SCHEMA, recorded beside the build): a mod update that reads new fields brings
its data along. Usage: python tools/update_data.py [--force]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gamebuild  # noqa: E402
import gamepath  # noqa: E402
GAME = gamepath.find() or ''
DATA = os.path.join(GAME, 'KORRIDOR_Data')
# bump when the extraction (extract_catalog, player_settings, extract_text, memreader's slot cache) writes something new
# that the code needs: every install rebuilds its data once on the update that brings it. Data made before the number
# existed counts as 1.
DATA_SCHEMA = 1


def outdated():
    if not GAME:
        return False                  # game folder not found: keep the data we ship / have
    for need in ('catalog.json', 'player_settings.json', 'text_KORRIDOR_Textual_Content.csv'):
        if not os.path.exists(os.path.join(ROOT, 'data', need)):
            return True               # first run of a fresh install: the data is made from the player's own game
    fp = gamebuild.current(fresh=True)
    if fp is None:
        return False
    made = gamebuild.data_build()
    if made is None:                  # data from before 0.9159: made for this build when the DLL's size matches
        try:
            cached = json.load(open(os.path.join(ROOT, 'data', 'klass_slots.json')))['dll_size']
        except Exception:
            return True
        if cached != fp['dll_size']:
            return True
        gamebuild.save_data_build(fp)
        return False
    return made.get('dll_sha1') != fp['dll_sha1'] or made.get('data_schema', 1) != DATA_SCHEMA


def rebuild():
    # keep the previous catalog: selfcheck.py reports what the update changed
    cur = os.path.join(ROOT, 'data', 'catalog.json')
    if os.path.exists(cur):
        import shutil
        shutil.copyfile(cur, os.path.join(ROOT, 'data', 'catalog_prev.json'))
    # every step runs inside this process: an exe build has no separate python.exe to start scripts with
    import contextlib
    import io
    import json as _json
    import traceback
    dump_dir = os.path.join(ROOT, 'dump')
    data_dir = os.path.join(ROOT, 'data')
    types_json = os.path.join(dump_dir, 'types.json')
    os.makedirs(data_dir, exist_ok=True)

    def metadata():
        import dump_metadata
        dump_metadata.main(os.path.join(DATA, 'il2cpp_data', 'Metadata', 'global-metadata.dat'), dump_dir)

    def catalog():
        import extract_catalog
        extract_catalog.main(DATA, types_json, os.path.join(data_dir, 'catalog.json'))

    def settings():
        import player_settings
        res = player_settings.decode(DATA, types_json)
        with open(os.path.join(data_dir, 'player_settings.json'), 'w', encoding='utf-8') as f:
            _json.dump(res, f, indent=1)

    def text():
        import extract_text
        extract_text.main(DATA, os.path.join(data_dir, 'text_KORRIDOR_Textual_Content.csv'))

    def slots():
        import memreader
        memreader.build_slot_cache()

    for name, step in (('dump_metadata', metadata), ('extract_catalog', catalog), ('player_settings', settings),
                       ('extract_text', text), ('memreader slots', slots)):
        try:
            with contextlib.redirect_stdout(io.StringIO()):          # the steps print progress for the console
                step()
        except BaseException as ex:                                   # SystemExit included
            raise RuntimeError('%s failed: %s' % (name, ''.join(traceback.format_exception_only(type(ex), ex)).strip()))
    fp = gamebuild.current(fresh=True)
    if fp is not None:
        gamebuild.save_data_build(dict(fp, data_schema=DATA_SCHEMA))  # outdated() is False until the next update

if __name__ == '__main__':
    if '--force' in sys.argv or outdated():
        rebuild()
        print('rebuilt for the new game version')
    else:
        print('up to date')
