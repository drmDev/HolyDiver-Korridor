"""What is in the game: the item catalog extracted from the player's game files (data/catalog.json, texts,
PlayerSettings), item helpers, and max HP and armor from the game's formulas (`vitals`, docs/FORMULAS.md). No advice
here: holy.py is the Holy calculator and advice.py the choices made from it."""
import csv
import io
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
TEXT_COLUMN = 1                    # English column of the game's KORRIDOR Textual Content table
# LevelSettings.levels in order: GameSave.currentLevel indexes it. A run starts in Anagni (Play), Cluny (Sleep) or
# Toulouse (Descend: SaveFile.descending, Player.StartNewGame), and the catacomb door picks each next one. Enemy HP
# follows the stage (OpponentHealth.SetMaxHP: baseHpPerStage[currentStage + MainManager.endlessLevel]), not the level.
LEVELS = ('Anagni', 'Cluny', 'Toulouse', 'Marseille', 'Inab', 'Sorbonne')


def level_name(level):
    """'Toulouse' for GameSave.currentLevel 2; 'level N' outside the table; None for None."""
    if level is None:
        return None
    return LEVELS[level] if 0 <= level < len(LEVELS) else 'level %s' % level




def _read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


class Catalog:
    def __init__(self, root=ROOT, lang_col=TEXT_COLUMN):
        c = _read_json(os.path.join(root, 'data', 'catalog.json'))
        self.items = {}
        for i in c['items']:
            self.items.setdefault(i['id'], i)
        self.shops = {s['shopName']: [x for x in s['offeredItems'] if x] for s in c['shops']}
        self.shop_slots = {s['shopName']: (s.get('tail') or [0, 0, 3])[2] or 3 for s in c['shops']}
        ps = _read_json(os.path.join(root, 'data', 'player_settings.json'))
        self.settings = {k: v['value'] for k, v in ps.items()}
        self.enemies = {k: v['baseHpPerStage'] for k, v in c.get('enemies', {}).items() if v['baseHpPerStage']}
        self.enemy_assets = {k: v.get('asset') for k, v in c.get('enemies', {}).items()}   # OpponentConfig_*
        self.bonus_types = set((c.get('enums') or {}).get('BonusType', {}).values())   # the game's BonusType enum
        self.text = {}
        p = os.path.join(root, 'data', 'text_KORRIDOR_Textual_Content.csv')
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                rows = list(csv.reader(io.StringIO(f.read())))
            for row in rows:
                if len(row) > lang_col:
                    self.text[row[0]] = (row[lang_col] or row[1]).rstrip()
                    self.text.setdefault(row[0].lower(), self.text[row[0]])

    def name(self, iid):
        it = self.items.get(iid)
        if not it:
            return iid
        if it['typeName'] == 'rune':
            for k in ('RuneName_' + it['itemName'], 'RuneName_' + it['itemName'].replace(' ', '')):
                if k in self.text:
                    return self.text[k].strip()
        if it['typeName'] == 'gem':
            for k in ('GemName_' + iid.split('_', 1)[1].capitalize(), iid + '_name'):
                if k in self.text:
                    return self.text[k]
            return {'gem_armor': 'Armor gem', 'gem_damage': 'Damage gem', 'gem_regen': 'Regen gem',
                    'gem_reload': 'Fire rate gem', 'gem_holy': 'Holy gem'}.get(iid, iid)
        if it['typeName'] == 'trinket' and iid in self.text:
            return self.text[iid].strip()
        return it['itemName']


SMALL_WORDS = {'a', 'an', 'and', 'for', 'in', 'of', 'on', 'or', 'the', 'to', 'with'}


def title(text):
    """'Fire rate gem' -> 'Fire Rate Gem', 'Liver of Saint Claire' -> 'Liver of Saint Claire'. Small words stay low
    (except first); words that already have capitals (Holy, CDR, HP) are left as they are."""
    words = (text or '').split(' ')
    out = []
    for i, w in enumerate(words):
        if i and w.lower() in SMALL_WORDS:
            out.append(w)
        else:
            out.append(w[:1].upper() + w[1:])
    return ' '.join(out)


def norm_id(iid):
    """Live/save ids carry suffixes: 'rune_burst-permanent', 'trinket_armordamage-rome1'."""
    return iid.split('-', 1)[0] if iid else iid


def item_kind(cat, iid):
    """'rune', 'gem', 'trinket' or None for an id the catalog does not know."""
    it = cat.items.get(iid)
    return it['typeName'] if it else None


def totals(cat, ids):
    """{bonus type: summed amount} over the items in `ids` (Player.TotalAmountFromBonusType)."""
    s = defaultdict(float)
    for iid in ids:
        it = cat.items.get(iid)
        if it:
            for b in it['bonuses']:
                s[b['type']] += b['amount']
    return s


# Player.HasHoly() = HasHolyFervor() or HasHolyAttack(): the holy effect exists only if one of these is in the build
# (read from GameAssembly.dll). Without it every other holy bonus (cooldown, duration, holy gem buff...) does nothing.
HOLY_ON = {'holyFervorReloadSpeedMultiplier', 'holyRegen', 'holySideCannonsPairBonus', 'holyDamage', 'goldToHolyDamage',
           'holyPierce', 'holyBulletPierce', 'holyArmor', 'holyHammer', 'holyLaser', 'holyMovespeed', 'holyBulletDamage',
           'holyBashAmount', 'holyCollapseDamageMultiplier'}
# Player.HasHolyFervor(): any of these above 0 gives the build a holy fervor window, and then the holy cooldown never
# drops below the window's length (read from GameAssembly.dll: reload speed, regen, side cannons, holy damage, pierce,
# armor, hammer, laser and movespeed in fervor)
HOLY_FERVOR = {'holyFervorReloadSpeedMultiplier', 'holyRegen', 'holySideCannonsPairBonus', 'holyDamage', 'holyPierce',
               'holyArmor', 'holyHammer', 'holyLaser', 'holyMovespeed'}


def has_holy(S):
    return any(S.get(t, 0) > 0 for t in HOLY_ON)


def vitals(cat, ids, ctx):
    """Max HP and armor from the game's formulas (docs/FORMULAS.md), for the danger marks and the HP ring:
    MaxHP() = (baseHP + maxHPPerLevel*(stage+1) + HPPerMark*marks + teeth*10) * max(1e-5, 1 + healthMultiplier/100)
    Armor() = round((armor + gold/1000*goldToArmor) * (1 + armorMultiplier/100))
    Regen() = max(0, baseRegen + regen + gold/1000*goldToRegen) * (1 + regenMultiplier/100) / (1 + regenSlow/100)
              (the level multiplier, bloodlust and holy regen left out; advice.fallback's pickup heal)"""
    P = cat.settings
    S = totals(cat, ids)
    gold_k = (ctx.get('gold', 0) or 0) / 1000.0
    armor = int((S['armor'] + S['goldToArmor'] * gold_k) * (1 + S['armorMultiplier'] / 100) + 0.5)
    hp_per_mark = max(1, P['baseHPPerMark'] + S['hpPerMark'])
    hp = (P['baseHP'] + S['maxHPPerLevel'] * ((ctx.get('stage', 0) or 0) + 1) + hp_per_mark * (ctx.get('marks', 0) or 0)
          + 10 * (ctx.get('teeth', 0) or 0)) * max(1e-5, 1 + S['healthMultiplier'] / 100)
    regen = (max(0.0, P.get('baseRegen', 12.0) + S['regen'] + S['goldToRegen'] * gold_k)
             * (1 + S['regenMultiplier'] / 100) / (1 + S['regenSlow'] / 100))
    return dict(hp=hp, armor=armor, regen=regen)
