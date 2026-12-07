"""What is in the game: the item catalog extracted from the player's game files (data/catalog.json, texts,
PlayerSettings), item helpers, and the two game formulas the overlay needs, max HP and armor (docs/FORMULAS.md),
for the danger marks and the HP ring. No advice here: that is archetypes.py (the build) and advice.py (choices)."""
import csv
import io
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
TEXT_COLUMN = 1                    # English column of the game's KORRIDOR Textual Content table

# the gem a gem buff multiplies (ItemConfig bonus type -> gem id)
GEM_BUFF_TARGET = {'fireRateGemBuff': 'gem_reload', 'damageGemBuff': 'gem_damage', 'regenGemBuff': 'gem_regen',
                   'armorGemBuff': 'gem_armor', 'holyGemBuff': 'gem_holy'}


class Catalog:
    def __init__(self, root=ROOT, lang_col=TEXT_COLUMN):
        c = json.load(open(os.path.join(root, 'data', 'catalog.json'), encoding='utf-8'))
        self.items = {}
        for i in c['items']:
            self.items.setdefault(i['id'], i)
        self.shops = {s['shopName']: [x for x in s['offeredItems'] if x] for s in c['shops']}
        self.shop_slots = {s['shopName']: (s.get('tail') or [0, 0, 3])[2] or 3 for s in c['shops']}
        self.enums = c['enums']
        ps = json.load(open(os.path.join(root, 'data', 'player_settings.json'), encoding='utf-8'))
        self.settings = {k: v['value'] for k, v in ps.items()}
        self.enemies = {k: v['baseHpPerStage'] for k, v in c.get('enemies', {}).items() if v['baseHpPerStage']}
        self.text = {}
        p = os.path.join(root, 'data', 'text_KORRIDOR_Textual_Content.csv')
        if os.path.exists(p):
            for row in csv.reader(io.StringIO(open(p, encoding='utf-8').read())):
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
# Player.HasBloodEffect(): bloodlust stacks start only with one of these
BLOOD_ON = {'bloodlustReloadSpeedMultiplier', 'bloodlustRegenMultiplier', 'bloodlustSideCannonsPairBonus',
            'bloodbileDamage', 'bloodbileDuration', 'bloodbileSlow', 'bloodbat'}


def has_holy(S):
    return any(S.get(t, 0) > 0 for t in HOLY_ON)


def has_blood(S):
    return any(S.get(t, 0) > 0 for t in BLOOD_ON)


def gem_of_bonus(cat, btype):
    """The gem a bonus multiplies: a gem buff (holyGemBuff -> gem_holy) or a priest double drop
    (priestsGive2Gems_Holy -> gem_holy); None for any other bonus. `cat` is unused (kept for call sites)."""
    if btype in GEM_BUFF_TARGET:
        return GEM_BUFF_TARGET[btype]
    if btype.startswith('priestsGive2Gems_'):
        return 'gem_' + btype.split('_', 1)[1].lower()
    return None


def vitals(cat, ids, ctx):
    """Max HP and armor from the game's formulas (docs/FORMULAS.md), for the danger marks and the HP ring:
    MaxHP() = (baseHP + maxHPPerLevel*(stage+1) + HPPerMark*marks + teeth*10) * max(1e-5, 1 + healthMultiplier/100)
    Armor() = round((armor + gold/1000*goldToArmor) * (1 + armorMultiplier/100))"""
    P = cat.settings
    S = totals(cat, ids)
    gold_k = (ctx.get('gold', 0) or 0) / 1000.0
    armor = int((S['armor'] + S['goldToArmor'] * gold_k) * (1 + S['armorMultiplier'] / 100) + 0.5)
    hp_per_mark = max(1, P['baseHPPerMark'] + S['hpPerMark'])
    hp = (P['baseHP'] + S['maxHPPerLevel'] * ((ctx.get('stage', 0) or 0) + 1) + hp_per_mark * (ctx.get('marks', 0) or 0)
          + 10 * (ctx.get('teeth', 0) or 0)) * max(1e-5, 1 + S['healthMultiplier'] / 100)
    return dict(hp=hp, armor=armor)
