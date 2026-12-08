"""What is in the game: the item catalog extracted from the player's game files (data/catalog.json, texts,
PlayerSettings), item helpers, and the game's formulas the engine needs (docs/FORMULAS.md): max HP and armor
(`vitals`), the marginal gains of the damage and fire rate gems, the survival needs and the damage gauge
(`offense_gains`, `survival_needs`, `damage_need`, from the game's enemy table). No advice here: that is archetypes.py (the build) and advice.py (choices)."""
import csv
import io
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
TEXT_COLUMN = 1                    # English column of the game's KORRIDOR Textual Content table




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
# Player.HasBloodEffect(): bloodlust stacks start only with one of these
BLOOD_ON = {'bloodlustReloadSpeedMultiplier', 'bloodlustRegenMultiplier', 'bloodlustSideCannonsPairBonus',
            'bloodbileDamage', 'bloodbileDuration', 'bloodbileSlow', 'bloodbat'}


# Player.HasHolyFervor(): any of these above 0 gives the build a holy fervor window, and then the holy cooldown never
# drops below the window's length (read from GameAssembly.dll: reload speed, regen, side cannons, holy damage, pierce,
# armor, hammer, laser and movespeed in fervor)
HOLY_FERVOR = {'holyFervorReloadSpeedMultiplier', 'holyRegen', 'holySideCannonsPairBonus', 'holyDamage', 'holyPierce',
               'holyArmor', 'holyHammer', 'holyLaser', 'holyMovespeed'}


def has_holy(S):
    return any(S.get(t, 0) > 0 for t in HOLY_ON)


def has_blood(S):
    return any(S.get(t, 0) > 0 for t in BLOOD_ON)


def gem_of_bonus(cat, btype):
    """The gem a bonus gives more of: a priest double drop (priestsGive2Gems_Holy -> gem_holy); None for any other
    bonus. The paints' gem buffs (holyGemBuff...) are NOT: in the game's own text they are pickup effects that never
    raise the gem's stat ('Gray Gems give you a temporary movement speed bonus', 'Holy Gems give you 50 gold').
    `cat` is unused (kept for call sites)."""
    if btype.startswith('priestsGive2Gems_'):
        return 'gem_' + btype.split('_', 1)[1].lower()
    return None


def offense_gains(cat, ids, dmg_gem='gem_damage', rate_gem='gem_reload', bloodlust_stacks=0):
    """(damage gain, fire rate gain): how much one more Damage gem and one more Fire Rate gem raise damage per second,
    each as a share of what you have (docs/FORMULAS.md). DPS = Damage() x ReloadSpeed():
    Damage() = (baseDamage + T(baseDamage)) x multiplier, so +a base damage adds a / (baseDamage + T(baseDamage));
    ReloadSpeed() = (1 + (T(fireRate) + bloodlust stacks x T(bloodlust)) / 100) x ..., so +b fire rate adds
    b / (100 + that sum). The multipliers cancel. Each gem's amount comes from its own bonus (1 and 5 in the game)."""
    S = totals(cat, ids)

    def amount(gem, bonus, default):
        return next((b['amount'] for b in (cat.items.get(gem) or {}).get('bonuses', ()) if b['type'] == bonus), default)
    base = (getattr(cat, 'settings', None) or {}).get('baseDamage', 6) + S['baseDamage']
    pool = 100 + S['fireRate'] + bloodlust_stacks * S['bloodlustReloadSpeedMultiplier']
    return amount(dmg_gem, 'baseDamage', 1.0) / max(1.0, base), amount(rate_gem, 'fireRate', 5.0) / max(1.0, pool)


def damage_power(cat, ids, source_runes=()):
    """(power, weapons): an index of your damage per second, not the game's number. One shot is
    (baseDamage + T(baseDamage)) x damage multiplier (docs/FORMULAS.md), fired at the fire rate pool (100 + T(fireRate))
    / 100, and every damage source rune you hold (the holy spells: Holy Laser strikes on every shot, the others add
    their own hits) counts as one more weapon beside the gun. Only compared with the stage's typical enemy HP."""
    S = totals(cat, ids)
    base = (getattr(cat, 'settings', None) or {}).get('baseDamage', 6) + S['baseDamage']
    shot = base * (1 + S['damageMultiplier'] / 100.0)
    pool = max(0.1, (100 + S['fireRate']) / 100.0)
    weapons = 1 + sum(1 for i in ids if i in source_runes)
    return shot * pool * weapons, weapons


def damage_need(cat, ids, ctx, source_runes, target):
    """(need 0..1, power, enemy HP, weapons): how far your damage is below `target` (the index per point of a typical
    enemy's HP on this stage, from the game's enemy table). None without enemy data."""
    enemy = typical_enemy_hp(cat, ctx.get('stage', 0))
    if not enemy:
        return None
    power, weapons = damage_power(cat, ids, source_runes)
    need = max(0.0, min(1.0, 1 - (power / enemy) / target))
    return need, power, enemy, weapons


def holy_share(ids, source_runes):
    """The share of your damage that is holy, 0..1: each holy spell you hold (damage source rune) is one more weapon
    beside the gun (damage_power), so n spells are n / (1 + n). 0 with none: holy cooldown then cools nothing."""
    n = sum(1 for i in ids if i in source_runes)
    return n / (1.0 + n)


def base_damage_share(ids, source_runes, scaling_runes):
    """The share of your damage that base damage and fire rate raise, 0..1: the gun and the holy spells in
    `scaling_runes` (Holy Laser strikes with Damage() on every shot) scale with them, the other holy spells (Bash is
    armor x 3, Collapse max HP, Bullet holy damage) do not. Weapons are the gun plus every source rune you hold
    (damage_power), so it is (1 + scaling spells held) / (1 + spells held)."""
    n = sum(1 for i in ids if i in source_runes)
    scaling = sum(1 for i in ids if i in scaling_runes)
    return (1.0 + scaling) / (1.0 + n)


def holy_cooldown_gain(cat, ids, gem='gem_holy', amount=None):
    """dict(gain, cooldown, after, floor, reduction): how much more `amount` % of holy cooldown reduction (default: one
    Holy gem's) raises how often the holy effects fire. HolyCooldown() = baseHolyCooldown / (1 + T(holyCooldown)/100), never below HolyFervorDuration() = baseHolyDuration
    x (1 + T(holyFervorDuration)/100) when the build has a holy fervor (HOLY_FERVOR); the casts per second are the inverse,
    so `a` % more adds cooldown / after - 1 (a / (100 + T) below the floor, nothing at the floor). The boss fight's
    extra halving (bossBonusHolyCooldownReduction) is not counted."""
    S = totals(cat, ids)
    P = getattr(cat, 'settings', None) or {}
    if amount is None:
        amount = next((b['amount'] for b in (cat.items.get(gem) or {}).get('bonuses', ()) if b['type'] == 'holyCooldown'), 3.0)
    base = P.get('baseHolyCooldown', 14.0)
    floor = P.get('baseHolyDuration', 3.0) * (1 + S['holyFervorDuration'] / 100.0)         if any(S.get(t, 0) > 0 for t in HOLY_FERVOR) else 0.0
    cd = max(floor, base / (1 + S['holyCooldown'] / 100.0))
    after = max(floor, base / (1 + (S['holyCooldown'] + amount) / 100.0))
    return dict(gain=cd / after - 1, cooldown=cd, after=after, floor=floor, reduction=S['holyCooldown'])


def typical_enemy_hp(cat, stage):
    """The middle enemy's base HP on this stage (bosses and unset/endless values left out), from the game's own
    OpponentConfig.baseHpPerStage. A hit from an enemy that reaches you is its remaining HP minus Armor() (docs/
    FORMULAS.md), so this is the size armor is measured against. None when the catalog has no enemy data."""
    hps = []
    for hp in getattr(cat, 'enemies', {}).values():
        if not hp or hp[0] >= 10000 or len(hp) < 2:
            continue
        v = hp[min(max(int(stage or 0), 0), len(hp) - 1)]
        if 1 < v < 1e9:
            hps.append(v)
    hps.sort()
    return hps[len(hps) // 2] if hps else None


def survival_needs(cat, ids, ctx, regen_target, armor_share):
    """(regen need, armor need, regen share, armor share), each need 0..1 = how far you are below the target:
    regen as a share of max HP per second against regen_target, armor against armor_share of a typical enemy's HP
    on this stage (so armor that absorbs a tenth of a hit is 'enough'). Without enemy data armor's need is 0.5."""
    S = totals(cat, ids)
    v = vitals(cat, ids, ctx)
    regen = max(0.0, 12 + S['regen']) * (1 + S['regenMultiplier'] / 100.0) / max(1.0, v['hp'])
    enemy = typical_enemy_hp(cat, ctx.get('stage', 0))
    armor = v['armor'] / enemy if enemy else None
    need = lambda have, target: max(0.0, min(1.0, 1 - have / target))       # noqa: E731
    return (need(regen, regen_target), need(armor, armor_share) if armor is not None else 0.5, regen, armor)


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
