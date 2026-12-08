"""What a build is, and what an item is worth to it (config/archetypes.json). Every piece of advice (advice.py)
decides from build_value.

Three layers, top to bottom in this file:

  Strategy   one build archetype (Holy, Status, Heavy...). Every strategy is asked the same questions (how far has
             the build gone into me? what is this rune worth to me? is this item my gear? light or heavy? what does
             the panel say?) and answers them from its config entry. A new question is a new method with a default,
             so an archetype that does not mention it answers "nothing"; a new build is a config entry; a build whose
             logic (not just its lists and numbers) differs is a subclass registered in STRATEGY_CLASSES.
  Build      a run's build as the strategies see it: the items, the floor, each strategy's commitment, and which
             one leads (committed) or is in focus (committed, else leaned toward). Made once and passed around.
  engine     asks every strategy and settles the answer: rune_fit (plus the rules for any build: trap runes,
             general picks, wave clear vs boss damage), build_value, rank_runes, build_items, describe.

A rune is worth what it does for a build direction: a core rune is a pivot into an archetype (more so once the build
is committed to it), a support rune helps an archetype the build leans toward, a few general-purpose runes keep an
uncommitted build flexible, and anything else dilutes a committed build. Rules from the archetypes apply on top:
prerequisites (Shadow wants Portal, Destroyer wants the Liver of Saint Claire), timing (no Portal on the first floor, Aura
fades later) and wave clear vs boss damage balance.

Build value, on one 0-100 scale: a rune is fit x 100 (negative = against the build); a trinket or gem that is build
gear is worth `gear` (a gem a little less the later it comes in the archetype's gems list); anything else is None,
and the advice says nothing about it. Only the reason text is shown to the player, never the number.

Gate runes are lost after the boss: for the next floor (permanent pick, bans) only what persists counts: gems,
trinkets and permanent runes (ctx['permanent'], from the '-permanent' id suffix).
"""
import logging
import math
import os
import sys
from collections import Counter, namedtuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402
import catalog as C  # noqa: E402

log = logging.getLogger('runes')
CFG_PATH = os.path.join(ROOT, 'config', 'archetypes.json')
_cfg = None
_logged = set()


# Keys the code reads without a fallback (the config is the one place for numbers): a hand-edited file missing one
# fails at load with the names, not later with a bare KeyError. '' is the top level.
REQUIRED = {'': ['gear', 'gear_extension'],
            'value': ['lean_core', 'open_core', 'open_core_stages', 'lean_per_gem', 'lean_gems_max', 'mechanic_bonus',
                      'survival_swing'],
            'offense': ['bloodlust_stacks'], 'survival': ['early_stages', 'demote'],
            'shop': ['worth_min', 'build_chance', 'rich_gold', 'rich_min_dice', 'reroll_min_gold', 'sell_reach',
                     'sell_min'],
            'holy_gem': ['id', 'weight', 'swing', 'item_ref', 'tie', 'scaling_runes'],
            'wall': ['max_favor', 'favor_min', 'committed_min'], 'reroll': ['margin'], 'pick': ['alt_margin']}


def _check(cfg):
    missing = ['%s%s' % (sec + '.' if sec else '', k) for sec, keys in REQUIRED.items() for k in keys
               if k not in ((cfg.get(sec) if sec else cfg) or {})]
    if missing:
        raise ValueError('config/archetypes.json is missing: ' + ', '.join(missing))


def config():
    """config/archetypes.json, read once (F5 reloads the mod, and with it this file)."""
    global _cfg
    if _cfg is None:
        _cfg = C._read_json(CFG_PATH)
        _check(_cfg)
        log.info('runes: %d archetypes from %s (%s)', len(_cfg['archetypes']), CFG_PATH,
                 ', '.join(a['name'] for a in _cfg['archetypes'].values()))
    return _cfg


def persistent(cat, ids, ctx):
    """What survives the boss: everything but floor runes (permanent runes stay)."""
    perm = set(ctx.get('permanent') or ())
    return [i for i in ids if (cat.items.get(i) or {}).get('typeName') != 'rune' or i in perm]


# What an item does, grouped by the player's purpose. An archetype's config "bonuses" names families (and, for the
# odd one, a single bonus type): a build wants whole groups, not a list of effects. survival is what keeps you alive
# (armor, regen, max HP, revive); a build that wants armor wants its survival too.
BONUS_FAMILIES = {
    'survival': ('armor', 'armorMultiplier', 'baseDamagePerArmor', 'goldToArmor',
                 'regen', 'regenMultiplier', 'goldToRegen', 'maxHPPerLevel', 'revive', 'divineShield'),
    'holy': ('holyBashAmount', 'widerHolyBash', 'holyCooldown', 'holyDamage', 'goldToHolyDamage',
             'holyFervorDuration', 'holyRegen', 'holyLaser', 'holyHammer', 'holyHammerSize', 'holyBulletDamage',
             'holyBulletPierce', 'holyFervorReloadSpeedMultiplier', 'holyCollapseDamageMultiplier',
             'holyCollapseLessReduction'),
    'fire': ('fireRate', 'fireRateMultiplier', 'goldToFireRate'),
    'damage': ('baseDamage', 'damageMultiplier', 'goldToDamage'),
    # Player.HasBloodEffect (catalog.BLOOD_ON) plus what bloodlust stacks scale: duration, max stacks, regen
    'blood': ('bloodlustReloadSpeedMultiplier', 'bloodlustRegenMultiplier', 'bloodlustSideCannonsPairBonus',
              'bloodlustDuration', 'bloodlustMaxStacks', 'bloodbat', 'bloodbatDamage', 'bloodbileDamage',
              'bloodbileDuration', 'bloodbileSlow'),
}

# What makes fire rate or damage part of a build's gear (offense_split decides between their gems for such a build).
OFFENSE_BONUSES = {'fireRate', 'fireRateMultiplier', 'baseDamage', 'damageMultiplier'}
FIRE_RATE_BONUSES = {'fireRate', 'fireRateMultiplier'}
SURVIVAL_BONUSES = set(BONUS_FAMILIES['survival'])

# A stacking bonus's "gate": what the build's totals must have before the stack counts (config "stack": "gate").
STACK_GATES = {
    'holy': C.has_holy,                     # holy cooldown does nothing without a holy effect to cool down
    'blood': C.has_blood,                   # bloodlust stacks start only with a blood effect
}


def bonus_types(spec):
    """The bonus types an archetype counts as its gear: its config "bonuses", with each family name expanded."""
    out = set()
    for name in spec.get('bonuses', ()):
        out.update(BONUS_FAMILIES.get(name, (name,)))
    return out


def _bonuses(cat, iid):
    return (cat.items.get(iid) or {}).get('bonuses', ())


# One answer to "what is this rune worth": value (fit, about -0.5..1), the reason, the archetype key it feeds (None
# for a general pick), and the gate's word ('Holy', 'Flexible', 'Off-build', 'Trap').
Candidate = namedtuple('Candidate', 'value why key short')


# ---------------------------------------------------------------- the strategies

class Strategy:
    """One build archetype from config/archetypes.json, asked the same questions as every other.

    Identity: key, name, short (the gate and panel word), core, support (best first), gems (best first), trinkets,
    wanted (bonus types it counts as gear, from its families), cuts (bonus types it wants less of), rules (per-rune
    prerequisites and timing), stack (a bonus whose stacking makes its family runes worth more)."""

    def __init__(self, key, spec, cfg):
        self.key, self.spec, self.cfg = key, spec, cfg
        self.name = spec['name']
        self.short = spec.get('short') or spec['name']
        self.core = list(spec['core'])
        self.support = list(spec.get('support', ()))
        self.gems = list(spec.get('gems', ()))
        self.trinkets = list(spec.get('trinkets', ()))
        self.cuts = list(spec.get('cuts', ()))
        self.rules = spec.get('rules') or {}
        self.stack = spec.get('stack')
        self.hit_weight = spec.get('hit_weight', 1.0)       # how much more a shot is worth than its damage (per-hit effects)
        self.wanted = bonus_types(spec)

    def __repr__(self):
        return 'Strategy(%s)' % self.key

    # ---- how far the build has gone into this strategy

    def commitment(self, have, perm):
        """Core runes count 1 when permanent, 0.5 when only for this floor; support runes and trinkets count less.
        A top rune (Shadow) counts as support even when it is core: every build takes it, so it shows no direction."""
        c = self.cfg['commit']
        s = 0.0
        for r in self.core:
            if is_top(self.cfg, r):
                s += have.get(r, 0) * c['support']
                continue
            p = min(perm.get(r, 0), have.get(r, 0))
            s += p * c['permanent_core'] + (have.get(r, 0) - p) * c['floor_core']
        s += sum(have.get(r, 0) for r in self.support) * c['support']
        s += sum(have.get(t, 0) for t in self.trinkets) * c['trinket']
        return round(s, 3)

    def strength(self, score):
        """How deep a committed build is, 1-3, for the panel."""
        return 1 if score < 2 else 2 if score < 3 else 3

    # ---- what a rune is worth to this strategy

    def rune_value(self, rune, b):
        """A Candidate, or None when the rune is nothing to this strategy (or the build is not leaning its way)."""
        if rune in self.core:
            return self.core_value(rune, b)
        if rune in self.spec.get('focus', ()) and self.leaning(b):
            return Candidate(self.cfg['value']['focus'] - 0.01 * self.spec['focus'].index(rune),
                             "part of the %s build's own mechanic" % self.name, self.key, 'Synergy')
        if (rune in self.support or self.is_family_rune(b.cat, rune)) and self.leaning(b):
            return self.support_value(rune, b)
        return None

    def leaning(self, b):
        """True when the run has enough of this build (commit.lean) to lean toward it."""
        return b.scores.get(self.key, 0) >= self.cfg['commit']['lean']

    def core_value(self, rune, b):
        """A core rune: a pivot into this build, its rules (prerequisites, fading, timing) applied, more once the
        build leans toward or commits to it, less when it leads away from the build you have."""
        V = self.cfg['value']
        rule = self.rules.get(rune, {})
        syn = self.synergy(b)
        v = V['core'] * self.spec['evidence']
        why, short = 'pivot into %s (core rune)' % self.name, 'Direction' if not b.lead else 'Pivot'
        if rule.get('needs_any') and not any(b.have.get(x) for x in rule['needs_any']):
            v *= rule['without']
            why = rule.get('without_why', why)
        if rule.get('fade_per_stage'):
            f = max(rule.get('min', 0.0), 1.0 - rule['fade_per_stage'] * b.stage)
            if f < 1.0:
                v *= f
                why += '; ' + rule.get('fade_why', 'weaker later')
        if b.stage < rule.get('not_before_stage', 0):
            v = rule['early']
            why, short = rule.get('early_why', 'too early'), 'Too early'
        elif b.lead == self.key:
            v += V['committed_core']
            why, short = 'stacks your %s build (core)' % self.name, 'Core'
        elif not b.lead and v > 0 and self.leaning(b):
            v += V['lean_core']              # you have some of it already: above a survival pick
            why, short = 'builds on your %s runes (core)' % self.name, 'Core'
        elif b.lead and v > 0 and syn is not None:
            v = syn                                      # not a pivot: what you already have powers this build's runes
            why, short = 'your fire rate powers %s: it scales with hits (core rune, alongside your %s build)' % (
                self.name, b.lead_strategy.name), 'Synergy'
        elif b.lead and v > 0:
            v *= V['pivot_away']
            why += ', away from your %s build' % b.lead_strategy.name
        elif not b.focus and v > 0:
            bonus = self.open_bonus(b)
            if bonus > 0:
                v += bonus
                why += '; early: sets the direction of the run'
        v -= 0.01 * self.core.index(rune)                 # ties go to the first core rune (Holy Bash over Collapse)
        return Candidate(v, why + '. Next: ' + self.spec['next'], self.key, short)

    def synergy(self, b):
        """The value of this build's core rune for a run committed to ANOTHER build whose gear is what powers it
        (archetype "scales_with": bonus families, "scales_min"/"scales_full": how much of them in your items counts
        and where it tops out; Status: burn and plague scale with hits, so fire rate is its gear): config
        value.synergy_min rising to synergy_max. None when the build has no such link or you do not have enough yet."""
        types = bonus_types(dict(bonuses=self.spec.get('scales_with', ())))
        if not types or b.lead == self.key:
            return None
        S = C.totals(b.cat, b.ids)
        have = sum(max(0.0, S[t]) for t in types)
        low, full = self.spec.get('scales_min', 100), self.spec.get('scales_full', 300)
        if have < low:
            return None
        V = self.cfg['value']
        share = min(1.0, (have - low) / max(1.0, full - low))
        return V['synergy_min'] + (V['synergy_max'] - V['synergy_min']) * share

    def open_bonus(self, b):
        """What a core rune adds early in an open run: open_core fading to 0 by open_core_stages, plus lean_per_gem per
        gem of this build you hold (up to lean_gems_max) while that fade lasts."""
        V = self.cfg['value']
        stages = V['open_core_stages']
        fade = max(0.0, 1.0 - b.stage / stages) if stages else 0.0
        if fade <= 0:
            return 0.0
        gems = sum(b.have.get(g, 0) for g in self.gems)
        return V['open_core'] * fade + min(V['lean_gems_max'], gems * V['lean_per_gem'])

    def support_value(self, rune, b):
        """A support rune, or a rune of the build's kind: worth more the deeper the build; listed ones lose a point
        per place on the list; a rune of the build's kind gains from the stacking of its bonus."""
        V = self.cfg['value']
        share = min(b.scores[self.key], 2.0) / 2.0
        v = V['support_min'] + (V['support_max'] - V['support_min']) * share
        if rune in self.support:
            v -= 0.01 * self.support.index(rune)
        if self.is_family_rune(b.cat, rune):
            v += self.stack_bonus(b.cat, b.ids)
        return Candidate(v, 'supports your %s build' % self.name, self.key, 'Synergy')

    def is_family_rune(self, cat, rune):
        """A rune whose own effects are this build's kind (its bonus families): a holy weapon is a Holy support rune
        even when the list does not name it. Sorted by what the rune does, not by its name."""
        if rune in self.core:
            return False
        # survival alone (Avenge's regen multiplier) does not make a rune Holy: that is gear for the armor gems, not a weapon
        types = self.wanted - SURVIVAL_BONUSES if 'survival' in self.spec.get('bonuses', ()) else self.wanted
        return any(bn['amount'] > 0 and bn['type'] in types for bn in _bonuses(cat, rune))

    def stack_bonus(self, cat, ids):
        """The extra value this build's stacking bonus gives its family runes (config "stack": {bonus, per, add,
        max, gate}). Each `per` points of the bonus in your items (holy cooldown reduction: 100 = 100%) adds `add`,
        up to `max`. A gate (STACK_GATES) must hold first: holy cooldown counts only once the build has a holy
        effect."""
        st = self.stack
        if not st:
            return 0.0
        tot = C.totals(cat, ids)
        gate = STACK_GATES.get(st.get('gate'))
        if gate and not gate(tot):
            return 0.0
        have = tot.get(st['bonus'], 0.0)
        return min(st['max'], st['add'] * have / st['per']) if have > 0 else 0.0

    def weight_cost(self, cat, rune, ids=()):
        """(value to subtract, reason note) for a rune that weighs on a build that cuts weight or counts fire rate as
        its gear (Status, Rapid hit, Blood), else None. Weight divides fire rate (docs/FORMULAS.md: ReloadSpeed /
        (1 + weight/100)), so the rune costs value.weight_loss x the share of your fire rate it takes: from the
        weight you carry now (ids) to that plus the rune's. +80 on 20 weight loses 40% of your fire rate, +160 loses
        57%. A build whose weight is "heavy" (Heavy weapons) never pays it. Its own core and support runes are exempt:
        their weight is the price of the build."""
        fire_rate = bool(self.wanted & FIRE_RATE_BONUSES)           # fire rate is its gear (Blood), so weight costs it
        if ('weight' not in self.cuts and not fire_rate) or self.spec.get('weight') == 'heavy' \
                or rune in self.core or rune in self.support:
            return None
        weight = sum(bn['amount'] for bn in _bonuses(cat, rune) if bn['type'] == 'weight')
        if weight <= 0:
            return None
        have = max(0.0, sum(bn['amount'] for i in ids for bn in _bonuses(cat, i) if bn['type'] == 'weight'))
        loss = 1 - (100 + have) / (100 + have + weight)              # the share of your fire rate it takes
        return (self.cfg['value'].get('weight_loss', 0.0) * loss, '; +%g weight: %.0f%% of your fire rate' % (weight, loss * 100))

    # ---- what an item is worth to this strategy

    def gear_adjust(self, b, iid):
        """(points to add to the flat gear value, a note for the reason) for an item of this build, from the build's
        own state (config keys of the archetype, absent = no adjustment):
        mechanic: bonus families that ARE the build (Blood: the bloodlust stacks' duration and size): an item with one
        is worth `mechanic_bonus` more than plain stats; survival_enough: regen as a share of max HP per second above
        which more survival is worth less: an item whose only worth is survival (regen, regen multiplier, armor) loses
        up to config value.survival_swing points as that share doubles. Both are guesses to tune."""
        V = self.cfg['value']
        bonuses = [bn for bn in _bonuses(b.cat, iid) if bn['amount'] > 0 and bn['type'] in self.wanted]
        mech = set()
        for name in self.spec.get('mechanic', ()):
            mech.update(BONUS_FAMILIES.get(name, (name,)))
        if mech and any(bn['type'] in mech for bn in bonuses):
            return V['mechanic_bonus'], "it is the build's own mechanic"
        if b.damage_gear(iid):
            if 'armor' in self.wanted and any(bn['type'] == 'baseDamagePerArmor' and bn['amount'] > 0
                                              for bn in _bonuses(b.cat, iid)):
                return (b.cfg['damage']['gear_boost'] + b.cfg['damage']['armor_boost'],
                        'your armor becomes damage, and this build stacks armor')
            return b.cfg['damage']['gear_boost'], 'it adds damage: from level 2 runs are won on damage'
        if b.late() and bonuses and all(bn['type'] in SURVIVAL_BONUSES for bn in bonuses):
            return -b.cfg['damage']['late_gems'], 'survival only: from level 2 runs are won on damage'
        enough = self.spec.get('survival_enough')
        if enough and bonuses and getattr(b.cat, 'settings', None) \
                and all(bn['type'] in SURVIVAL_BONUSES for bn in bonuses):
            S = C.totals(b.cat, b.ids)
            hp = C.vitals(b.cat, b.ids, b.ctx)['hp']
            share = max(0.0, 12 + S['regen']) * (1 + S['regenMultiplier'] / 100.0) / max(1.0, hp)
            over = min(1.0, max(0.0, (share - enough) / enough))
            if over > 0:
                return -V['survival_swing'] * over, 'you already regenerate %.0f%% of your max HP' % (share * 100)
        return 0.0, ''

    def is_gear(self, cat, iid):
        """The item brings this build online: one of its trinkets, the extension trinket of one of its core runes
        (associatedRune), an item with one of its bonuses (holy cooldown for Holy), an item that multiplies one of
        its gems (the Eye of Saint Foy: priests drop 2 Holy gems; not the paints, whose gem buffs are pickup
        effects), or an item that cuts what it cuts (minus weight for Status).
        An item that costs max HP (the nails: Wooden Nail -10%, Glass Nail -20%...) is gear only when it names the
        build: one of its bonuses carries the build's own word (the True Nail's holy cooldown for Holy, the Bloody
        Nail's bloodlust stacks for Blood), or the build lists it in its trinkets. Armor or regen alone is not
        worth the max HP."""
        it = cat.items.get(iid) or {}
        if iid in self.trinkets:
            return True
        if _cuts_hp(it):
            return any(bn['amount'] > 0 and self.key in bn['type'].lower() for bn in it.get('bonuses', ()))
        if it.get('associatedRune') in self.core:
            return True
        return any(bn['amount'] > 0 and (bn['type'] in self.wanted or C.gem_of_bonus(cat, bn['type']) in self.gems)
                   or bn['amount'] < 0 and bn['type'] in self.cuts
                   for bn in it.get('bonuses', ()))

    def gem_rank(self, gem):
        """The gem's place in this build's gems list (0 = best), None when it is not one of them."""
        return self.gems.index(gem) if gem in self.gems else None

    # ---- what the panel says

    def weight_stance(self):
        """'light', 'heavy' or None: whether the build should carry little weight or can carry a lot (the panel's
        '▼ Weight' / '▲ Weight' word after the stats). Config "weight", else 'light' when it cuts weight. None = not judged: no mark."""
        w = self.spec.get('weight') or ('light' if 'weight' in self.cuts else None)
        return w if w in ('light', 'heavy') else None

    def seek_runes(self, cat):
        """Rune ids to look for, best first: the runes its "next" names (matched by their game name, 'more Holy
        Bash' -> Holy Bash), else its core runes ('Holy runes' names none)."""
        by_name = {cat.name(i).lower(): i for i, it in cat.items.items() if it.get('typeName') == 'rune'}
        out = []
        for p in self.spec['next'].split(','):
            p = p.strip().lower()
            p = p[5:] if p.startswith('more ') else p
            if p in by_name and by_name[p] not in out:
                out.append(by_name[p])
        return out or [r for r in self.core if r in cat.items]

    def stat_items(self, cat):
        """The stat priorities, best first: its gems. At most two. Weight has its own mark (weight_stance)."""
        return [g for g in self.gems if g in cat.items][:2]

    def words(self, cat, iids):
        """The panel's words for ids under this build's heading ('Bash' under Holy), each word once."""
        return panel_words(cat, iids, self.short)

    def committed_view(self, b):
        """describe() for a build committed to this strategy."""
        return dict(state='committed', name=self.short, strength=self.strength(b.scores[self.key]),
                    rows=[('Seek', _phrases(self.spec['next']), False), ('Risk', _cap(self.spec['risk']), True)],
                    seek=self.words(b.cat, self.seek_runes(b.cat)), stats=self.words(b.cat, self.stat_items(b.cat)),
                    weight=self.weight_stance())

    def leaning_view(self, b):
        """describe() for a build leaning toward this strategy: the core runes that commit it come first."""
        label = self.spec.get('core_label') or ' · '.join(b.cat.name(r) for r in self.core)
        missing = [r for r in self.core if r in b.cat.items and r not in b.have]
        return dict(state='leaning', name=self.short, strength=0,
                    rows=[('Commit', label, False), ('Then', _phrases(self.spec['next']), False)],
                    seek=self.words(b.cat, missing or self.seek_runes(b.cat)),
                    stats=self.words(b.cat, self.stat_items(b.cat)), weight=self.weight_stance())


# Archetype key -> Strategy subclass, for a build whose logic differs from the generic one. Empty: every build so far
# differs only in its config.
STRATEGY_CLASSES = {}
_strategies = (None, {})


def strategies(cfg=None):
    """{archetype key: Strategy}, in config order (ties go to the first), made once per config."""
    global _strategies
    cfg = cfg or config()
    if _strategies[0] is not cfg:
        _strategies = (cfg, {key: STRATEGY_CLASSES.get(key, Strategy)(key, spec, cfg)
                             for key, spec in cfg['archetypes'].items()})
    return _strategies[1]


def _cuts_hp(it):
    """The item costs max HP (the nails, the Bile, Hystery and Passion Gems): a trade like the risky runes, gear only
    when a build lists it in its trinkets (Strategy.is_gear, Build.serves)."""
    return any(bn['type'] == 'healthMultiplier' and bn['amount'] < 0 for bn in it.get('bonuses', ()))


# ---------------------------------------------------------------- the build

class Build:
    """A run's build as the strategies see it. scores: {key: commitment}; lead: the committed strategy's key (its
    score reaches commit.threshold AND is at least commit.margin ahead of the runner-up: a run split between two
    builds is leaning, not committed, so neither's pivot penalty nor committed bonus applies) or None; focus: lead, else the strategy the build leans toward (commit.lean),
    else None. next_floor=True judges what persists one floor later (the permanent pick, bans)."""

    def __init__(self, cat, ids, ctx, cfg=None, next_floor=False):
        self.cfg = cfg or config()
        self.cat = cat
        self.next_floor = next_floor
        self.ids = persistent(cat, ids, ctx) if next_floor else list(ids)
        self.ctx = dict(ctx, stage=(ctx.get('stage', 0) or 0) + 1) if next_floor else ctx
        self.stage = self.ctx.get('stage', 0) or 0
        self.have = Counter(self.ids)
        self.strategies = strategies(self.cfg)
        perm_ids = set(self.ctx.get('permanent') or ())
        perm = Counter(i for i in self.ids if i in perm_ids)
        self.scores = {key: s.commitment(self.have, perm) for key, s in self.strategies.items()}
        top = max(self.scores, key=self.scores.get) if self.scores else None
        c = self.cfg['commit']
        rest = [v for k, v in self.scores.items() if k != top]
        clear = not rest or self.scores[top] - max(rest) >= c.get('margin', 0.0)     # a contested run commits to none
        self.lead = top if top and self.scores[top] >= c['threshold'] and clear else None
        self.focus = self.lead or (top if top and self.scores[top] >= c['lean'] else None)

    def damage(self):
        """dict(need, power, enemy, weapons) from config "damage": how low your damage is for the stage (see
        catalog.damage_need), or None when the config or the catalog has no data. Worked out once per build."""
        if not hasattr(self, '_damage'):
            d = self.cfg.get('damage')
            r = d and C.damage_need(self.cat, self.ids, self.ctx, d['source_runes'], d['target'])
            self._damage = dict(zip(('need', 'power', 'enemy', 'weapons'), r)) if r else None
            if self._damage and self.late():
                self._damage['need'] = max(self._damage['need'], d['late_need'])
        return self._damage

    def late(self):
        """True from level 2 of the basic game on (config damage.late_stage, a stage index: 1 = level 2): the run is
        won or lost on damage against the enemies and bosses, so damage leads survival, synergy and the build's own
        gear. Level 1 stays open for a build to form."""
        d = self.cfg.get('damage')
        return bool(d and self.stage >= d['late_stage'])

    @property
    def lead_strategy(self):
        return self.strategies[self.lead] if self.lead else None

    @property
    def strategy(self):
        """The strategy in focus (committed, else leaned toward), or None."""
        return self.strategies[self.focus] if self.focus else None

    def balance(self):
        """(wave clear runes, boss damage runes) the build has: separate problems."""
        return (sum(self.have.get(r, 0) for r in self.cfg['wave_clear']),
                sum(self.have.get(r, 0) for r in self.cfg['boss_damage']))

    def serves(self, iid):
        """The name of what the item feeds, or None: the strategy in focus when it is its gear, else the rune you
        own whose extension trinket it is (the Bash Gem with a permanent Holy Bash in another build)."""
        s = self.strategy
        if s and s.is_gear(self.cat, iid):
            return s.name
        it = self.cat.items.get(iid) or {}
        rune = it.get('associatedRune')
        if rune and rune != iid and rune in self.have and not _cuts_hp(it):    # the Bile Gem costs 20% max HP
            return self.cat.name(rune)
        aff = self.affinity(iid)
        if aff:
            return aff[1]['label']
        return 'Damage' if self.damage_gear(iid) else None

    def damage_gear(self, iid):
        """True for an item that adds damage or fire rate (OFFENSE_BONUSES) once damage leads (Build.late): gear for
        every build, listed by none (the L.33 Manuscript counts: armor / 30 is base damage, FORMULAS.md). An item that costs max HP is a trade, not gear (Strategy.is_gear)."""
        it = self.cat.items.get(iid) or {}
        return self.late() and not _cuts_hp(it) and any(
            bn['amount'] > 0 and (bn['type'] in OFFENSE_BONUSES or bn['type'] == 'baseDamagePerArmor')
            for bn in it.get('bonuses', ()))

    def affinity(self, iid):
        """(family, config entry) when `iid` feeds an effect your items already have (config "affinity"), else None:
        the generic answer to "is this good for Holy", from the game's own rule (STACK_GATES: Player.HasHoly) and the
        item's own bonuses (BONUS_FAMILIES), with no build in focus needed. An item that costs max HP counts only
        when one of its bonuses carries the family's word (the True Nail's holy cooldown), like Strategy.is_gear."""
        if not hasattr(self, '_affinity_on'):
            tot = C.totals(self.cat, self.ids)
            self._affinity_on = [(fam, spec) for fam, spec in (self.cfg.get('affinity') or {}).items()
                                 if not fam.startswith('_') and STACK_GATES[spec['gate']](tot)]
        it = self.cat.items.get(iid) or {}
        owner = it.get('associatedRune')
        if owner and owner != iid and owner not in self.have:      # an extension does nothing without its rune
            return None
        for fam, spec in self._affinity_on:
            mine = [bn for bn in it.get('bonuses', ())
                    if bn['amount'] > 0 and (bn['type'] in BONUS_FAMILIES[fam]
                                             or C.gem_of_bonus(self.cat, bn['type']) in spec.get('gems', ()))]
            if mine and (not _cuts_hp(it) or any(fam in bn['type'].lower() for bn in mine)):
                return fam, spec
        return None


# ---------------------------------------------------------------- the engine

def rune_fit(rune, b):
    """The Candidate for adding `rune` to Build b: the best answer of every strategy and the general picks, else
    off-build (committed) or nothing; then the rules for any build (balance, weight)."""
    cfg = b.cfg
    V = cfg['value']
    risky = cfg.get('risky') or {}
    if rune in risky.get('runes', ()):                 # -30% max HP: against any build
        return Candidate(risky.get('value', -0.6), 'cuts max HP by 30%: a trap for any build', None, 'Trap')
    cands = [c for c in (s.rune_value(rune, b) for s in b.strategies.values()) if c]
    general = _general_value(rune, b)
    if general:
        cands.append(general)
    source = _damage_source(rune, b)
    aff = b.affinity(rune)
    if aff:
        cands.append(Candidate(aff[1]['rune_value'], 'adds to the %s effect your runes already have' % aff[1]['label'],
                               None, 'Synergy'))
    owner = max((c for c in cands if c.key), key=lambda c: c.value, default=None)    # the build that lists it, if any
    if source:
        cands.append(source)
    if cands:
        v, why, key, short = max(cands, key=lambda c: c.value)
        if source and key is None and owner:                  # a holy spell in a Holy build is still that build's
            key = owner.key
    elif b.lead:
        v, why, key, short = V['off_build'], 'off-build: dilutes your %s build' % b.lead_strategy.name, None, 'Off-build'
    else:
        v, why, key, short = 0.0, 'no build direction', None, 'No build'
    repeat = (cfg['general'].get(rune) or {}).get('repeat_factor')
    if repeat and b.have.get(rune, 0) and v > 0:         # each copy you hold already: the next one is worth less,
        v *= repeat ** b.have[rune]                      # whichever route (general pick, a build's support) valued it
        why += '; copy %d: worth less' % (b.have[rune] + 1)
    wave, boss = b.balance()
    if rune in cfg['boss_damage'] and wave - boss >= V['balance_gap']:
        v += V['balance_bonus']
        why += '; adds the boss damage the build lacks'
    elif rune in cfg['wave_clear'] and boss - wave >= V['balance_gap']:
        v += V['balance_bonus']
        why += '; adds the wave clear the build lacks'
    note = (cfg['general'].get(rune) or {}).get('no_boss_why')
    if note and not boss:
        why += ' (%s)' % note
    cost = b.strategy.weight_cost(b.cat, rune, b.ids) if b.strategy else None
    if cost:
        v -= cost[0]
        why += cost[1]
    # the damage floor lifts a rune of another build at the gate, where one of two must be taken; in a plan for what
    # persists (the wall's favors and bans) a committed build does not want another build's runes for it
    floor = not (b.next_floor and b.lead and key != b.lead and short != 'Holy')
    v, why, short = _late_adjust(rune, b, v, why, short, floor)
    return Candidate(v, why, key, short)


def _late_adjust(rune, b, v, why, short, floor=True):
    """(value, why, short) after the damage-first rule (Build.late, config damage.late_rune_min / late_rune_cut): a rune
    that adds damage (base damage, damage multiplier, fire rate) is worth at least late_rune_min whatever build it
    belongs to, pivot and weight included; a rune that is only survival (Goliath) loses late_rune_cut. A holy rune with a
    holy effect in your items (Player.HasHoly) is worth more than holy_rune_min (just above the damage floor, in the order of its own value)."""
    if not b.late():
        return v, why, short
    d = b.cfg['damage']
    types = {bn['type'] for bn in _bonuses(b.cat, rune) if bn['amount'] > 0}
    if types & set(BONUS_FAMILIES['holy']) and C.has_holy(C.totals(b.cat, b.ids)):
        # going Holy: every holy rune adds to it (they share the cooldown, the fervor and the gear), so it never loses
        # to the damage floor of a rune from another build (Strength over Holy Fervor)
        if v >= d['holy_rune_min']:
            return v, why, short
        return (d['holy_rune_min'] + 0.1 * max(0.0, v), why + '; you are going Holy: take every holy rune', 'Holy')
        # (above the floor of the other builds' damage runes, and still in order among the holy ones)
    if types & OFFENSE_BONUSES:
        if v < d['late_rune_min'] and floor:
            return d['late_rune_min'], why + '; from level 2 runs are won on damage', 'Damage'
    elif types & SURVIVAL_BONUSES and rune not in d['source_runes']:        # Holy Bash's armor is its damage (armor x 3)
        return v - d['late_rune_cut'], why + '; survival matters less than damage from level 2', short
    return v, why, short


def _damage_source(rune, b):
    """A damage source rune (config damage.source_runes: every holy spell) is a whole extra weapon whatever the build,
    so it is never off-build: worth source_value, up to `boost` more as your damage falls short for the stage."""
    d = b.cfg.get('damage')
    if not d or rune not in d['source_runes']:
        return None
    g = b.damage()
    if not g:
        cand = Candidate(d['source_value'], 'a new damage source: it fires beside your gun', None, 'Damage')
    else:
        gain = 100.0 / g['weapons']
        why = 'a whole new damage source (about +%.0f%% damage)' % gain
        if g['need'] > 0.05:
            why += ', and your damage is low for this stage'
        cand = Candidate(d['source_value'] + d['boost'] * g['need'], why, None, 'Damage')
    more = d.get('holy_more')
    if more and cand.value < more and C.has_holy(C.totals(b.cat, b.ids)):
        return Candidate(more, 'another holy spell: holy runes are one build, they share your holy cooldown and gear',
                         None, 'Holy')
    return cand


def damage_boost(b):
    """Points added to a damage gem: damage.boost_gems x need when your damage is low for the stage, and damage.late_gems
    more from level 2 on (Build.late), where damage is the one thing that matters."""
    d, g = b.cfg.get('damage'), b.damage()
    if not d:
        return 0.0
    return (d['boost_gems'] * g['need'] if g else 0.0) + (d['late_gems'] if b.late() else 0.0)


def _general_value(rune, b):
    """A rune good for any build (config "general"): a Candidate or None. A committed build values it x
    committed_general, unless it is keep_committed (Goliath) or top (Echo: taken whenever offered, see is_top)."""
    g = b.cfg['general'].get(rune)
    if not isinstance(g, dict):
        return None
    v = g['value']
    if g.get('fade_per_stage'):
        v = max(g.get('min', 0.0), v - g['fade_per_stage'] * b.stage)
    if g.get('max_useful') is not None and b.have.get(rune, 0) >= g['max_useful']:
        v = 0.05
    why = g['why'] if g.get('short') else 'flexible pick: ' + g['why']
    if b.lead and not (g.get('keep_committed') or g.get('top')):
        v *= b.cfg['value']['committed_general']
    if g.get('top') and b.focus and g.get('with_build') is not None:
        v = g['with_build']                              # a build to serve: good in every build, but not over its own
    return Candidate(v, why, None, g.get('short', 'Flexible'))


def is_top(cfg, rune):
    """True for a top rune (config general, top: true): it multiplies every build (Echo). In an open run it is taken
    over any core rune; once the run leans or commits to a build its value is general.with_build, above the plain
    support runes and below the build's core runes and mechanic runes (archetype "focus"), and a second copy counts
    for general.repeat_factor of the first."""
    return bool((cfg['general'].get(rune) or {}).get('top'))


def _holy_adjust(b, s, iid):
    """(points, note) for an item that cuts the holy cooldown (a Holy gem, a holy cooldown trinket), (0, '') for any
    other. Its gain is how much more often the holy effects fire for the item's own amount (catalog.holy_cooldown_gain:
    cooldown / after - 1, nothing at the fervor floor) times the holy share of your damage (catalog.holy_share) times
    config holy_gem.weight. That is set against what the alternative adds in damage per second: one more Damage or Fire
    Rate gem for the Holy gem (catalog.offense_gains, times the share of your damage base damage and fire rate raise: the
    gun and Holy Laser, not Bash, Collapse or Bullet: catalog.base_damage_share), holy_gem.item_ref for a trinket (about a damage trinket's +5%).
    The ratio sets the points on the same scale as the damage / fire rate balance: a 4x ratio is the whole holy_gem.swing,
    up (cooldown leads) or down (damage leads), and within holy_gem.tie (a log2 distance) it is a tie. So cooldown wins
    while it still buys a lot of firing rate (14 s to 4 s) and damage wins once it buys little (3.0 s to 2.7 s).
    Nothing without a holy effect (the cooldown cools nothing) or without the game's base numbers."""
    h = b.cfg['holy_gem']
    amount = sum(bn['amount'] for bn in _bonuses(b.cat, iid) if bn['type'] == 'holyCooldown' and bn['amount'] > 0)
    if amount <= 0 or not getattr(b.cat, 'settings', None) or not C.has_holy(C.totals(b.cat, b.ids)):
        return 0.0, ''
    cool = C.holy_cooldown_gain(b.cat, b.ids, amount=amount)
    share = C.holy_share(b.ids, b.cfg['damage']['source_runes'])
    gain = cool['gain'] * share * h['weight']
    if iid == h['id']:
        o = b.cfg['offense']
        dmg, rate = C.offense_gains(b.cat, b.ids, o['dmg_gem'], o['rate_gem'], o['bloodlust_stacks'])
        scales = C.base_damage_share(b.ids, b.cfg['damage']['source_runes'], h['scaling_runes'])
        ref, vs = max(dmg, rate * (s.hit_weight if s else 1.0)) * scales, 'a damage gem adds'
    else:
        ref, vs = h['item_ref'], 'a damage item adds about'
    dist = math.log2(max(1e-6, gain / max(1e-9, ref)))
    x = 0.0 if abs(dist) < h['tie'] else max(-1.0, min(1.0, dist / 2.0))
    note = 'holy cooldown %.1fs%s: %s fires the holy effects %s more often (%s of your damage is holy), %s %s' % (
        cool['cooldown'], ' (at its %.1fs floor)' % cool['floor'] if cool['floor'] and cool['cooldown'] <= cool['floor'] + 1e-9
        else '', 'one more gem' if iid == h['id'] else 'this item', _pct(cool['gain']), _pct(share), vs, _pct(ref))
    return h['swing'] * x, note


def _item_row_base(b, iid, kind):
    """The row fields of a gem or trinket: the balanced pairs, the build's other gems by place, and gear that feeds
    the build (or extends a rune you own). Empty when it is nothing to the build."""
    cat, s = b.cat, b.strategy
    rank = s.gem_rank(iid) if s and kind == 'gem' else None
    balanced = _balanced_gem(b, iid) if s and kind == 'gem' else None
    if balanced:
        value, why = balanced
        return dict(value=value, why=why, archetype=s.key, build=s.name, short=gem_label(cat, iid))
    if rank is not None:
        row = dict(value=b.cfg['gear'] - rank, why='feeds your %s build' % s.name, archetype=s.key, build=s.name,
                   short=gem_label(cat, iid))
        return row
    serves = b.serves(iid)
    if not serves:
        return {}
    mine = s is not None and serves == s.name
    row = dict(value=b.cfg['gear'], why='feeds your %s build' % serves, build=serves,
               short='Synergy' if mine else 'Upgrade', archetype=s.key if mine else None)
    if serves == 'Damage' and not mine and not b.affinity(iid):      # damage leads: no build needs to list it
        return dict(value=b.cfg['gear'] + b.cfg['damage']['gear_boost'], why='adds damage: from level 2 runs are won on damage',
                    build=None, short='Damage', archetype=None)
    aff = None if mine else b.affinity(iid)
    if aff and serves == aff[1]['label']:             # no build names it: the effect your runes have does
        row.update(why='feeds the %s effect your runes already have' % serves, short='Synergy')
    if mine:
        delta, note = s.gear_adjust(b, iid)
        if delta:
            row.update(value=row['value'] + delta, why=row['why'] + ': ' + note)
    rune = (cat.items.get(iid) or {}).get('associatedRune')
    if rune and rune != iid and rune in b.have:      # upgrades a rune you own (Bash Gem, Holy Bash)
        row.update(value=b.cfg['gear_extension'],
                   why='upgrades your %s (%s build)' % (cat.name(rune), serves))
    return row


def _item_row(b, iid, kind):
    """_item_row_base plus the holy cooldown against damage (_holy_adjust) for an item that cuts the holy cooldown."""
    row = _item_row_base(b, iid, kind)
    if row.get('value') is not None:
        delta, note = _holy_adjust(b, b.strategy, iid)
        if delta or note:
            row.update(value=row['value'] + delta, why=row['why'] + ' (%s)' % note)
    return row


def build_value(cat, ids, ctx, iid, next_floor=False, cfg=None, build=None):
    """What `iid` is worth to the build: dict(id, name, value, why, short, archetype, build, fit); `short` is a
    word or two for the gate (the build's short name, 'Off-build', 'Trap'), '' when there is nothing to say.

    value is 0-100, None = nothing to say (not build gear, unknown id); build = the name of what it feeds (an
    archetype, or an owned rune whose extension it is). next_floor=True: judged on what persists, one floor later
    (the permanent pick after the boss, bans for the next floor). build: a Build already made (rank_runes)."""
    b = build or Build(cat, ids, ctx, cfg, next_floor)
    kind = C.item_kind(cat, iid)
    row = dict(id=iid, name=C.title(cat.name(iid)) if kind else iid, value=None, why='', short='', archetype=None,
               build=None, fit=None, top=kind == 'rune' and is_top(b.cfg, iid))
    if kind is None:
        row['why'] = 'not in the catalog'
    elif kind == 'rune':
        f, why, key, short = rune_fit(iid, b)
        row.update(value=f * 100, why=why, short=short, archetype=key, fit=f,
                   build=b.strategies[key].name if key else None)
    elif kind == 'trinket' and _cuts_hp(cat.items.get(iid) or {}):
        # the nails: every one costs max HP, and that is too big a price whatever it gives (like the risky runes)
        row.update(why='costs max HP: never worth it')            # no value: nothing to buy, never a gear to hunt
    else:
        row.update(_item_row(b, iid, kind))
    return row


# The gate's word beside the check mark (row['short']): why this one, in a word. The build's own name is on the panel.
# Core / Direction / Pivot for its core runes, Synergy for what supports or feeds the build, DPS / Damage / Survival
# for the gems that settle offence and defence, Overpowered / Survival / Flexible for the general runes
# (config general "short"), Upgrade for the extension of a rune you own; Off-build, Trap, Too early say what is wrong.
GEM_LABELS = (({'baseDamage', 'damageMultiplier'}, 'Damage'), ({'fireRate', 'fireRateMultiplier'}, 'DPS'),
              ({'regen', 'regenMultiplier', 'armor', 'armorMultiplier'}, 'Survival'))


GEM_WORDS = {'gem_damage': 'Damage', 'gem_reload': 'DPS', 'gem_regen': 'Survival', 'gem_armor': 'Survival'}


def gem_label(cat, iid):
    """The gate word for a gem: Damage, DPS (fire rate), Survival (regen, armor), else Synergy (the Holy gem)."""
    if iid in GEM_WORDS:
        return GEM_WORDS[iid]
    types = {bn['type'] for bn in _bonuses(cat, iid)}
    return next((word for kinds, word in GEM_LABELS if types & kinds), 'Synergy')


def _split_value(b, split, iid):
    """The gem's value in a balanced pair (damage / fire rate, regen / armor): the better one at the listed gem's
    usual place, the other `gap` points lower."""
    return b.cfg['gear'] - split['rank'] - (0.0 if iid == split['better'] else split['gap'])


def armor_vs_damage(b):
    """(x, note) or None: the Armor gem against the Damage gem for a build whose damage scales with armor (config
    damage.armor_scaling: Holy Bash hits for armor x 3, Damocles likewise). One more Armor gem raises your armor by
    its amount x (1 + armor %) over the armor you have, and so those runes' damage by the same share, times their
    share of your damage (n spells = n / (1 + n)); one more Damage gem raises the gun and Holy Laser by 1 / base
    damage (catalog.offense_gains, base_damage_share). A 4x ratio is the whole swing (x = +-1, positive: armor
    leads). growth: armor keeps multiplying (Bash's +30% armor, Damocles, the Manuscript), so its gain counts that much more
    than the first look; lean: points (of x) in favour of armor, fading to nothing as your armor reaches `lot`, so armor
    leads until you have a lot of it. None without
    such a rune in your items or without the game's base numbers."""
    cfg = (b.cfg.get('damage') or {}).get('armor_scaling')
    o = b.cfg.get('survival')
    if not cfg or not o or not getattr(b.cat, 'settings', None):
        return None
    held = [i for i in b.ids if i in cfg['runes']]
    if not held:
        return None
    sources = b.cfg['damage']['source_runes']
    share = min(1.0, len(held) / (1.0 + sum(1 for i in b.ids if i in sources)))
    amount = next((bn['amount'] for bn in _bonuses(b.cat, o['armor_gem']) if bn['type'] == 'armor'), 10.0)
    S = C.totals(b.cat, b.ids)
    have = max(1.0, C.vitals(b.cat, b.ids, b.ctx)['armor'])
    armor_gain = amount * (1 + S['armorMultiplier'] / 100.0) / have * share * cfg['growth']
    dmg, _rate = C.offense_gains(b.cat, b.ids, b.cfg['offense']['dmg_gem'], b.cfg['offense']['rate_gem'], 0)
    gun = C.base_damage_share(b.ids, sources, cfg.get('gun_runes', ()))
    dmg_gain = max(1e-9, dmg * gun)
    lean = cfg['lean'] * max(0.0, 1.0 - have / cfg['lot'])        # until you have a lot of armor
    x = max(-1.0, min(1.0, math.log(max(1e-6, armor_gain / dmg_gain), 4) + lean))
    return x, ('armor is damage here (Holy Bash hits for armor x 3, Damocles scales with it) and you have %d: one more Armor gem '
               'adds %s to those hits, a Damage gem %s' % (have, _pct(armor_gain / max(share, 1e-9)), _pct(dmg_gain)))


def hurt_heal(b):
    """(share of max HP you are at, HP the Regen gem heals at once) when you are below config survival.hurt_below of
    your max HP now (ctx 'hp', the run's current HP), else None. Picking up the Regen gem heals min(5 x Regen(), MaxHP
    - hp) immediately, Regen() already counting that gem (docs/FORMULAS.md, Healing on pickup): a health potion on top
    of the regen you keep. Not judged for the next floor (the heal is for now) or without the game's base numbers."""
    o = b.cfg.get('survival') or {}
    hp = b.ctx.get('hp')
    if b.next_floor or not hp or not o.get('hurt_below') or not getattr(b.cat, 'settings', None):
        return None
    top = C.vitals(b.cat, b.ids, b.ctx)['hp']
    if top <= 0 or hp / top >= o['hurt_below']:
        return None
    S = C.totals(b.cat, b.ids)
    gem = next((bn['amount'] for bn in _bonuses(b.cat, o['regen_gem']) if bn['type'] == 'regen'), 6.0)
    regen = max(0.0, 12 + S['regen'] + gem) * (1 + S['regenMultiplier'] / 100.0)
    return hp / top, min(o['heal_regen_seconds'] * regen, top - hp)


def _balanced_gem(b, iid):
    """(value, why) for a gem of one of the two balanced pairs, or None. The damage / fire rate pair (offense_split)
    gains damage_boost when your damage is low; the regen / armor pair (survival_split) loses `demote` while nothing
    pressing needs survival."""
    s = b.strategy
    o = b.cfg.get('survival') or {}
    hurt = hurt_heal(b) if s and iid == o.get('regen_gem') else None
    if hurt:                                  # below half HP the Regen gem is a health potion: it leads the other survival gem
        armor = _balanced_gem(b, o['armor_gem'])
        if armor:
            return armor[0] + o['swing'], ('feeds your %s build: you are at %s of your max HP and it heals about %d at once, '
                                           'then keeps regenerating' % (s.name, _pct(hurt[0]), hurt[1]))
    if s and iid == o.get('armor_gem') and armor_vs_damage(b):          # armor is damage here: set against the Damage gem
        x, note = armor_vs_damage(b)
        dmg = _balanced_gem_pair(b, b.cfg['offense']['dmg_gem'])
        if dmg:
            return dmg[0] + b.cfg['damage']['armor_scaling']['swing'] * x, 'feeds your %s build: %s' % (s.name, note)
    return _balanced_gem_pair(b, iid)


def _balanced_gem_pair(b, iid):
    s = b.strategy
    for key, gems, split_of, why_of, adjust in (
            ('offense', ('dmg_gem', 'rate_gem'), offense_split, _offense_why, lambda sp: damage_boost(b)),
            ('survival', ('regen_gem', 'armor_gem'), survival_split, _survival_why, lambda sp: -sp['demote'])):
        if iid not in [b.cfg[key][g] for g in gems]:
            continue
        split = split_of(b)
        if split:
            return _split_value(b, split, iid) + adjust(split), why_of(b, s, split, iid)
    return None


def _pct(v):
    return '%.0f%%' % (v * 100)


def _offense_why(b, s, split, iid):
    gain = {b.cfg['offense']['dmg_gem']: split['dmg'], b.cfg['offense']['rate_gem']: split['rate']}[iid]
    other = split['rate'] if iid == b.cfg['offense']['dmg_gem'] else split['dmg']
    if split['gap'] and iid != split['better']:
        return 'feeds your %s build, but the other gem adds more damage per second (%s against %s)' % (
            s.name, _pct(other), _pct(gain))
    return 'feeds your %s build (+%s damage per second from one more)' % (s.name, _pct(gain))


def _split_rank(s, pair, wanted):
    """(listed, rank) for a balanced gem pair: `listed` the pair's gems the build lists (one, or none), `rank` the
    place the better gem takes (the listed gem's, else just after the build's gems when its gear wants `wanted`, or
    always when `wanted` is None). None when the build lists both gems, or neither and wants none of them."""
    listed = [g for g in pair if g in s.gems]
    if len(listed) == 2:
        return None
    if listed:
        return listed, s.gem_rank(listed[0])
    return ([], len(s.gems)) if wanted is None or s.wanted & wanted else None


def _gap(swing, x):
    """The points the weaker gem of a pair falls below the better one: swing x |x| (x in -1..1); under 1 point is a
    tie (both are fine)."""
    gap = abs(swing * x)
    return 0.0 if gap < 1.0 else gap


def survival_split(b):
    """The Armor gem against the Regen gem, the same way offense_split settles Damage against Fire Rate: each side's
    need (catalog.survival_needs) says how far you are below enough of it; a build that lists one of the two gems
    (Blood: Regen, Holy: Armor) leans toward it by config survival.bias, because it scales with it, but still wants
    some of the other. dict(better, gap, regen, armor, rank) like offense_split; None for a build that lists both or
    neither and has no survival in its gear."""
    o = b.cfg.get('survival')
    s = b.strategy
    if not o or not s or not getattr(b.cat, 'settings', None):         # max HP and armor need the game's base numbers
        return None
    found = _split_rank(s, (o['regen_gem'], o['armor_gem']), SURVIVAL_BONUSES)
    if not found:
        return None
    listed, rank = found
    n_regen, n_armor, regen, armor = C.survival_needs(b.cat, b.ids, b.ctx, o['regen_target'], o['armor_share'])
    diff = n_armor - n_regen                              # > 0: armor is the one you lack
    diff += o['bias'] if listed == [o['armor_gem']] else -o['bias'] if listed else 0.0
    gap = _gap(o['swing'], max(-1.0, min(1.0, diff)))
    # Survival is not urgent early: the need counts for a quarter on stage 1 and in full from stage early_stages on, and
    # both survival gems fall up to `demote` points when nothing is pressing (a fire rate gem then comes first)
    ramp = min(1.0, ((b.ctx.get('stage', 0) or 0) + 1) / float(o['early_stages']))
    urgency = max(n_regen, n_armor) * ramp
    demote = o['demote'] * (1.0 - urgency) + (b.cfg['damage']['late_gems'] if b.late() else 0.0)
    return dict(better=o['armor_gem'] if diff > 0 else o['regen_gem'], gap=gap, regen=regen, armor=armor, rank=rank,
                need_regen=n_regen, need_armor=n_armor, demote=demote)


def _survival_why(b, s, split, iid):
    o = b.cfg['survival']
    if iid == o['armor_gem']:
        mine = 'you have little armor for this stage' if split['need_armor'] > split['need_regen'] else \
            'regen and armor are both covered'
    else:
        mine = 'you regenerate only %s of your max HP' % _pct(split['regen']) if split['need_regen'] > \
            split['need_armor'] else 'regen and armor are both covered'
    if split['gap'] and iid != split['better']:
        return 'feeds your %s build, but the other is the weaker side now' % s.name
    return 'feeds your %s build (%s)' % (s.name, mine)


def offense_split(b):
    """The Damage gem against the Fire Rate gem, from the marginal DPS of one more of each (catalog.offense_gains; a
    shot is worth the build's hit_weight x its damage). dict(better, gap, dmg, rate, rank): `better` is the gem to
    take, `gap` the points (0..config offense.swing) the other one falls below it, dmg/rate the gains, rank the
    place in the gems list the better gem takes. It applies to a build that lists ONE of the two (its own gem, either
    way round: Fire Rate for Blood, Damage for Boss damage), at that gem's place (so a survival gem listed above it,
    Blood's Regen, still comes first), and to a build that lists neither but wants fire rate or damage in its gear
    (just after its gems). None for a build that lists both, or neither and wants neither."""
    o = b.cfg.get('offense')
    s = b.strategy
    if not o or not s:
        return None
    found = _split_rank(s, (o['dmg_gem'], o['rate_gem']), None)      # damage is wanted by every build
    if not found:
        return None
    listed, rank = found
    dmg, rate = C.offense_gains(b.cat, b.ids, o['dmg_gem'], o['rate_gem'], o['bloodlust_stacks'])
    ratio = rate * s.hit_weight / dmg
    x = max(-1.0, min(1.0, math.log2(ratio) / 2.0))         # 4x either way is the whole swing
    gap = _gap(o['swing'], x)
    return dict(better=o['dmg_gem'] if x < 0 else o['rate_gem'], gap=gap, dmg=dmg, rate=rate, rank=rank)


def rank_runes(cat, ids, ctx, options, next_floor=False):
    """Rank rune options by build value, best first (rows of build_value; unknown ids last, value None)."""
    b = Build(cat, ids, ctx, next_floor=next_floor)
    rows = [build_value(cat, b.ids, b.ctx, o, build=b) for o in options]
    rows.sort(key=lambda r: -(r['value'] if r['value'] is not None else -1e9))
    _log_ranking(b, rows, next_floor)
    return rows


def build_items(cat, ids, ctx, item_ids, cfg=None):
    """{item id: what it feeds} for the items among item_ids that are build gear (Build.serves): the focus
    strategy's gear, named after the build, or the extension trinket of a rune you own, named after the rune."""
    b = Build(cat, ids, ctx, cfg)
    return {i: name for i, name in ((i, b.serves(i)) for i in item_ids) if name}


def describe(cat, ids, ctx):
    """The build direction for the info panel, as it changes over a run:
      open       nothing chosen yet: which builds make sense now, named by their short name and ranked by their best
                 core rune's fit (so timing and prerequisites count), and the flexible picks until one shows up;
      leaning    one archetype ahead but not committed: the core runes that commit it (core_label), then what follows;
      committed  a permanent core rune: what to seek, the main risk, and how deep in it you are (1-3).
    Returns dict(state, name, strength, rows=[(label, text, dim)], seek, stats, weight): rows are short phrases
    separated by ' · ' (the log); seek (Strategy.seek_runes) and stats (Strategy.stat_items) are
    the panel's single words (panel_word); weight is 'light', 'heavy' or None (Strategy.weight_stance). Open leaves
    seek, stats and weight empty: the panel says just 'Open'."""
    b = Build(cat, ids, ctx)
    if b.lead:
        return b.lead_strategy.committed_view(b)
    if b.strategy:
        return b.strategy.leaning_view(b)
    best = {}                                          # build -> its best core rune's fit now (timing counts)
    for s in b.strategies.values():
        for r in s.core:
            if r in cat.items and not is_top(b.cfg, r):            # Shadow is taken in any build: no pivot
                f = rune_fit(r, b).value
                if f > best.get(s.short, -1e9):
                    best[s.short] = f
    good = [n for n in sorted(best, key=lambda n: -best[n]) if best[n] > 0][:4]
    general = sorted((r for r in b.cfg['general'] if r in cat.items), key=lambda r: not is_top(b.cfg, r))[:2]
    rows = [('Pivot', ' · '.join(good), False)] if good else []        # builds, not runes: one Holy build
    rows.append(('Until', ' · '.join(cat.name(r) for r in general), False))
    # the panel says just 'Open' until a build is chosen: no seek words, no stats
    return dict(state='open', name='Open build', strength=0, rows=rows, seek=[], stats=[], weight=None)


# ---------------------------------------------------------------- words

def panel_word(cat, iid, heading=''):
    """The word the panel uses for an item: a rune's game name, without 'Holy ' under the Holy heading ('Bash'),
    a gem's stat ('Fire Rate'). Title Case, like every name the player reads."""
    name = C.title(cat.name(iid))
    if C.item_kind(cat, iid) == 'gem':
        return name[:-4] if name.lower().endswith(' gem') else name
    return name[5:] if heading == 'Holy' and name.startswith('Holy ') and len(name) > 5 else name


def panel_words(cat, iids, heading=''):
    """The panel's words for ids, in order, each word once (the panel never shows the same name twice)."""
    words = []
    for i in iids:
        w = panel_word(cat, i, heading)
        if w not in words:
            words.append(w)
    return words


def _cap(text):
    return text[:1].upper() + text[1:]


def _phrases(text):
    """'more Holy Bash, armor, Holy CDR' -> 'More Holy Bash · Armor · Holy CDR'."""
    return ' · '.join(_cap(p.strip()) for p in text.split(',') if p.strip())


def _log_ranking(b, rows, next_floor):
    key = (tuple(r['id'] for r in rows), b.lead, next_floor, b.stage)
    if key in _logged or len(rows) > 6:              # whole-pool rankings (ban math) are not logged one by one
        return
    if len(_logged) > 500:
        _logged.clear()
    _logged.add(key)
    g = b.damage()
    log.info('runes: %s, %s floor %d, damage %s -> %s', ('build %s' % b.lead) if b.lead else 'no build committed',
             'next' if next_floor else 'this', b.stage + 1,
             'need %.2f (power %.1f against enemy HP %d, %d weapons)' % (g['need'], g['power'], g['enemy'], g['weapons'])
             if g else 'unknown',
             '; '.join('%s: %s (value %.0f)' % (r['name'], r['why'], r['value'])
                       for r in rows if r['value'] is not None))
