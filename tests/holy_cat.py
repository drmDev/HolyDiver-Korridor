"""A synthetic catalog for the Holy calculator and advice tests: the real holy runes' bonuses (data/catalog.json),
a few other runes, the five gems and some holy trinkets. No game data needed."""

SETTINGS = dict(baseHolyCooldown=14.0, baseHolyDuration=3.0, baseDamage=6, baseReloadTime=0.2, baseHP=600,
                baseHPPerMark=10)

ITEMS = {
    'rune_holybash': ('rune', [('holyBashAmount', 1), ('armor', 30), ('armorMultiplier', 30)]),
    'rune_holybullet': ('rune', [('holyBulletDamage', 800), ('holyBulletPierce', 2)]),
    'rune_holycollapse': ('rune', [('holyCollapseDamageMultiplier', 4), ('maxHPPerLevel', 200)]),
    'rune_holyhammer': ('rune', [('holyHammer', 800), ('holyHammerSize', 1)]),
    'rune_holylaser': ('rune', [('holyLaser', 1)]),
    'rune_holyfervor': ('rune', [('holyFervorReloadSpeedMultiplier', 300)]),
    'rune_echo': ('rune', [('echoDamage', 50)]),
    'rune_shadow': ('rune', [('shadowDamageMultiplier', 33)]),
    'rune_giant': ('rune', [('maxHPPerLevel', 600)]),
    'rune_burst': ('rune', [('burst', 1), ('baseDamage', 2)]),
    'rune_passion': ('rune', [('damageMultiplier', 20), ('baseDamage', 8), ('healthMultiplier', -30)]),
    'rune_hystery': ('rune', [('fireRateMultiplier', 50), ('healthMultiplier', -30)]),
    'rune_focus': ('rune', [('focus', 15), ('fireRate', 30)]),
    'rune_lightning': ('rune', [('lightning', 1), ('weight', 25)]),
    'rune_aura': ('rune', [('aura', 1), ('pierce', 3), ('weight', 30)]),
    'rune_pierce': ('rune', [('pierce', 2), ('baseDamage', 6), ('weight', 80)]),
    'rune_portals': ('rune', [('portals', 1), ('fireRateMultiplier', 50)]),
    't_regenbuff': ('trinket', [('regenGemBuff', 1)]),
    'gem_holy': ('gem', [('holyCooldown', 3)]),
    'gem_armor': ('gem', [('armor', 10)]),
    'gem_damage': ('gem', [('baseDamage', 1)]),
    'gem_reload': ('gem', [('fireRate', 5)]),
    'gem_regen': ('gem', [('regen', 6)]),
    't_cd60': ('trinket', [('holyCooldown', 60)]),
    't_cd400': ('trinket', [('holyCooldown', 400)]),
    't_dur15': ('trinket', [('holyFervorDuration', 15)]),
    't_holydmg30': ('trinket', [('holyDamage', 30)]),
    't_collapse_ext': ('trinket', [('holyCollapseLessReduction', 0.75)]),
    't_widebash': ('trinket', [('widerHolyBash', 1)]),
    't_eyeholy': ('trinket', [('priestsGive2Gems_Holy', 1)]),
    'rune_bloodlust': ('rune', [('bloodlustReloadSpeedMultiplier', 200)]),
    'rune_heavy': ('rune', [('weight', 25)]),
    'rune_fire': ('rune', [('fire', 4)]),
    'rune_plague': ('rune', [('plague', 3)]),
    'rune_sidecannons': ('rune', [('sideCannonsPairAmount', 1), ('weight', 25)]),
    't_lasergem': ('trinket', [('holySideCannonsPairBonus', 1)]),
    't_cannongem': ('trinket', [('sideCannonsSpread', -25)]),
    't_hammergem': ('trinket', [('holyHammerSizeIsBloodlustSize', 1)]),
    'rune_scar': ('rune', [('scarDamage', 60), ('weight', 5)]),
    't_scargem': ('trinket', [('scarActivationMultiplier', 100), ('scarDamageMultiplier', 400)]),
}


class HolyCat:
    def __init__(self):
        self.settings = dict(SETTINGS)
        self.items = {}
        for iid, (kind, bonuses) in ITEMS.items():
            self.items[iid] = dict(id=iid, typeName=kind, bonuses=[dict(type=t, amount=float(a)) for t, a in bonuses],
                                   unlockable=False, rare=False, requirementName='holy' if iid == 't_cd60' else None,
                                   price=1000, currencyName='gold')

    def name(self, iid):
        return iid


def ctx(stage=0, gold=0, marks=0, hp=None, permanent=(), single=True):
    """A run context. single=True (the default here) asks holy.py for the single-target number, so the formula tests
    check the game's formulas exactly; the crowd model has its own tests (single=False). Built by holy.context, the
    same constructor the overlay uses (holy.run_context), so the tests and the overlay read one ctx shape."""
    import holy
    return holy.context(stage=stage, gold=gold, marks=marks, hp=hp, permanent=permanent, single=single)
