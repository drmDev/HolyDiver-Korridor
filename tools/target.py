"""The advice target: which build the advice coaches. 'holy' (holy.py: what an option adds to holy damage per second)
or 'survival' (survival.py: how long you last under the stage's hits, times the damage your armor and regen deal).
Picked on the title screen with left / right (game_writer.GameWriter.set_target), saved in config/target.ini, carried
in ctx as `target` (esp adds it to every frame's ctx). Advice only: nothing is written to the game."""
import configparser
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402

TARGET_CFG = os.path.join(ROOT, 'config', 'target.ini')

# key -> the picker's name and effect line
TARGETS = {
    'holy': dict(name='Holy', effect='Holy damage first'),
    'survival': dict(name='Survival', effect='Armor and regen first'),
}
ORDER = ('holy', 'survival')
DEFAULT = 'holy'

TEMPLATE = """; KORRIDOR build target: which build the helper's advice coaches.
; Picked on the title screen with left / right (arrow keys or the D-pad); this file keeps the choice.

[target]
; One of: holy, survival.
;
;   holy       every option judged by what it adds to holy damage per second
;   survival   every option judged by how long you last under the stage's hits (armor, regen, max HP), times the
;              damage your armor and regen deal (Holy Bash, Damocles, Revenge, Avenge); plain damage counts for nothing
build = holy
"""


def parse(text):
    """'survival' / 'Survival' / the picker's name -> key; None when not recognised."""
    t = (text or '').strip().strip('"\'').lower()
    for key, p in TARGETS.items():
        if t in (key, p['name'].lower()):
            return key
    return None


def load(path=None, log=lambda s: None):
    """The target key from the ini (written with the default when missing); an unknown value is the default."""
    path = path or TARGET_CFG
    if not os.path.exists(path):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(TEMPLATE)
        except OSError as ex:
            log('target.ini not written: %s' % ex)
        return DEFAULT
    cp = configparser.ConfigParser(inline_comment_prefixes=(';', '#'))
    try:
        cp.read(path, encoding='utf-8')
    except configparser.Error as ex:
        log('target.ini unreadable (%s), using %s' % (ex, DEFAULT))
        return DEFAULT
    raw = cp.get('target', 'build', fallback=DEFAULT)
    key = parse(raw)
    if key is None:
        log('target.ini: unknown target %r, using %s' % (raw, DEFAULT))
    return key or DEFAULT


def save(key, path=None):
    """Write `build = key`, keeping the file's comments (the template when the file or its line is missing)."""
    path = path or TARGET_CFG
    text = None
    if os.path.exists(path):
        with open(path, encoding='utf-8', newline='') as f:
            text = f.read()
    pat = re.compile(r'^build[ \t]*=.*$', re.M)
    if text is None or not pat.search(text):
        text = TEMPLATE
    text = pat.sub('build = %s' % key, text, count=1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def of(ctx):
    """The target a ctx asks for: ctx['target'] when known, else the default."""
    t = (ctx or {}).get('target')
    return t if t in TARGETS else DEFAULT


def survival(ctx):
    return of(ctx) == 'survival'
