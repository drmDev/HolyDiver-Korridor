"""Catacomb advice: shop shelves, the rune wall and picker, ban wall, gem handover, Turk deal."""
import os
import re
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import advice as AD  # noqa: E402
import catalog as C  # noqa: E402
import decisions as DEC  # noqa: E402
from esp_log import guarded, log, log_once  # noqa: E402
import esp_style as ST  # noqa: E402
from esp_style import (  # noqa: E402
    DIM, GREEN, PLAQUE_SECOND, PLAQUE_TOP, P_DIM, P_GOLD, P_GREEN, P_PARCH, P_RED, RED, scale, scaled, sigil_ring
)

GEM_BY_INDEX = list(AD.TURKS_DRAW)     # gem id numbers in cups / deals: damage, reload, regen, armor, holy
CUP_NAMES = {0: 'Damage', 1: 'Fire Rate', 2: 'Regen', 3: 'Armor', 4: 'Holy'}
# rune favor / ban / leave: one word per action, always the same colour and symbol (never colour alone); 'leave'
# is small and dim so the two actions stand out: (chip text, colour, size at 1080p)
WALL_CHIP_DY = 1.15                # metres above a rune wall page for its chip (its why sits just above the chip)
RUNE_ACTION = {'favor': ('✔ Favor', GREEN, 20), 'ban': ('✖ Ban', RED, 20), 'leave': ('Leave', DIM, 14)}
WALL_LINE_SIZE = 16                # the rune wall's one-line summary at the top edge (pt at 1080p)
GEMS_REQUIRED = 5                  # gems a vendor asks for (ShopConfig.requireGemsToMakeOffers is only a yes/no flag:
                                   # Rome, Lisbon, Naples yes; Lyon and the others want marks; Mephisto nothing)
SHOP_SETTLE = 1.2                  # seconds the shelf (items, dice) must stay unchanged before advice shows: a
                                   # reroll takes a die first, then refills the displays one by one
RUNE_PICK_FALLBACK = 5.0           # seconds after the rune choice opens when canChoose is not seen
RUNE_PICK_RING = 62                # px at 1080p: ring radius around the recommended rune
RUNE_PICK_WHY_DY = 135             # px at 1080p: its why label below the ring centre, under the game's text box
TURKS_RING_DY = 0.04                 # share of the height: + moves the Turks ring down, - up
TURKS_RING_DX = 0.025             # share of the width: the Turks offer's ring sits this far right of the gem's point
SHELF_RING = 52                    # px at 1080p: the same ring around a shelf item to buy
SHELF_LIFT = 0.053                 # share of the height a shelf ring sits above its spot (the foot of the item's table):
                                   # the same pixels for a near and a far item
SHELF_RAISE = 0.0                  # metres above the item's spot in the world, before projecting: grows with nearness
                                   # (a near item's ring rises more), so it fits every item of a shelf; move LIFT into it
SHELF_DX = -0.008                  # share of the width: - moves the shelf ring left, + right (-0.008: ~15 px at 1920)
# per-shop nudges on top of SHELF_DX / SHELF_LIFT, as (right, up) in shares of the width / height: 'rome' moves every
# ring of that shop, ('rome', 1) one display (slot 0 = the shelf's first display; the log line 'shop: rings' names
# each ring's shop and slot). The shop names are the game files' (catalog 'shops'): rome, lisbon, naples, lyon,
# constantinople, mercs, mephisto
SHELF_TUNE = {
    'rome': (0.0, 0.01),              # 2026-12-10: both rings sat low
    ('rome', 1): (0.004, 0.006),      # the middle display: a little more up and right
    'lisbon': (0.008, 0.05),          # 2026-12-11: the Bash gem's and the bust's rings sat ~55 px low, a bit left
    ('lyon', 0): (0.024, 0.065),      # 2026-12-11: the Sausages' ring sat ~70 px under and ~45 px left of them
    'constantinople': (0.006, 0.09),  # 2026-12-11 (the Turks' shop): the Fervor gem's ring sat ~105 px low, a bit left
}
SHELF_CAPTION = 74                   # px at 1080p: a buy's caption on its display, this far above the ring's centre
SHELF_SPOTS = ('itemDisplay', 'placeholderParent')   # ShopOfferingDisplay parts tried, in order, for where the item is
PAGE_PRICE = 300                   # gold per page when the seller's deal maker is not found (Shop.deal_price): the
                                   # price is the shop's, 300 in one, 500 in another (2026-12-11); the ban or favor is free
# A deal's price is on its CatacombsDealMaker (the vendor you click): MakeDeal spends `price` gold (Player.SpendMoney)
# when `gem` is off, then fires MakeDealEvent, a UnityEvent whose persistent call is the deal's MakeDeal(). The deal
# holds no link to its maker, so the maker is found by that call's target. UnityEvent layout (Unity's managed code,
# read live 2026-12-11 on this game build: every maker's call named its deal and 'MakeDeal'): UnityEventBase
# m_PersistentCalls at +0x18 (PersistentCallGroup), its m_Calls List<PersistentCall> at +0x10, PersistentCall
# m_Target at +0x10.
EVENT_PERSISTENT, GROUP_CALLS, CALL_TARGET = 0x18, 0x10, 0x10


def deal_maker_targets(g, maker):
    """The objects a CatacombsDealMaker's MakeDealEvent calls (its deal), [] when unreadable."""
    ev = g.ptr(maker, 'CatacombsDealMaker', 'MakeDealEvent')
    grp = g.q(ev + EVENT_PERSISTENT) if ev else 0
    calls = g.q(grp + GROUP_CALLS) if grp else 0
    if not calls or not (g.learn(calls) or '').startswith('List'):
        return []
    return [t for t in (g.q(pc + CALL_TARGET) for pc in g.list_ptrs(calls) if pc) if t]
ARROWS = {(-1, -1): '↖', (0, -1): '↑', (1, -1): '↗', (-1, 0): '←', (1, 0): '→', (-1, 1): '↙', (0, 1): '↓', (1, 1): '↘'}


def item_id(g, cfg):
    """The item id (suffix stripped) of an ItemConfig object in game memory (its class is learned first)."""
    g.learn(cfg)
    return C.norm_id(g.mstr(g.ptr(cfg, 'ItemConfig', 'ItemId')))


def shelf_place(points, index, min_span=40.0, share=0.2):
    """Where item `index` stands among several items, from their SCREEN positions: an arrow plus words such as
    '↘ bottom right' or '↑ top'; 'middle' when it sits in the centre of the group. '' when it cannot be told.
    An axis counts only when the items spread over at least `min_span` px on it, and the item is off the group's
    centre by at least `share` of that spread."""
    if len(points) < 2 or any(p is None for p in points):
        return ''
    step = []
    for axis in (0, 1):
        vals = [p[axis] for p in points]
        span = max(vals) - min(vals)
        off = (points[index][axis] - sum(vals) / len(vals)) / span if span >= min_span else 0.0
        step.append(0 if abs(off) < share else (1 if off > 0 else -1))
    dx, dy = step
    if not dx and not dy:
        return 'middle'
    words = [('top', '', 'bottom')[dy + 1] if dy else '', ('left', '', 'right')[dx + 1] if dx else '']
    return '%s %s' % (ARROWS[(dx, dy)], ' '.join(w for w in words if w))


class Shop:
    """Catacomb advice: shop shelves, the rune wall and picker, ban wall, gem handover, Turk deal. Owns what it reads
    once per room (pool, one-item rule, gem baseline) and its log-once keys; plans through core.plans (Encounter)."""

    def __init__(self, core):
        self.core = core
        self._gem_base = None                    # {cur, total}: gems held at the first look at this shop visit
        self._shop_offers_shown = False          # offers on the shelves: the vendor already has its gems
        self._shop_notes, self._shop_line = [], False   # the room's notes; whether the shelf's plaque carries them
        self._pool_key = self._pool_logged = None
        self._pool_val = ([], 3)
        self._only_one_key, self._only_one = None, False
        self._rune_pick_why = 0                  # 0: nothing logged yet (None means 'showing')
        self._rune_pick_since = None
        self._rune_pick_seen = 0
        self._rune_pick_could = False            # canChoose was seen on in this choice (its going off = a click)
        self._rune_pick_logged = self._shelf_spots_logged = self._treasure_logged = None
        self._shop_dbg_t, self._shop_dbg = 0, None
        self._dice_seen = None                   # (room, dice last seen, dice spent there): shelf_rerolls

    def shop_shapes(self, cur, ids, ctx, w, h):
        """Shop room: marks on the shelves and, while the merchant still wants gems, the list of gems to hand over."""
        out = self.shop_object_shapes(cur, ids, ctx, w, h)
        left, _ = self.gems_still_needed(cur, ids)
        if left > 0 and not self._shop_offers_shown:          # gone once the offers are out (gems given, or none
                                                              # wanted: Mephisto, marks shops)
            # the gems to give: chosen for the full count on arrival, never re-ranked as you give; ticked off as the
            # piles shrink
            plan = self.core.plans.encounter('shop gems').get((cur,), lambda: (self.gems_to_give(ids, ctx, left),
                                                                    Counter(self.core.gem_ids(ids))))
            out += self.gem_suggest_shapes(self.gems_left_to_give(plan, ids), w, h)
        self.shop_debug(cur, ids)
        return out

    def gems_handed_over(self, cur):
        """Gem ids the game lists in Shop.currentGems, or None when that list cannot be read as gem ids."""
        g = self.core.lv.g
        try:
            ptr = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'currentGems')
            got = [C.norm_id(x) for x in g.list_str(ptr)] if ptr else None
        except Exception:
            log_once('shop: gems handed over')
            return None
        return got if got is not None and all(isinstance(x, str) and x.startswith('gem_') for x in got) else None

    def gems_still_needed(self, cur, ids):
        """(gems left to hand over, gems already handed over this visit).

        The total is GEMS_REQUIRED when the shop's config says it wants gems (ShopConfig.requireGemsToMakeOffers, a
        bool: read as one byte, the next byte is requireMarksToMakeOffers), 0 when it does not (Mephisto, marks
        shops) or cannot be read (no handover advice beats a wrong one). The game's
        requirementCount is the number handed over so far (logs/shop_debug.txt: 0 on arrival, 1 after one gem, 5 once
        the offers show). What you gave is the largest of three readings: that counter, the game's list of handed-over
        gems (type unverified) and the drop in your gem total since the first look at this shop. The baseline is kept
        for the whole visit and starts over only for another shop or after you gained gems."""
        g = self.core.lv.g
        cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
        if cfg:
            g.learn(cfg)                                      # ShopConfig's fields are known only once one is seen
        wants = g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers', 'b') if cfg else None
        total = GEMS_REQUIRED if wants else 0                 # unknown is not 'wants gems': say nothing
        progress = g.num(cur, 'CatacombsInteractionManager_Shop', 'requirementCount') or 0
        have = len(self.core.gem_ids(ids))
        base = self._gem_base
        if not base or base['cur'] != cur or have > base['total']:
            base = dict(cur=cur, total=have)                  # first look at this shop visit
        self._gem_base = base
        listed = self.gems_handed_over(cur)
        given = max(base['total'] - have, len(listed or []), progress, 0)
        return max(0, total - given), given

    def rune_pick_shapes(self, rc, ids, ctx, w, h):
        """The permanent rune choice after a boss (rc: the run state's rune_choice): the recommended rune ringed, once
        the runes can be picked; [] while they cannot (the reason is logged when it changes)."""
        why = ('turned off (runepick in config/overlay.json)' if not self.core.opt('runepick') else
               'PermanentRuneChoiceManager not found' if not rc else
               'no runes offered yet' if not rc.get('items') else
               'a rune was already picked' if rc.get('picked') or any(
                   str(i).endswith('-permanent') for i in rc.get('items') or ()) else
               'waiting for the runes to appear, or one was clicked' if not self.rune_picker_ready(rc) else None)
        self.rune_pick_status(why, rc)
        if why:
            return []
        opts = [C.norm_id(i) for i in rc['items'] if i]
        rows = self.core.plans.memo('rune_pick', (self.core.plans.build_key(ids, ctx), tuple(opts)), lambda: AD.rank_runes(
            self.core.cat, ids, ctx, opts))      # it is for the NEXT floor and stays: judged on what persists
        return self.rune_picker_labels(rows, w, h)

    def rune_pick_status(self, why, rc):
        """Log each change of why the rune pick shows nothing (or that it shows), with what the game offers."""
        if why != self._rune_pick_why:
            self._rune_pick_why = why
            log.debug('rune pick: %s (offered %s, canChoose=%s, picked=%s)', why or 'showing the recommendation',
                     rc.get('items'), rc.get('can_choose'), rc.get('picked'))

    def rune_picker_ready(self, rc):
        """True once the runes have finished appearing after the boss: the game sets PermanentRuneChoiceManager.canChoose
        when they can be picked. If that flag never comes (unverified), the mark shows RUNE_PICK_FALLBACK seconds
        after the choice opened anyway. Once canChoose was on, its going off means a rune was clicked: False from
        then on (2026-12-11: the ring followed the picked rune's display as it flew up-left to the HUD, until the
        game's `picked` flag came seconds later)."""
        now = time.time()
        since = self._rune_pick_since
        if since is None or now - self._rune_pick_seen > 2:     # a new choice: start the clock
            since = self._rune_pick_since = now
            self._rune_pick_could = False
        self._rune_pick_seen = now
        if rc.get('can_choose'):
            self._rune_pick_could = True
            return True
        return not self._rune_pick_could and now - since >= RUNE_PICK_FALLBACK

    def rune_picker_labels(self, rows, w, h):
        """The permanent rune choice after a boss: where each offered rune is on screen (PermanentRuneChoiceManager
        pickerDisplays, seen through the level camera), then rune_pick_marks."""
        g = self.core.lv.g
        rc = self.core.lv.singleton('PermanentRuneChoiceManager')
        cm = self.core.lv.singleton('CameraMovement')
        cam = g.ptr(cm, 'CameraMovement', 'camera') if cm else 0
        spots = {}
        if rc and cam:
            ids_ = [C.norm_id(i) for i in g.list_str(g.ptr(rc, 'PermanentRuneChoiceManager', 'itemIDs'))]
            pickers = self.core.obj_array(g.ptr(rc, 'PermanentRuneChoiceManager', 'pickerDisplays'))
            for iid, obj in zip(ids_, pickers):
                if obj:
                    try:
                        spots[iid] = self.core.obj_screen(obj, w, h, cam=cam, dy=0.8)
                    except Exception:
                        log_once('rune pick: picker position')
        else:
            log_once('rune pick: no %s' % ('PermanentRuneChoiceManager' if not rc else 'level camera'))
        return self.rune_pick_marks(rows, spots, w, h)

    def rune_pick_marks(self, rows, spots, w, h):
        """The recommended permanent rune (rows from advice.rank_runes, best first): the best one that helps Holy
        gets a gold sigil ring (bronze and gold rings, four diamond studs) with its few words of why above (the game
        shows the name); the log names it. Nothing when no rune helps; nothing is drawn over the other runes. Each new
        recommendation is logged once."""
        best = next((r for r in rows if AD.worth(dict(r, value=r.get('value') or 0))), None)
        if not best:
            return []
        k = scale(h)
        out = []
        p = spots.get(best['id'])
        if p:
            out += self.rune_pick_ring(p, best.get('short'), k)
        marked = '%s at %.0f,%.0f' % (best['name'], p[0], p[1]) if p else '%s: position unknown' % best['name']
        key = (tuple(r['id'] for r in rows), best['id'])
        if self._rune_pick_logged != key:
            self._rune_pick_logged = key
            log.debug('rune pick: take %s (+%.2f holy/s, %s); offered %s; marked on screen: %s', best['name'],
                     best['value'], best.get('why'), ', '.join(r['name'] for r in rows), marked)
            self.core.log_decision('rune_pick', key, advised=best['name'], options=[DEC.option(r) for r in rows])
        return out

    @staticmethod
    def rune_pick_ring(p, why, k, radius=RUNE_PICK_RING, why_dy=RUNE_PICK_WHY_DY):
        """The gold sigil ring (esp_style.sigil_ring) around a recommended permanent rune, its few words of why well
        below it; the shop shelf rings its items to buy with it too (radius SHELF_RING)."""
        return sigil_ring(p, why, k, radius, why_dy)

    def gems_to_give(self, ids, ctx, left):
        """The gems to hand over (advice.gems_to_give: the cheapest for Holy one at a time, at most GEM_CAP of a
        type): [(gem id, n)], None when you hold no gems. Logged with what you hold."""
        plan = AD.gems_to_give(self.core.cat, ids, ctx, left)
        log.debug('shop: %d gems wanted, give %s (held: %s)', left, plan, ', '.join(
            '%s %d' % (g, n) for g, n in Counter(self.core.gem_ids(ids)).most_common())
            or 'no gems')
        return plan

    def gems_left_to_give(self, plan, ids):
        """(gems plan, piles when planned) -> [(gem id, n still to give)]: each type ticked off by how much its pile
        shrank since. None when there was no plan."""
        gems, before = plan
        if gems is None:
            return None
        now = Counter(self.core.gem_ids(ids))
        return [(g, max(0, n - max(0, before[g] - now[g]))) for g, n in gems]

    def gem_suggest_shapes(self, todo, w, h):
        """One line for the room plaque: 'Gems: give 3 Regen, 1 Fire Rate, 1 Damage' (what is still to give).
        Nothing when you hold no gems or all is given; gone when the merchant has enough."""
        todo = [(g, n) for g, n in todo or () if n > 0]
        if not todo:
            return []
        names = ', '.join('%d %s' % (n, re.sub(r'\s+gem$', '', C.title(self.core.cat.name(g)), flags=re.I))
                          for g, n in todo)
        return [('plaque', w / 2, h * PLAQUE_SECOND, [('Gems: give ' + names, ST.pick(), int(20 * scale(h)), True)])]

    def rune_verdict(self, iid, ids, ctx):
        """(text, colour, why) for one revealed rune (page seller, shop shelf): the rune wall's mark
        (advice.wall_marks: ban what does not help Holy, favor what adds +10% or more, leave the rest)
        and its few words of why. Logged with the numbers."""
        name = C.title(self.core.cat.name(iid))
        try:
            m = AD.wall_marks(self.core.cat, ids, ctx, [iid])[iid]
            act, row = m['mark'], m['row']
            log.debug('rune verdict: %s %s (+%.2f holy/s, %s)', act, name, row['value'], row.get('why'))
            if act != 'leave':
                self.core.log_decision(act, (iid, 'verdict', (ctx or {}).get('stage')), id=iid, name=name,
                                  value=row['value'], mark=act, why=row.get('why'))
            return ('%s %s' % (RUNE_ACTION[act][0], name), {'favor': GREEN, 'ban': RED, 'leave': DIM}[act],
                    row.get('short') or '')
        except Exception:
            log_once('rune advice')
        return '%s %s' % (RUNE_ACTION['leave'][0], name), DIM, ''

    def shop_debug(self, cur, ids):
        """What the shop room looks like to the helper (logs/shop_debug.txt, written when it changes)."""
        now = time.time()
        if now - self._shop_dbg_t < 2:
            return
        self._shop_dbg_t = now
        try:
            g = self.core.lv.g
            disp = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopDisplay')
            rows = []
            for d in self.core.obj_array(g.ptr(disp, 'CatacombsShopDisplay', 'displays')) if disp else []:
                if d:
                    dcls = g.learn(d) or 'ShopOfferingDisplay'
                    cfg = g.ptr(d, dcls, 'currentItem')
                    iid = item_id(g, cfg) if cfg else None
                    rows.append((iid, self.core.cat.items.get(iid, {}).get('typeName'), iid in ids))
            base = self._gem_base or {}
            gems_total = len(self.core.gem_ids(ids))
            cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
            line = 'shop=%s shown=%s displays=%s given=%s wants_gems=%s listed=%s gems=%d(start %s)' % (
                self.shop_name([r[0] for r in rows if r[0]]), self._shop_offers_shown, rows, g.num(cur, 'CatacombsInteractionManager_Shop', 'requirementCount'),
                g.num(cfg, 'ShopConfig', 'requireGemsToMakeOffers', 'b') if cfg else None,
                self.gems_handed_over(cur), gems_total, base.get('total'))
            if line != self._shop_dbg:
                self._shop_dbg = line
                log.debug('shop: %s', line)
                with open(os.path.join(C.ROOT, 'logs', 'shop_debug.txt'), 'a', encoding='utf-8') as f:
                    f.write(time.strftime('%H:%M:%S ') + line + '\n')
        except Exception:
            log_once('shop debug')

    def shop_pool(self, cur, seen=()):
        """(pool item ids, items per shelf) of the shop's config, read once per shop room (it does not change).
        When the live ShopConfig gives no items, the pool comes from the game files instead (catalog 'shops'): the
        shop whose offeredItems hold most of the items `seen` on its shelves (bought ones too). Logged once."""
        if self._pool_key == cur and self._pool_val[0]:
            return self._pool_val
        g = self.core.lv.g
        val, raw = ([], 3), None
        try:
            cfg = g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopConfig')
            g.learn(cfg)
            raw = [item_id(g, c) for c in g.list_ptrs(g.ptr(cfg, 'ShopConfig', 'offeredItems')) if c]
            val = ([i for i in raw if i in self.core.cat.items], max(1, g.num(cfg, 'ShopConfig', 'offeringAmount') or 3))
        except Exception:
            log_once('shop: pool for the reroll advice')
        src = 'live ShopConfig'
        if not val[0] and seen:
            name = self.shop_name(seen)
            if name:
                val = ([i for i in self.core.cat.shops[name] if i in self.core.cat.items],
                       self.core.cat.shop_slots.get(name, 3))
                src = 'game files, shop %s (live read gave %s)' % (name, 'an error' if raw is None else
                                                                  '%d ids' % len(raw))
        if self._pool_logged != (cur, src):
            self._pool_logged = (cur, src)
            log.debug('shop: pool of %d items, %d per shelf, from %s', len(val[0]), val[1], src)
        self._pool_key, self._pool_val = cur, val
        return val

    def shop_only_one(self, cur):
        """True when this shop sells one item per visit (CatacombsInteractionManager_Shop.onlyOneChoice). Read once
        per shop room and logged; False when it cannot be read."""
        if self._only_one_key != cur:
            val = False
            try:
                val = bool(self.core.lv.g.num(cur, 'CatacombsInteractionManager_Shop', 'onlyOneChoice', 'b'))
            except Exception:
                log_once('shop: onlyOneChoice')
            self._only_one_key, self._only_one = cur, val
            log.debug('shop: %s', 'one item per visit (onlyOneChoice)' if val else 'buy as many as you like')
        return self._only_one

    def shop_name(self, items):
        """The game files' name of the shop (catalog 'shops') whose offeredItems hold most of `items`, or None."""
        shops = getattr(self.core.cat, 'shops', None) or {}
        name = max(shops, key=lambda n: len(set(items) & set(shops[n])), default=None)
        return name if name and set(items) & set(shops[name]) else None

    def shop_plan(self, cur, ids, ctx, shelf, seen=()):
        """advice.shop_plan for the shelf in front of you (what to buy, and whether to reroll for more gear), with
        the shop's pool and name when you have dice. Each new plan is logged ('shop: ...')."""
        dice = self.core.state.get('rerolls') or 0
        try:
            pool, _ = self.shop_pool(cur, seen or shelf) if dice > 0 else ([], 3)
            # the shop is named from what stands on its shelves, as the rings name it ('shop: rings in ...'); the pool
            # only when the shelf names none. Run 25: the Turks' shelf rang as constantinople but planned a reroll.
            shop = self.shop_name(list(seen or ()) + list(shelf or ())) or self.shop_name(pool)
            info = AD.shop_plan(self.core.cat, ids, ctx, shelf, pool, dice, only_one=self.shop_only_one(cur),
                                shop=shop)
        except Exception:
            log_once('shop plan')                    # no advice for this shelf; cups, gems and the panel still show
            return dict(buys=[], reroll=False, hope=[], dice=int(dice), why='', shop=None)
        info['shop'] = shop
        log.info('shop: plan in %s: %s%s (%d dice, pool of %d); %s', shop or 'an unknown shop',
                 'buy ' + ', '.join('%s (%s)' % (r['id'], r.get('tier')) for r in info['buys']) if info['buys']
                 else 'buy nothing', ', then reroll' if info['reroll'] else '', dice, len(pool), info['why'])
        return info

    def shop_object_shapes(self, cur, ids, ctx, w, h):
        """Marks on the shop shelves, the cups game and the hidden second shop (Turks deal). The page seller and
        treasure in the room are short notes on the shop's one top plaque (shop_notes), never a plaque of their own
        beside the game's UI."""
        g = self.core.lv.g
        out, notes, turks = [], [], []
        self._page_reserve = 0                 # gold the page seller's payments take first (ban_pages_note)
        for deal in self.core.obj_array(g.ptr(cur, 'CatacombsInteractionManager_Shop', 'deals')):
            if deal and not g.q(deal + 0x10):
                kind_off = g.learn(deal) or ''
                if kind_off == 'CatacombsDeal_Turks':
                    log_once('turks: deal listed but not active (q 0x10 is 0)')
            if not deal or not g.q(deal + 0x10):
                continue
            kind = g.learn(deal) or ''
            if kind == 'CatacombsDeal_Cups':
                out += self.cups_shapes(deal, kind, ids, ctx, w, h)
            elif kind == 'CatacombsDeal_Turks':
                turks.append(self.turks_offer(deal, kind, ids, ctx, cur))
            elif kind == 'CatacombsDeal_BanPages' and self.core.opt('runes'):
                notes += self.ban_pages_note(deal, kind, ids, ctx)
        # the Turks deals share one spot: the best offer of the shop is the one shown (the rest are logged)
        turks = [t for t in turks if t]
        best = max((t for t in turks if t['deal']), key=lambda t: t['deal']['pick']['value'], default=None)
        reroll = guarded('turks reroll', lambda: self.turks_reroll(turks, ids, ctx), None) if turks else None
        if reroll and reroll['reroll']:                     # the dice first: a better trade is likely
            out += self.turks_reroll_line(best, reroll, w, h)
        elif best:
            out += self.turks_line(best, w, h)
        elif turks:                                         # a Turks deal is here and nothing in it is worth the gems
            out += [('plaque', w / 2, h * PLAQUE_SECOND, [('Turks: skip', P_RED, int(15 * scale(h)), True)])]
        self._shop_notes = self.treasure_note() + notes
        self._shop_line = False
        out = self.shelf_shapes(cur, ids, ctx, w, h) + out
        if self._shop_notes and not self._shop_line:          # no shelf instruction yet: the notes alone on top
            out.append(('plaque', w / 2, h * PLAQUE_TOP, scaled(self.note_lines(self._shop_notes), scale(h))))
        return out

    @staticmethod
    def note_lines(notes):
        """Plaque lines for the room's notes [(text, actionable)]: a note that asks for something ('Pages: favor
        Focus') gets its own line as big as the shelf's; the rest ('Treasure', 'Pages: skip Noise') share one small
        line."""
        lines = [(t, P_GOLD, 20) for t, act in notes if act]
        minor = [t for t, act in notes if not act]
        if minor:
            lines.append((' · '.join(minor), P_PARCH, 15))
        return lines

    def treasure_note(self):
        """[('Treasure', False)] ('Treasure x2' for two or more) while the room still holds treasure, else []: a note
        on the room's top plaque (the info panel is hidden in catacomb rooms). Each change of the count is logged
        with the room."""
        if not self.core.opt('treasure'):
            return []
        try:
            n = self.core.secrets.treasure_count() or 0
        except Exception:
            log_once('treasure count (room)')
            return []
        key = (self.core.room_cls, n)
        if key != self._treasure_logged:
            self._treasure_logged = key
            log.debug('catacombs: %s, treasure left %d', key[0] or 'no room', n)
        return [('Treasure' if n == 1 else 'Treasure x%d' % n, False)] if n else []

    def room_notes(self, out, notes, w, h):
        """A catacomb room's notes ('Treasure') as a top plaque after the room's own: esp.room_plaque merges them
        under its lines (the rune wall's 'Done')."""
        if not notes:
            return out
        return out + [('plaque', w / 2, h * PLAQUE_TOP, scaled(self.note_lines(notes), scale(h)))]

    def deal_price(self, deal):
        """The gold one payment to `deal` takes: the price of the deal maker whose MakeDealEvent calls it (the heap
        scan's makers, esp_secrets), cached per deal; None while unknown (the scan not done, no maker found, or a
        maker in gem mode)."""
        cache = self.__dict__.setdefault('_deal_prices', {})
        if deal in cache:
            return cache[deal]
        sec, g = self.core.secrets, self.core.lv.g
        if not sec.deal_makers:
            sec.start_secret_scan()                  # once per visit; the secrets feature may be off
            return None
        for m in sec.deal_makers:
            if deal in deal_maker_targets(g, m):
                price = g.num(m, 'CatacombsDealMaker', 'price')
                gem = g.num(m, 'CatacombsDealMaker', 'gem', 'b')
                cache[deal] = int(price) if price and price > 0 and not gem else None
                log.info('deal price: %s costs %s gold (deal maker %#x%s)', g.learn(deal), cache[deal], m,
                         ', in gem mode' if gem else '')
                return cache[deal]
        return None

    def page_price(self, deal):
        """(price per page, known): the seller's own price (deal_price), else PAGE_PRICE once the scan is done
        without finding it (logged once); None while the scan still runs, so no 300 shows before the real 500."""
        price = guarded('pages: deal price', lambda: self.deal_price(deal), None)
        if price:
            return price
        if self.core.secrets.scanning():
            return None
        missed = self.__dict__.setdefault('_price_missed', set())
        if deal not in missed:
            missed.add(deal)
            log.warning('pages: no deal maker found for the page seller %#x: %d gold per page assumed', deal,
                        PAGE_PRICE)
        return PAGE_PRICE

    def ban_pages_note(self, deal, kind, ids, ctx):
        """The page seller (CatacombsDeal_BanPages: pay PAGE_PRICE gold, the next page in the seller's order shows,
        then ban or favor it for free) as the shop plaque's notes [(text, actionable)]:
          'Pages ✔ Spread'                a shown page to act on now
          'Pages: pay 2 x 300g → ✔ Spread' the payments that reach the last page to ban or favor (advice.page_payments;
                                          the skip pages in front of it are paid through), gold allowing: the pages
                                          come before the shelf (their cost is reserved, `_page_reserve`)
          'Not enough gold for ✔ Fervor'   the pages to act on that the gold does not reach
          "Pages: don't pay" / "Pages: don't pay more"   nothing hidden is worth a payment
        The verdicts (the rune wall's marks) are planned once for this seller's pages (Encounter) and logged as a
        'pages' decision; the payments tick off as dealCount grows. [] when every page is done, and [] (nothing
        planned) until the seller has dealt its pages: before the vendors come (the room's seals) no page can be read,
        and a plan of unread pages said "Pages: don't pay", then changed once they showed (2026-12-11, run 26).
        The seller's order is not shown: what to pay and what the gold misses is all the player acts on."""
        g = self.core.lv.g
        unlocked, banned, favored = self.core.save.rune_pool_state()
        done = set(banned) | set(favored)
        pages = []
        for page in self.core.obj_array(g.ptr(deal, kind, 'banPages')):
            pc = (g.learn(page) or 'BanPage') if page else None
            cfg = g.ptr(page, pc, 'currentConfig') if pc else 0
            iid = item_id(g, cfg) if cfg else None
            pages.append(iid if iid and iid in self.core.cat.items else None)     # the position counts, read or not
        dealt = any(pages)
        if dealt != getattr(self, '_pages_dealt', None):
            self._pages_dealt = dealt
            log.debug('pages: %s', 'the seller has dealt %d pages' % len(pages) if dealt else
                      'no page can be read yet (the seller has not dealt): no advice')
        price = self.page_price(deal) if dealt else None
        if not dealt or not price:                          # unread pages, or the price still being read
            self._page_reserve = 0
            return []
        num = getattr(g, 'num', None)
        paid = guarded('pages: dealCount', lambda: num(deal, kind, 'dealCount'), 0) if num else 0
        limit = guarded('pages: maxDeals', lambda: num(deal, kind, 'maxDeals'), None) if num else None
        # verdicts planned once for this seller's pages (Encounter): paying gold or acting on a page changes nothing
        plan = self.core.plans.encounter('page seller').get((deal, tuple(pages)), lambda: self.page_plan(
            deal, pages, done, ids, ctx, paid, price))
        acts = ['done' if i in done else plan.get(i, ('skip',))[0] if i else 'skip' for i in pages]
        mark = {'favor': RUNE_ACTION['favor'][0].split()[0], 'ban': RUNE_ACTION['ban'][0].split()[0], 'skip': 'skip'}

        def short(i):
            name = C.title(self.core.cat.name(i)) if i else '?'
            return name[5:] if name.startswith('Holy ') else name           # 'Collapse': short
        paid = max(0, min(int(paid or 0), len(pages)))
        pay = AD.page_payments(acts, paid, (ctx or {}).get('gold') or 0, price, limit)
        self._page_reserve = pay['cost']
        notes = []
        # the pages on show: one per payment, or all of them once a one-payment seller is paid (maxDeals 1:
        # WaitThenReveal uncovers every page). While one is still to ban or favor, each shown page gets its word, a
        # skip too, so none goes unmentioned ('Pages ✖ Haste · skip Hystery'); once acted on, the line goes
        shown = [i for i in (range(len(pages)) if limit == 1 and paid else range(paid)) if acts[i] != 'done']
        if any(acts[i] in AD.PAGE_ACTS for i in shown):
            notes.append(('Pages ' + ' · '.join('%s %s' % (mark[acts[i]], short(pages[i])) for i in shown), True))
        hidden = range(paid, min(len(pages), limit) if limit and limit > 0 else len(pages))
        if pay['afford']:
            targets = ', '.join('%s %s' % (mark[acts[i]], short(pages[i])) for i in pay['targets'])
            notes.append(('Pages: pay %d x %dg → %s' % (pay['afford'], price, targets), True))
        if pay['missed']:
            notes.append(('Not enough gold for ' + ', '.join(
                '%s %s' % (mark[acts[i]], short(pages[i])) for i in pay['missed']), False))
        if not pay['need'] and len(hidden):
            notes.append(("Pages: don't pay more" if paid else "Pages: don't pay", False))
        return notes

    def page_plan(self, deal, pages, done, ids, ctx, paid, price=PAGE_PRICE):
        """{rune id: (act, verdict text)} for the seller's pages (act 'ban', 'favor' or 'skip'), made once; logged as
        a 'pages' decision with the pages in the seller's order and the payments planned then."""
        plan = {}
        for i in pages:
            if not i or i in done:
                continue
            txt = self.rune_verdict(i, ids, ctx)[0]
            plan[i] = ('skip' if txt.startswith(RUNE_ACTION['leave'][0]) else
                       'ban' if txt.startswith(RUNE_ACTION['ban'][0]) else 'favor', txt)
        acts = ['done' if i in done else plan.get(i, ('skip',))[0] if i else 'skip' for i in pages]
        pay = AD.page_payments(acts, paid, (ctx or {}).get('gold') or 0, price)
        log.info('pages: seller order %s; paid %s; pay %d more (%d afforded, %dg at %dg a page)', ', '.join(
            '%s %s' % (a, i) for a, i in zip(acts, pages)), paid, pay['need'], pay['afford'], pay['cost'], price)
        self.core.log_decision('pages', (deal, tuple(pages)), pay=pay['need'], afford=pay['afford'],
                               price=price, paid=paid,
                               options=[dict(id=i, name=self.core.cat.name(i) if i else None, mark=a, order=n)
                                        for n, (i, a) in enumerate(zip(pages, acts))])
        return plan

    def shelf_items(self, disp):
        """[(display object, item id)] for the items currently on the shop shelves."""
        g = self.core.lv.g
        g.learn(disp)
        items = []
        for d in self.core.obj_array(g.ptr(disp, 'CatacombsShopDisplay', 'displays')):
            if not d:
                continue
            dcls = g.learn(d) or 'ShopOfferingDisplay'           # per-city subclass, e.g. ShopOfferingDisplay_Rome
            cfg = g.ptr(d, dcls, 'currentItem')
            if cfg:
                iid = item_id(g, cfg)
                if iid:
                    items.append((d, iid))
        return items

    def shelf_shapes(self, cur, ids, ctx, w, h):
        """The best buy on the shelves gets a starred name, a revealed rune gets favor / keep / ban, and one line says
        what to do when nothing is worth it (skip, or spend a reroll). Bought items get nothing. A shop that sells one
        item per visit says Done once one is bought."""
        ctx = self.spares(ids, ctx)                          # the gems you can sell for nothing count as gold
        self._shop_offers_shown = False
        disp = self.core.lv.g.ptr(cur, 'CatacombsInteractionManager_Shop', 'shopDisplay')
        if not disp:
            return []
        items = self.shelf_items(disp)
        self._shop_offers_shown = bool(items)                # offers on the shelves: the vendor already has its gems
        seen = [i for _, i in items]
        if not seen:
            # the shelf is still loading (or a reroll empties it for a moment): no plan from an empty shelf, which
            # settled as 'nothing to buy' and then flashed until the real shelf was planned. The last advice stays.
            held = self.core.plans.encounter('shop shelf', SHOP_SETTLE).held(cur, None)
            return self.shop_advice_line(*held[:2], w, h, planned=held[2]) if held else []
        # the shelf's plan (Encounter): made once the shelf (displays, items incl. bought ones, dice) held still for
        # SHOP_SETTLE (a reroll takes the die first, then refills the displays one by one), then kept as you buy:
        # bought items drop off it and it never switches to another item. A bought display keeps its item (it only
        # goes inactive), so what was bought is counted: how many more of each item you hold than when the plan was
        # made (two Ale on the shelf: buying one leaves the other to buy)
        enc = self.core.plans.encounter('shop shelf', SHOP_SETTLE)
        plan = enc.get((cur, self.shelf_slots(disp, seen), tuple(seen), self.shelf_rerolls(cur)),
                       lambda: self.shelf_plan(cur, ids, ctx, items, seen) + (Counter(ids),))
        if not enc.ready:
            held = enc.held(cur, None)               # mid-reroll: the last advice stays until the new shelf is planned
            return self.shop_advice_line(*held[:2], w, h, planned=held[2]) if held else []
        rr, buys, runes, base = plan
        owned = Counter(ids)
        bought = {i: owned[i] - base[i] for i in set(seen) if owned[i] > base[i]}
        left = Counter(bought)
        shelf = []                                           # the displays still for sale, bought ones dropped
        for d, i in items:
            if left[i] > 0:
                left[i] -= 1
            else:
                shelf.append((d, i))
        items = shelf
        out = []
        for d, iid in items:
            if iid in runes:
                txt, col = runes[iid]
                out += self.core.obj_label(d, txt, col, 16, w, h, dy=0.9)
        # each buy gets a display of its own: the same item twice on the shelf is two buys on two displays
        free = [(d, i) for d, i in items]
        done = Counter(bought)                               # the planned buys already made tick off first
        todo = []
        for i, _ in buys:
            if done[i] > 0:
                done[i] -= 1
                continue
            d = next((x for x in free if x[1] == i), None)
            if d:
                free.remove(d)
                todo.append((i, d[0]))
        if bought and self.shop_only_one(cur):              # one item per visit, and it is bought: nothing left to do
            todo = []
        todo, short = self.affordable(cur, todo, rr, self.after_pages(ctx))
        price = {r['id']: r['price'] for r in (rr or {}).get('buys') or () if r.get('currency', 'gold') == 'gold'
                 and r.get('price') is not None}
        sell = AD.selling(self.after_pages(ctx), sum(price.get(i, 0) for i, _ in todo))   # spare gems, then teeth
        # each item to buy gets the rune pick's ring where the item stands (shelf_spot, lifted SHELF_LIFT: the spot
        # is the foot of the item's table); without a spot, a word on the plaque says where it is among the shelf's
        # displays (the display itself does not sit on its item). The rings carry no words: a plaque under the tables
        # names the buys in order ('Buy Ale · Ale · Mutton'; 'Buy 1', 'Buy 2' on the rings only repeated it)
        k = scale(h)
        spots = [self.shelf_spot(d, w, h, SHELF_RAISE) for _, d in todo]
        shop = self.shop_name(seen)
        slots = {d: n for n, (d, _) in enumerate(self.shelf_items(disp))}
        ringed = []
        for (i, d), (p, _src) in zip(todo, spots):
            if p:
                dx, up = self.shelf_nudge(shop, slots.get(d))
                p = (p[0] + dx * w, p[1] - up * h)
                out += self.rune_pick_ring(p, '', k, SHELF_RING)
                # the caption sits on the display, above its ring: the first buy 'Buy', the rest 'then' (in order)
                out.append(self.shelf_caption(p, ('Buy ' if not ringed else 'then ') + C.title(self.core.cat.name(i)),
                                              self.buy_colour(rr, i), h))
                ringed.append(i)
        self.log_shelf_spots(cur, todo, spots, shop, slots)
        todo = [(i, '' if p else self.shelf_hint(items, d, w, h), bool(p)) for (i, d), (p, _) in zip(todo, spots)]
        if items or bought:
            out += self.shop_advice_line(rr, todo, w, h, planned=bool(buys), short=short, sell=sell)
            enc.say(cur, (rr, todo, bool(buys)))
        else:                                                # the shelf is empty mid-refill: the last advice stays
            held = enc.held(cur, None)
            if held:
                out += self.shop_advice_line(*held[:2], w, h, planned=held[2])
            else:                                            # nothing held yet: one short line, the room's notes too
                k = scale(h)
                lines = [('Shelf: empty', P_PARCH, 20)] + self.note_lines(self._shop_notes)
                self._shop_line = True
                out.append(('plaque', w / 2, h * PLAQUE_TOP, scaled(lines, k)))
        return out

    def spares(self, ids, ctx):
        """ctx with the spare gems (advice.with_spares: gems that add nothing to the target, 100 g each), made once per
        build (selling one changes the ids: made again, so the purse plus the gems left stays the same)."""
        if not ctx:
            return ctx
        try:
            spare = self.core.plans.memo('spare gems', self.core.plans.build_key(ids, ctx),
                                         lambda: AD.spare_gems(self.core.cat, ids, ctx))
        except Exception:
            log_once('shop: spare gems')
            spare = ()
        return dict(ctx, spare_gems=spare)

    def after_pages(self, ctx):
        """ctx with the gold the page seller's payments still take (`_page_reserve`) set aside: the pages to ban or
        favor come before the shelf (user, 2026-12-11)."""
        reserve = getattr(self, '_page_reserve', 0) or 0
        if not reserve or not ctx:
            return ctx
        return dict(ctx, gold=max(0, (ctx.get('gold') or 0) - reserve))

    def affordable(self, cur, todo, rr, ctx):
        """(todo, short): the planned buys the purse still pays for, in the plan's order, and the ones it no longer
        does. The plan is made once, with the purse of that moment; gold spent elsewhere since (favoring pages at the
        rune wall, another shelf) is the player acting, so a buy it no longer covers is dropped, never swapped for
        another (logged once per shelf). A buy without a price (tests) always stays."""
        price = {r['id']: (r['price'], r.get('currency') or 'gold') for r in (rr or {}).get('buys') or ()
                 if r.get('price') is not None}
        purse = dict(gold=AD.spendable(ctx), marks=(ctx or {}).get('marks') or 0)     # teeth too
        keep, short = [], []
        for i, d in todo:
            cost, money = price.get(i, (None, None))
            if cost is None or cost <= purse.get(money, 0):
                if cost is not None:
                    purse[money] -= cost
                keep.append((i, d))
            else:
                short.append(i)
        key = (cur, tuple(short))
        if short and getattr(self, '_short_logged', None) != key:
            self._short_logged = key
            log.debug('shop: the purse (%s gold, %s marks) no longer pays for %s: dropped from the plan',
                      (ctx or {}).get('gold'), (ctx or {}).get('marks'), ', '.join(short))
        return keep, short

    @staticmethod
    def buy_colour(rr, iid):
        """Green for a Holy buy, gold for a lifesaver or good gear (advice.shop_tier): not Holy advice."""
        tier = next((r.get('tier') for r in (rr or {}).get('buys') or () if r.get('id') == iid), 'holy')
        return ST.pick() if tier in (None, 'holy') else P_GOLD

    def shelf_caption(self, p, text, col, h):
        """A buy's caption on its display: one line just above the ring at p (SHELF_CAPTION px at 1080p), in the buy's
        colour (green Holy gear, gold other gear). Replaces the plaque that used to name the buys under the tables."""
        return ('text', p[0], p[1] - SHELF_CAPTION * scale(h), text, col, 18)

    def shelf_spot(self, d, w, h, dy=0.0):
        """((x, y) or None, source): where a shelf display's item is on screen, `dy` metres above it, from the first
        of SHELF_SPOTS that has a position (the item's model, then its placeholder), else the display itself
        ('display')."""
        g = self.core.lv.g
        try:
            c = g.learn(d) or 'ShopOfferingDisplay'
        except Exception:
            log_once('shop: shelf spot class')
            return None, 'none'
        for f in SHELF_SPOTS:
            try:
                p = g.ptr(d, c, f)
                if not p:
                    continue
                s = (self.core.go_screen(p, w, h, dy=dy) if (g.learn(p) or '') == 'GameObject'
                     else self.core.obj_screen(p, w, h, dy=dy))
            except Exception:
                log_once('shop: shelf spot ' + f)
                continue
            if s:
                return s, f
        try:
            return self.core.obj_screen(d, w, h, dy=dy), 'display'
        except Exception:
            log_once('shop: shelf spot display')
            return None, 'none'

    @staticmethod
    def shelf_nudge(shop, slot):
        """(right, up) in shares of the width / height for a shelf ring: SHELF_DX / SHELF_LIFT plus the shop's and
        the display's SHELF_TUNE nudges."""
        dx, up = SHELF_DX, SHELF_LIFT
        for key in (shop, (shop, slot)):
            ndx, nup = SHELF_TUNE.get(key, (0.0, 0.0))
            dx, up = dx + ndx, up + nup
        return dx, up

    def log_shelf_spots(self, cur, todo, spots, shop=None, slots=None):
        """Log once per shelf plan where each item to buy was ringed (before the nudges), which part gave the spot,
        and the shop and slot SHELF_TUNE keys on, to check the rings against a screenshot."""
        key = (cur, tuple(i for i, _ in todo))
        if not todo or self._shelf_spots_logged == key:
            return
        self._shelf_spots_logged = key
        slots = slots or {}
        log.info('shop: rings in %s: %s', shop, '; '.join(        # info: logged without --debug, to tune SHELF_TUNE
            '%s slot %s at %s (%s)' % (i, slots.get(d), '%.0f,%.0f' % p if p else 'unknown', src)
            for (i, d), (p, src) in zip(todo, spots)))

    def shelf_rerolls(self, cur):
        """Dice spent in this shop room so far (each one a shelf reroll): part of the shelf's encounter key. Not the
        dice count: a bought Wooden Die adds a die, which re-planned the shelf and rang the bought die again."""
        dice = self.core.state.get('rerolls') or 0
        room, last, spent = self._dice_seen if self._dice_seen and self._dice_seen[0] == cur else (cur, dice, 0)
        spent += max(0, last - dice)
        self._dice_seen = (cur, dice, spent)
        return spent

    def shelf_slots(self, disp, seen):
        """Number of shelf displays (a reroll empties and refills them): part of the shelf's encounter key."""
        try:
            return sum(1 for d in self.core.obj_array(self.core.lv.g.ptr(disp, 'CatacombsShopDisplay', 'displays')) if d)
        except Exception:
            log_once('shop: shelf slots')
            return len(seen)

    def shelf_plan(self, cur, ids, ctx, items, seen):
        """(shop plan, [(item id, None)] to buy, rune verdicts) for a settled shelf. Logged."""
        rr = self.shop_plan(cur, ids, self.after_pages(ctx), [i for _, i in items], seen)
        buys = [(r['id'], None) for r in rr['buys']]
        runes = {i: self.rune_verdict(i, ids, ctx) for _, i in items
                 if C.item_kind(self.core.cat, i) == 'rune' and self.core.opt('runes')}
        log.debug('shop: plan for this shelf (%s): %s%s%s', ', '.join(seen) or 'empty',
                 'buy ' + ', '.join(r['id'] for r in rr['buys']) if buys else 'buy nothing',
                 ', then reroll' if rr and rr['reroll'] else '',
                 '; runes: ' + ', '.join(v[0] for v in runes.values()) if runes else '')
        buy_ids = [i for i, _ in buys]
        tiers = {r['id']: r.get('tier') for r in rr['buys']}
        try:
            rows = AD.offer_rows(self.core.cat, ids, ctx, list(seen))
        except Exception:
            log_once('decision log: shop rows')
            rows = [dict(id=i) for i in seen]
        self.core.log_decision('shop', (cur, tuple(seen), rr.get('dice')), buys=buy_ids, reroll=bool(rr.get('reroll')),
                          dice=rr.get('dice'), hope=rr.get('hope'), why=rr.get('why'), shop=rr.get('shop'),
                          options=[DEC.option(r, price=r.get('price'), currency=r.get('currency'),
                                              buy=r['id'] in buy_ids, tier=tiers.get(r['id']))
                                   for r in rows])
        return rr, buys, runes

    def shelf_hint(self, items, d, w, h):
        """'  ↘' ...: where the display `d` is on screen relative to the other shelf displays (the arrow alone)."""
        try:
            pts = [self.core.obj_screen(o, w, h) for o, _ in items]
            word = shelf_place(pts, [o for o, _ in items].index(d))
        except Exception:
            log_once('shop: shelf hint')
            return ''
        return '  ' + word.split()[0] if word else ''         # the arrow alone: '↘'

    def shop_advice_line(self, rr, todo, w, h, planned=False, short=(), sell=None):
        """The shop's one plaque (moved to the far left with the room's other lines: esp.room_plaque). Every line
        names what it is about: the shelf ('Shelf: buy Red Mare ↘' + 'then reroll', 'Shelf: reroll', 'Shelf: buy Red Mare ↘', 'Shelf: done' once the planned
        buys are made, or in parchment when nothing here helps and a reroll is not worth a die), then the room's notes (note_lines: 'Pages: favor Focus', 'Treasure'). The plan's why
        ('Looking for: ...') goes to the log only. A buy line is green for Holy gear, gold for other gear.
        todo: [(item id, where, ringed)] still to buy from the shelf's plan: a ringed item ('Buy 1' on the shelf) is
        not named again, only one without a ring; planned: the plan had buys at all; short: planned buys the purse no
        longer pays for (affordable): 'Shelf: not enough gold' when nothing else is left; sell: what to sell first
        for the buys left (advice.selling: spare gems, then the teeth): 'Sell 3 Damage gems first'. Nothing to say:
        no plaque."""
        k = scale(h)
        named = [(i, where) for i, where, ringed in todo if not ringed]
        name = ', '.join(C.title(self.core.cat.name(i)) + (where or '') for i, where in named)
        colour = ST.pick() if all(self.buy_colour(rr, i) == ST.pick() for i, _ in named) else P_GOLD
        lines = []
        if rr and rr['reroll'] and named:           # two short lines: the room plaque on the left is narrow
            lines += [('Shelf: buy %s' % name, colour, 24), ('then reroll', P_GOLD, 15)]
        elif rr and rr['reroll'] and todo:          # the captions on the rings say what to buy first
            lines.append(('Then reroll', P_GOLD, 20))      # the captions on the displays say what to buy
        elif rr and rr['reroll']:
            lines.append(('Shelf: reroll', P_GOLD, 24))
        elif named:
            lines.append(('Shelf: buy %s' % name, colour, 24))
        elif todo:
            pass                                    # every item to buy has its ring: nothing to add
        elif short:
            lines.append(('Shelf: not enough gold', P_PARCH, 20))
        elif planned:
            lines.append(('Shelf: done', P_GREEN, 20))
        else:                                       # nothing to buy and no reroll worth a die: move on
            lines.append(('Shelf: done', P_PARCH, 20))
        words = AD.sell_words(self.core.cat, sell) if isinstance(sell, dict) else ('sell the teeth' if sell else '')
        if words and todo:
            lines.append((words[:1].upper() + words[1:] + ' first', P_GOLD, 15))
        lines += self.note_lines(self._shop_notes)
        self._shop_line = True
        return [('plaque', w / 2, h * PLAQUE_TOP, scaled(lines, k))] if lines else []

    def cups_shapes(self, deal, kind, ids, ctx, w, h):
        """Cups game: a starred name above the cup holding the gem that adds most to Holy (advice.pick_gem); nothing
        when no cup holds one that helps, and nothing once the won gem is taken: a gem pile grew since the cups were
        first seen (the low mark per type, as handing gems to the merchant shrinks piles first). Done stays done for
        this cups game: its cups still sit on the table and still read their gem ids."""
        g = self.core.lv.g
        plan = self.core.plans.encounter('cups').get((deal,), lambda: dict(low=Counter(self.core.gem_ids(ids)), done=False))
        now = Counter(self.core.gem_ids(ids))
        if not plan['done'] and any(n > plan['low'][gem] for gem, n in now.items()):
            plan['done'] = True
            log.debug('cups: a %s was taken, label off', ', '.join(gem for gem, n in now.items() if n > plan['low'][gem]))
        if plan['done']:
            return []
        plan['low'] = plan['low'] & now
        cups = []
        for cup in self.core.obj_array(g.ptr(deal, kind, 'cups')):
            if cup:
                cups.append((cup, g.num(cup, g.learn(cup) or 'CatacombsCup', 'currentGemID')))
        gem_of = {gid: GEM_BY_INDEX[gid] for _, gid in cups if 0 <= gid < len(GEM_BY_INDEX)}
        best = AD.pick_gem(self.core.cat, ids, ctx, list(gem_of.values())) if len(set(gem_of.values())) > 1 else None
        if not best:
            return []
        out = []
        for cup, gid in cups:
            if gem_of.get(gid) == best:
                out += self.core.obj_label(cup, '★ ' + CUP_NAMES.get(gid, str(gid)), ST.pick_raw(), 16, w, h, dy=0.6)
        return out

    def log_turks(self, gem, need, gem_idx, offers, ids, deal):
        """Turks deal, logged once per distinct reading (debug): the gem it takes and how many, what you hold of it,
        each offer read off the displays and what the advice made of the deal (pick, ok, or why none)."""
        held = Counter(ids)[gem] if gem else None
        names = [self.core.cat.name(i) for i in offers]
        if deal:
            verdict = 'pick %s, value %.1f, ok %s' % (deal['pick']['id'], deal['pick']['value'], deal['ok'])
        elif not gem:
            verdict = 'no gem read (gemID %s)' % gem_idx
        elif held is not None and held < need:
            verdict = 'too few gems (hold %d of %d)' % (held, need)
        else:
            verdict = 'no offer helps Holy'
        key = (gem, need, tuple(offers), held, verdict)
        seen = self.__dict__.setdefault('_turks_logged', set())     # one line per distinct reading, every deal
        if key in seen:
            return
        seen.add(key)
        log.debug('turks: takes %s x%s (gemID %s), you hold %s; offers read %d: %s; %s', gem, need, gem_idx, held,
                  len(offers), ', '.join(names) or 'none', verdict)

    def turks_offer(self, deal, kind, ids, ctx, cur):
        """A Turks deal's advice (advice.turks_deal) as dict(deal=..., need=, gem=) or None; logged."""
        g = self.core.lv.g
        dm = g.ptr(deal, kind, 'dealMaker')
        dmc = (g.learn(dm) or 'CatacombsDealMaker') if dm else None
        # what one deal costs: CatacombsDealMaker.price, the gem count when `gem` is set (SetPrice writes price = 3
        # in gem mode; MakeDeal checks AskedGemCount() >= price). offerAmount is not the cost: it reads 1 while each
        # deal took 3 (2026-12-11: 12 -> 9 -> 6 -> 3 Fire Rate gems, the advice still asking at 1 held). The Turks
        # give their own offerAmount (3) of offerGemID per deal.
        gem_mode = bool(g.num(dm, dmc, 'gem', 'b')) if dm else False
        price = g.num(dm, dmc, 'price') if dm else None
        need = int(price) if gem_mode and price else ((g.num(dm, dmc, 'offerAmount') or 1) if dm else 1)
        receive = int(g.num(deal, kind, 'offerAmount') or AD.TURKS_GEMS)
        if dm and not gem_mode:
            log_once('turks: the deal maker is not in gem mode (price %s): its cost is read as %d gems' % (price, need))
        gem_idx = g.num(dm, dmc, 'gemID') if dm else None
        gem = GEM_BY_INDEX[gem_idx] if gem_idx is not None and 0 <= gem_idx < len(GEM_BY_INDEX) else None
        offers, displays = [], {}
        for disp in self.core.obj_array(g.ptr(deal, kind, 'itemDisplays')):
            cfg = g.ptr(disp, g.learn(disp) or 'DiegeticItemDisplay', 'itemConfig') if disp else 0
            if not cfg:
                continue
            iid = item_id(g, cfg)
            if iid in self.core.cat.items:
                offers.append(iid)
                displays.setdefault(iid, disp)           # where the offer stands: the ring goes on it
        # no loop: a gem you received in this shop visit is never given back for a trade (the advice would take the
        # same two gems back and forth). The baseline is the gems held when the visit began.
        now = Counter(self.core.gem_ids(ids))
        base = getattr(self, '_turks_base', None)
        if base is None or base[0] != cur:
            base = self._turks_base = (cur, now)
        received = {gm for gm in now if now[gm] > base[1][gm]}
        self._turks_received = received
        info = dict(deal=None, need=need, gem=gem, receive=receive, disp=None)
        if gem in received:
            log.debug('turks: %s was received in this shop visit; not offered back', gem)
            return info
        found = AD.turks_deal(self.core.cat, ids, ctx, offers, gem, need, receive)
        self.log_turks(gem, need, gem_idx, offers, ids, found)
        if found:
            info.update(deal=found, disp=displays.get(found['pick']['id']))
        return info

    def turks_reroll(self, turks, ids, ctx):
        """advice.turks_reroll for the Turks deals in front of you (memoized on the build, the deals and the dice);
        each new answer is logged ('turks: reroll ...')."""
        dice = int(self.core.state.get('rerolls') or 0)
        if not turks or dice <= 0:
            return None
        deals = [dict(gem=t['gem'], need=t['need'], receive=t['receive'],
                      value=t['deal']['pick']['value'] if t['deal'] and t['deal']['ok'] else 0.0)
                 for t in turks if t.get('gem')]
        if not deals:
            return None
        received = frozenset(getattr(self, '_turks_received', ()) or ())
        key = (self.core.plans.build_key(ids, ctx), tuple(tuple(sorted(d.items())) for d in deals), dice, received)

        def compute():
            r = AD.turks_reroll(self.core.cat, ids, ctx, deals, dice, received)
            log.info('turks: %s (deals now %.1f, a reroll expects %.1f; %d dice, keep %d)%s',
                     'reroll' if r['reroll'] else 'no reroll', r['now'], r['expect'], dice, r['keep'],
                     ': ' + r['why'] if r['why'] else '')
            return r
        return self.core.plans.memo('turks_reroll', key, compute)

    def turks_line(self, best, w, h):
        """The Turks line: the best offer you can take (green) or 'Turks: skip' (red), at a fixed spot."""
        found = best['deal']
        iid = found['pick']['id']
        k = scale(h)
        rings = []
        if found['ok'] and best.get('disp'):                # a ring on the offer to take, where it stands on screen
            try:
                p = self.core.obj_screen(best['disp'], w, h)
            except Exception:
                log_once('turks: offer display')
                p = None
            if p:                                           # on the offer itself: the Turks counter sits lower than a shelf
                rings = self.rune_pick_ring((p[0] + TURKS_RING_DX * w, p[1] + TURKS_RING_DY * h), '', k, SHELF_RING)
        if found['ok']:
            return rings + [('plaque', w / 2, h * PLAQUE_SECOND,
                     [('Turks: take %s' % C.title(self.core.cat.name(iid)), ST.pick(), int(20 * k), True),
                      (found['pick'].get('short') or '', P_PARCH, int(13 * k), True)])]
        return [('plaque', w / 2, h * PLAQUE_SECOND, [('Turks: skip', P_RED, int(15 * k), True)])]

    def turks_reroll_line(self, best, reroll, w, h):
        """'Turks: reroll' (a die for a better trade), with what to do once the dice are spent: the deal now or a
        skip."""
        k = scale(h)
        found = best['deal'] if best else None
        alt = ('Else: take %s' % C.title(self.core.cat.name(found['pick']['id'])) if found and found['ok']
               else 'Else: skip')
        return [('plaque', w / 2, h * PLAQUE_SECOND,
                 [('Turks: ↻ reroll', ST.pick(), int(20 * k), True),
                  (reroll['why'], P_PARCH, int(13 * k), True),
                  (alt, P_DIM, int(12 * k), True)])]

    def banwall_shapes(self, cur, ids, ctx, w, h):
        """Ban/favor advice above each uncovered page: favor the best rune for the next floor, ban the weakest."""
        g = self.core.lv.g
        pk = g.ptr(cur, 'CatacombsInteractionManager_BanWall', 'pickers')
        if not pk:
            return []
        found = []
        for p in self.core.obj_array(pk):
            if not p:
                continue
            pc = g.learn(p)
            cfg = g.ptr(p, pc, 'currentConfig') if pc else 0
            if cfg:
                iid = item_id(g, cfg)
                if iid:
                    found.append((p, iid))
        if not found:
            return []
        _, banned, favored = self.core.save.rune_pool_state()
        done = set(banned) | set(favored)                # already banned / favored: nothing more to say about them
        # the plan (Encounter) is made ONCE per visit (this wall, its pages incl. acted-on ones) and kept
        pool = [i for _, i in found if i not in done]
        plan = self.core.plans.encounter('rune wall').get((cur, tuple(i for _, i in found)),
                                               lambda: self.banwall_verdict(ids, ctx, pool))
        found = [(p, i) for p, i in found if i not in done]      # acted on: no chip any more
        verdict = {i: plan[i] for _, i in found if i in plan}
        return self.banwall_marks(found, verdict, 'ban' not in (v[0] for v in plan.values()), w, h)

    def banwall_marks(self, found, verdict, can_ban, w, h):
        """Every uncovered page gets one compact chip above it (green '✔ Favor', red '✖ Ban', dim 'Leave':
        RUNE_ACTION) with its few words of why just above the chip, clear of the page's printed name, WALL_CHIP_DY
        above the page. The room plaque on the far left (esp.room_plaque) holds the to-do: 'Rune wall', then
        '✔ Favor 3' / '✖ Ban 1', the pages still to act on, counting down as you act (raised 2026-12-11: with no plaque
        of its own the room plaque said '✔ Done' on entering a wall full of chips); '✔ Done' when nothing is left.
        found: [(page object, rune id)]; verdict: {rune id: (action, rune name, why)} from banwall_verdict."""
        k = scale(h)
        acts = [v[0] for v in verdict.values()]
        size = max(8, int(WALL_LINE_SIZE * k))
        if 'favor' not in acts and 'ban' not in acts:
            return [('plaque', w / 2, h * PLAQUE_TOP, [('✔ Done', P_GREEN, size, True)])]
        todo = [('Rune wall', P_GOLD, size, True)]
        todo += [('%s %d' % (RUNE_ACTION[a][0], acts.count(a)), P_GREEN if a == 'favor' else P_RED, size, True)
                 for a in ('favor', 'ban') if a in acts]
        out = [('plaque', w / 2, h * PLAQUE_TOP, todo)]
        for p, iid in found:                             # one chip above each page in the world, its why on top
            if iid in verdict:
                text, col, csize = RUNE_ACTION[verdict[iid][0]]
                why = verdict[iid][2] if len(verdict[iid]) > 2 else ''
                out += self.core.obj_chip(p, text, col, max(8, int(csize * k * 0.8)), why, w, h, dy=WALL_CHIP_DY)
        return out

    def banwall_verdict(self, ids, ctx, pool):
        """The whole plan for a wall visit, {rune id: (action, name, why)} for EVERY page, decided up front from
        advice.wall_marks: 'ban' every rune that does not help Holy (the game has no ban limit), 'favor' one that
        adds +10% or more to your holy damage, 'leave' the rest. Logged with the numbers behind it."""
        if not pool:
            return {}
        marks = AD.wall_marks(self.core.cat, ids, ctx, pool)
        verdict = {i: (m['mark'], m['row']['name'], m['row'].get('short') or '') for i, m in marks.items()}
        log.debug('rune wall plan: %s', '; '.join('%s %s (+%.2f holy/s, %s)' % (
            m['mark'], m['row']['name'], m['row']['value'], m['row'].get('why', '')) for m in marks.values()))
        names = {m['row']['name']: m['mark'] for m in marks.values()}
        for i, m in marks.items():
            if m['mark'] != 'leave':
                self.core.log_decision(m['mark'], (i, 'wall', (ctx or {}).get('stage')), id=i, name=m['row']['name'],
                                  value=m['row']['value'], mark=m['mark'], why=m['row'].get('why', ''),
                                  verdict=names)
        return verdict
