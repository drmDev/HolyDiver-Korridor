"""Crowd sampler: how many enemies the holy effects would reach in ordinary level combat, measured from the frames the
overlay already reads, so the Holy calculator can stop judging every option on one target (docs/PLANS.md).

Times are game seconds (esp.game_clock: wall time x the game speed the mod set; from 0.9050, wall seconds before), so
the flow per second compares with the model's damage per game second.

Logging only: it changes no advice. Once a second during level combat (not the boss fight, not Epiphany, not paused)
it counts the living non-boss enemies around the player; the samples are summed per segment and written as one line
`crowd {json}` (area `crowd`) when the segment, stage or state changes. `python tools/run_report.py --crowd` averages
them per stage.

What a sample counts (world units; z grows ahead of the player, x across the lanes):
  ahead15 / ahead30   enemies ahead within 15 (Holy Bash's reach) / 30, every lane
  bash15 / wide15     enemies Holy Bash reaches: ahead within 15 with |dx| < holyBashWidth 1.2 (3.6 with the Bash
                      Gem) + size x SpawnSlotSize 1.25 / 2 (PlayerEffects.SingleHolyBash)
  lane15 / lane30     the same in the player's own lane (|dx| <= LANE_HALF): Bash, the laser line, Holy Bullet pierce
  behind / past30     enemies behind the player (dz <= 0) / further than 30 ahead: where burning enemies stand
                      compares with these (the laser's reach, LASER_LENGTH in holy.py, is assumed 30)
  bound / lanebound   enemies inside the bullet bound (dz -0.75 .. 47.15: what Holy Collapse and bullets can hit,
                      validOpponentsForBullets), every lane / your lane: replaces holy.PAST30 x BOUND_SHARE
  lane_big / lane_rows / lane_cost / lane_kind  what a bullet down your lane pays to reach the lanebound enemies
                      (BulletBehavior.HitUpdate, docs/FORMULAS.md Bullet hits): lane_big = those that are not a
                      plain imp (OpponentConfig.type != 0: each costs a second pierce life), lane_rows = the hits
                      needed (enemies within ROW_DEPTH 0.15 behind the nearest are hit together, for one life),
                      lane_cost = the lives those rows cost (1 per row, +1 when a row holds a larger enemy),
                      lane_kind = those whose type was read (an unread type counts as an imp). lanebound /
                      lane_cost = enemies one pierce life reaches: what holy.py's 1 + pierce assumes is 1.
  near3 / near4 / near5 / near6  enemies within 3.2 / 4 / 5 / 6 of the player (x, z): Cleanse's radius is
                      HolyHammerSize() (3.2 with one Cleanse, 4.8 with two)
  hp / maxhp          mean current and max HP of the enemies ahead within 30 (for an overkill cap later)
  xs / px             where the enemies ahead / the player stand across the track (world x, rounded to 0.5): the
                      lanes show as peaks, so their width can be read off
  bl                  bloodlust stacks (Player.activeBloodlusts, the frame's bl_stacks): mean and share of samples
                      with one or more
  dots                fire and plague on every living non-boss enemy (OpponentHealth.fireStacks / plagueStacks: a
                      list of ticks left per stack): fire_on = enemies burning, fire_stacks = stacks alive,
                      fire_ticks = ticks still to come, fire_dps = the damage per second those stacks deal (each
                      stack ticks every 0.4375 s for the build's damage per tick); plague_* alike (0.875 s). Read
                      only when the sampler is given a list reader. fire_behind / fire_past30 = burning enemies
                      behind you / further than 30 ahead, fire_far = the farthest burning enemy ahead (mean over the
                      samples with one); plague_* alike.
Checked every frame, not once a second:
  die3.2 / die4 / die5  enemies that died within that distance of the player: gone from the frame, or back far away
                      (the game reuses enemy objects). Any death within BloodlustRange() 3.2 starts a bloodlust
                      (OpponentBehavior.Die -> Player.TryStartBloodlust), whatever killed it. An enemy that walks past
                      and despawns also counts: the number is an upper bound.
  priests             per gem type (OpponentBehavior_Priest.itemID: the gem it drops): seen = priests that showed
                      up, killed = priests that vanished while not yet behind the player (a priest walking past and
                      despawning behind you is not counted). With an Eye of Saint X (priestsGive2Gems_*) a kill drops
                      two gems of its type (OpponentBehavior_Priest.DoubleGem): the kills per stage price those items.
  flow                what the build faces and what it deals, for a cap on holy damage at the enemy HP the game
                      sends: arrived = enemies new to the segment (an object reused far away counts again; not on the
                      segment's first frame, those were already there), arrived_hp = their max HP; dealt = the HP
                      enemies lost (every source: gun, holy, stacks), an enemy that vanished ahead counting the HP it
                      had left; killed = enemies that vanished ahead, passed = behind (BEHIND: walked past).
                      Of the enemies that arrived in the segment only: own_dealt = the HP they lost (never more than
                      arrived_hp, unlike dealt, which also counts enemies there before), life = the game seconds
                      from arrival to death summed over those killed, lived = how many: life / lived is how long an
                      enemy lives, a power measure that still reads when you kill everything that arrives (dealt
                      per second then follows the arrivals). An enemy still alive when the segment ends is not counted.
"""
import json
import logging
import math
from collections import Counter, deque

import runlog

log = logging.getLogger('crowd')

PERIOD = 1.0                    # seconds between samples
# game seconds the info panel's 'Live' (recent_rate: damage dealt per second) spans: at least NOW_WINDOW, and the
# caller widens it up to NOW_WINDOW_MAX so it holds more than one holy cast (holy hits come in bursts)
NOW_WINDOW, NOW_WINDOW_MAX = 8.0, 20.0
LANE_HALF = 0.6                 # half of Holy Bash's lane (holyBashWidth 1.2)
RADII = (3.2, 4, 5, 6)                     # near3 = within 3.2: one Cleanse's radius
COUNTS = (('ahead15', 'ahead30', 'lane15', 'lane30', 'bash15', 'wide15') + tuple('near%d' % r for r in RADII)
          + ('behind', 'past30', 'bound', 'lanebound', 'lane_big', 'lane_rows', 'lane_cost', 'lane_kind'))
BOUND = (-0.75, 47.15)          # dz of the bullet bound: OpponentsManager.validOpponentsForBullets holds world z 2.1 ..
                                # bulletBound 50, the player at z 2.85 (Holy Collapse and bullets reach this far)
BASH_WIDTH = 1.2                # PlayerSettings.holyBashWidth; x3 with WiderHolyBash
ROW_DEPTH = 0.15                # BulletBehavior.HitUpdate: a hit takes every enemy this close behind the nearest one
IMP = 0                         # OpponentType.imp: the only kind a bullet passes for one pierce life
SLOT = 1.25                     # R.SpawnSlotSize: track width 7.5 / 6 lanes (the measured lanes are 1.25 apart)
DEATH_RADII = (3.2, 4, 5)       # 3.2: Player.BloodlustRange (baseBloodlustRange)
DOT_TICK = dict(fire=0.4375, plague=0.875)   # OpponentHealth.FireUpdate / PlagueUpdate: seconds per tick
DOTS = tuple('%s_%s' % (d, k) for d in DOT_TICK for k in ('on', 'stacks', 'ticks', 'dps', 'behind', 'past30', 'far'))
FLOW = ('arrived', 'arrived_hp', 'killed', 'passed', 'dealt', 'own_dealt', 'life', 'lived', 'holy_dealt',
        'lightning_dealt', 'fire_dealt', 'plague_dealt', 'typed_kills')
FLOW_ROUND = ('arrived_hp', 'dealt', 'own_dealt', 'life', 'holy_dealt', 'lightning_dealt', 'fire_dealt',
              'plague_dealt')                                                  # floats, written to one decimal
# OpponentBehavior.lastDamageType (DamageType, docs/FORMULAS.md) that count as holy: laser 5, holyHammer 8 (Cleanse),
# holyBash 9 (Bash and Collapse), shadow 17 (the mirror's copies of holy hits). The Holy Bullet hits as a bullet (0).
HOLY_TYPES = frozenset((5, 8, 9, 17))
BASH_TYPE = 9                  # holyBash: Bash, and Collapse (it passes holyBash too: docs/FORMULAS.md)
# the Live DPS groups, in the panel's order: holy, lightning 4, fire 3, plague 10; 'gun' is every other type
# (bullets, scar, echo, focus, bloodbat...)
DAMAGE_GROUPS = (('holy', HOLY_TYPES), ('lightning', frozenset((4,))), ('fire', frozenset((3,))),
                 ('plague', frozenset((10,))))
GROUPS = tuple(g for g, _ in DAMAGE_GROUPS) + ('gun',)
# DamageType (Assembly-CSharp, dump/types.txt) by value: every type's HP lost is written per segment (`types`, from
# 0.9134), so the review sees what Damocles (12), echo, scar and the rest deal beside the groups above
# GAME_DAMAGE_TYPES: the game's own member names by value (selfcheck compares them with the game's after an update: a
# member inserted mid-list would shift every name after it); DAMAGE_TYPES: the names the reports use
GAME_DAMAGE_TYPES = ('bullet', 'melee', 'revenge', 'fire', 'lightning', 'laser', 'bile', 'scar', 'holyHammer', 'holyBash',
                     'plague', 'focus', 'damocles', 'troll', 'echo', 'gold', 'bloodbat', 'shadow')
DAMAGE_TYPES = {i: {'holyHammer': 'Cleanse', 'holyBash': 'Bash/Collapse'}.get(n, n) for i, n in enumerate(GAME_DAMAGE_TYPES)}


def type_name(hit):
    """The DamageType's name (DAMAGE_TYPES), 'type N' for a value the table lacks, 'unread' when no type was read."""
    try:
        return DAMAGE_TYPES.get(int(hit), 'type %s' % hit)
    except (TypeError, ValueError):
        return 'unread'


def group_of(hit):
    """The Live DPS group of a DamageType (DAMAGE_GROUPS; 'gun' for the rest and for an unknown type)."""
    for g, types in DAMAGE_GROUPS:
        if hit in types:
            return g
    return 'gun'


def dots(fr, read, per_tick):
    """{fire_on, fire_stacks, fire_ticks, fire_dps, plague_*} over the frame's living non-boss enemies. read(list
    address) -> [ticks left per stack]; per_tick = {fire, plague}: the build's damage per tick. *_far = the
    farthest burning enemy ahead in this frame (0 with none)."""
    out = dict.fromkeys(DOTS, 0.0)
    pz = (fr.get('player') or (0.0, 0.0, None))[2]
    for e in fr.get('enemies') or ():
        if e.get('boss'):
            continue
        dz = e['pos'][2] - pz if pz is not None and e.get('pos') else None
        for d, addr in zip(DOT_TICK, e.get('dots') or ()):
            ticks = read(addr) if addr else []
            if not ticks:
                continue
            out[d + '_on'] += 1
            if dz is not None:
                out[d + '_behind'] += dz <= 0
                out[d + '_past30'] += dz > 30
                out[d + '_far'] = max(out[d + '_far'], dz)
            out[d + '_stacks'] += len(ticks)
            out[d + '_ticks'] += sum(t for t in ticks if t > 0)
            out[d + '_dps'] += len(ticks) * (per_tick or {}).get(d, 0.0) / DOT_TICK[d]
    return out
RESPAWN_JUMP = 8.0              # an enemy object seen again this much further along z was reused: the old one died
BEHIND = -1.0                   # a priest last seen further behind the player than this walked past, not killed


def count(fr):
    """One sample from a frame: dict of COUNTS plus hp, maxhp (None with nobody ahead) and xs (enemy x positions
    ahead within 30, rounded to 0.5). None without a player position."""
    p = fr.get('player')
    if not p:
        return None
    px, pz = p[0], p[2]
    out = dict.fromkeys(COUNTS, 0)
    hps, maxhps, xs = [], [], []
    lane = []                   # (dz, larger) of the enemies in your lane inside the bullet bound
    for e in fr.get('enemies') or ():
        if e.get('boss') or not e.get('pos'):
            continue
        dx, dz = e['pos'][0] - px, e['pos'][2] - pz
        dist = math.hypot(dx, dz)
        for r in RADII:
            if dist <= r:
                out['near%d' % r] += 1
        if BOUND[0] <= dz <= BOUND[1]:
            out['bound'] += 1
            if abs(dx) <= LANE_HALF:
                out['lanebound'] += 1
                kind = e.get('kind')
                out['lane_kind'] += kind is not None
                lane.append((dz, kind is not None and kind != IMP))
        if dz <= 0:
            out['behind'] += 1
        elif dz > 30:
            out['past30'] += 1
        if 0 < dz <= 30:
            out['ahead30'] += 1
            hps.append(e.get('hp') or 0.0)
            maxhps.append(e.get('maxhp') or e.get('hp') or 0.0)
            xs.append(round(e['pos'][0] * 2) / 2)
            if abs(dx) <= LANE_HALF:
                out['lane30'] += 1
            if dz <= 15:
                out['ahead15'] += 1
                half = (e.get('size') or 1) * SLOT / 2
                if abs(dx) < BASH_WIDTH + half:
                    out['bash15'] += 1
                if abs(dx) < 3 * BASH_WIDTH + half:
                    out['wide15'] += 1
                if abs(dx) <= LANE_HALF:
                    out['lane15'] += 1
    row_z, row_big = None, False
    for dz, big in sorted(lane):
        out['lane_big'] += big
        if row_z is None or dz > row_z + ROW_DEPTH:
            if row_z is not None:
                out['lane_cost'] += 1 + row_big
            row_z, row_big = dz, False
            out['lane_rows'] += 1
        row_big = row_big or big
    if row_z is not None:
        out['lane_cost'] += 1 + row_big
    out['hp'] = sum(hps) / len(hps) if hps else None
    out['maxhp'] = sum(maxhps) / len(maxhps) if maxhps else None
    out['xs'] = xs
    out['px'] = round(px * 2) / 2
    return out


class CrowdSampler:
    """Sums one sample a second per segment; flush() writes the segment's line. `run` is the decision log's run id."""

    def __init__(self):
        self.key = None             # (run, stage, segment) being summed
        self.level = None           # GameSave.currentLevel (catalog.LEVELS), set by the caller, written with each segment
        self.last = 0.0             # time of the last sample
        self.known = {}             # priest ptr -> z when last seen, kept across segments: a priest is seen once
        self.recent = deque()       # (game time, HP enemies lost that frame, by group) over NOW_WINDOW, kept across segments
        self.recent_t0 = None       # first frame watched since clear_recent (a short window is not a rate yet)
        self.reset()

    def reset(self):
        self.seen = {}              # enemy ptr -> (x, z, player x, player z) on the last frame (deaths)
        self.deaths = Counter()     # radius -> deaths within it
        self.pseen = Counter()      # gem id -> priests that showed up
        self.pkilled = Counter()    # gem id -> priests killed
        self.t0 = self.t1 = None    # first and last frame watched (deaths per second)
        self.bl = []                # bloodlust stacks per sample
        self.n = 0
        self.sums = Counter()
        self.peaks = Counter()
        self.hp = []                # (mean hp, mean maxhp) of samples with someone ahead
        self.xs = Counter()
        self.px = Counter()
        self.dots = Counter()       # DOTS summed over the samples (*_far: over the samples with one burning ahead)
        self.far_n = Counter()      # 'fire' / 'plague' -> samples with a burning enemy ahead
        self.flow = Counter()       # FLOW summed over every frame
        self.types = Counter()      # DamageType name -> HP lost to it (type_name)
        self.type_kills = Counter() # DamageType name -> kills it landed
        self.obs = Counter()        # what the typed view cannot show (see _observe), written as 'obs' when any
        self.masked_to = Counter()  # DamageType name -> Bash-typed enemies' hits that another type overwrote
        self.born = {}              # enemy ptr -> game time it arrived in this segment (own_dealt, life)
        self.primed = False         # the segment's first frame was watched (arrivals count from the next)
        self.hits = Counter()       # the hits that reached you (hit): n, lost (HP), pre (HP + armor: the hit before
                                    # armor), armor (summed per hit), passed_hp (remaining HP of the enemies that walked
                                    # past), absorbed (hits armor ate whole cannot be seen: an enemy passing with no drop)
        self.hit_sizes = Counter()  # power-of-two bucket of the hit before armor -> hits (survival.py's prior)
        self.php = None             # your HP last frame (None: not read yet)

    def sample(self, fr, run, stage, segment, now, read=None, per_tick=None, level=None, hp=None, armor=None):
        """Count this frame if PERIOD has passed; a new (run, stage, segment) flushes the old one first. With read
        (a List<int> reader) the enemies' fire and plague stacks are counted too (dots). level: GameSave.currentLevel,
        written with the segment. hp, armor: your HP now and Armor() (the hits that reach you: hit)."""
        key = (run, stage, segment)
        if key != self.key:
            self.flush()
            self.key = key
        if level is not None:
            self.level = level
        self.watch(fr, now)
        self.hit(hp, armor)
        if now - self.last < PERIOD:
            return
        s = count(fr)
        if s is None:
            return
        self.last = now
        self.n += 1
        self.bl.append(fr.get('bl_stacks') or 0)
        for k in COUNTS:
            self.sums[k] += s[k]
            self.peaks[k] = max(self.peaks[k], s[k])
        if s['hp'] is not None:
            self.hp.append((s['hp'], s['maxhp']))
        self.xs.update(s['xs'])
        self.px[s['px']] += 1
        if read is not None:
            d = dots(fr, read, per_tick)
            for k in DOT_TICK:
                self.far_n[k] += d[k + '_far'] > 0
            self.dots.update(d)

    def watch(self, fr, now):
        """Every frame: count the enemies that died near the player since the last frame (DEATH_RADII), and the flow:
        arrivals, HP lost, kills and walk-pasts (see the module doc). HP lost counts as holy (holy_dealt) when the
        enemy's last hit type is holy (HOLY_TYPES); a kill takes the type read from the dead object (fr['dead_hits'],
        typed_kills counts those), else the last type seen on it alive (a one-shot then reads as its default, bullet)."""
        p = fr.get('player')
        if not p:
            return
        cur, born, got, split = {}, {}, 0.0, dict.fromkeys(GROUPS, 0.0)
        dead_hits = fr.get('dead_hits') or {}
        for e in fr.get('enemies') or ():
            if e.get('boss') or not e.get('pos') or e.get('ptr') is None:
                continue
            item = e.get('item')
            hp = e.get('hp') or 0.0
            cur[e['ptr']] = (e['pos'][0], e['pos'][2], p[0], p[2], item, hp, e.get('hit'), e.get('scar'))
            self.obs['scar_read' if e.get('scar') is not None else 'scar_unread'] += 1
            old = self.seen.get(e['ptr'])
            if old is None or abs(e['pos'][2] - old[1]) >= RESPAWN_JUMP:
                if self.primed:
                    self.flow['arrived'] += 1
                    self.flow['arrived_hp'] += e.get('maxhp') or hp
                    born[e['ptr']] = now                  # after the deaths below: a reused object died first
            else:
                lost = max(0.0, old[5] - hp)
                got += lost
                self._deal(split, e.get('hit'), lost)    # the type of the hit that took it (one per frame)
                self.flow['dealt'] += lost
                if e['ptr'] in self.born:
                    self.flow['own_dealt'] += lost
                self._observe(old, e, lost)
            if item:
                last = self.known.get(e['ptr'])
                if last is None or abs(e['pos'][2] - last) >= RESPAWN_JUMP:
                    self.pseen[item] += 1
                self.known[e['ptr']] = e['pos'][2]
        for ptr, (x, z, px, pz, item, hp, hit, _scar) in self.seen.items():
            again = cur.get(ptr)
            if again is not None and abs(again[1] - z) < RESPAWN_JUMP:
                continue                                      # still alive
            dist = math.hypot(x - px, z - pz)
            for r in DEATH_RADII:
                if dist <= r:
                    self.deaths[r] += 1
            arrived = self.born.pop(ptr, None)
            if z - pz > BEHIND:
                self.flow['killed'] += 1
                got += max(0.0, hp)
                self.flow['dealt'] += max(0.0, hp)
                if ptr in dead_hits:                      # the killing hit, read from the dead object
                    hit = dead_hits[ptr]
                    self.flow['typed_kills'] += 1
                self._deal(split, hit, max(0.0, hp))
                self.type_kills[type_name(hit)] += 1
                if arrived is not None:
                    self.flow['own_dealt'] += max(0.0, hp)
                    self.flow['life'] += now - arrived
                    self.flow['lived'] += 1
                if item:
                    self.pkilled[item] += 1
            else:
                self.flow['passed'] += 1
                self.hits['passed_hp'] += max(0.0, hp)
        self.born.update(born)
        self.seen = cur
        self.primed = True
        if len(self.known) > 400:
            self.known = {k: v for k, v in self.known.items() if k in cur}
        self.t0 = now if self.t0 is None else self.t0
        self.t1 = now
        self.recent.append((now, got, split))
        self.recent_t0 = now if self.recent_t0 is None else self.recent_t0
        while self.recent and self.recent[0][0] < now - NOW_WINDOW_MAX:
            self.recent.popleft()

    def hit(self, hp, armor):
        """Every frame: your HP fell since the last frame = a hit reached you (regen only adds; two hits in one frame
        count as one). An enemy deals its remaining HP - Armor() (docs/FORMULAS.md), so the hit before armor is the
        drop + Armor(), bucketed by powers of two (hit_sizes): what survival.HITS models. A hit armor ate whole shows
        no drop and is not counted (passed_hp keeps the HP of what walked past)."""
        if hp is None:
            return
        last, self.php = self.php, hp
        if last is None or hp >= last:
            return
        lost = last - hp
        pre = lost + max(0, armor or 0)
        self.hits['n'] += 1
        self.hits['lost'] += lost
        self.hits['pre'] += pre
        self.hits['armor'] += max(0, armor or 0)
        self.hit_sizes[str(2 ** int(math.log2(max(1.0, pre))))] += 1

    def _observe(self, old, e, lost):
        """Counts the typed view cannot show (the record's 'obs'). A frame where an enemy lost HP with holyBash (9) as its
        last hit: bash_hit (Bash and Collapse). A Bash-typed enemy (9 last frame) that lost HP to another type now:
        bash_masked, bash_masked_hp (that HP may include the Bash hit) and masked_to by type. The scar counter
        (OpponentHealth.scar, read per enemy): scar_points added between frames, scar_procs (the counter fell, a proc
        took it down; a frame with a proc and new points counts as points only). Dead enemies are not read here."""
        hit, prev_hit = e.get('hit'), old[6]
        if lost > 0 and hit == BASH_TYPE:
            self.obs['bash_hit'] += 1
        if lost > 0 and prev_hit == BASH_TYPE and hit != BASH_TYPE:
            self.obs['bash_masked'] += 1
            self.obs['bash_masked_hp'] += lost
            self.masked_to[type_name(hit)] += 1
        sc, prev = e.get('scar'), old[7]
        if sc is not None and prev is not None:
            if sc > prev:
                self.obs['scar_points'] += sc - prev
            elif sc < prev:
                self.obs['scar_procs'] += 1

    def _deal(self, split, hit, amount):
        """Add HP lost to its Live DPS group (group_of), but for the gun to the flow's '<group>_dealt', and to its
        DamageType's total (types)."""
        g = group_of(hit)
        split[g] += amount
        if amount > 0:
            self.types[type_name(hit)] += amount
        if g != 'gun':
            self.flow[g + '_dealt'] += amount

    def recent_rate(self, window=NOW_WINDOW):
        """dict(holy, lightning, fire, plague, gun): damage dealt per game second over the last `window` game seconds
        watched (clamped to NOW_WINDOW..NOW_WINDOW_MAX), split by the type of the hit (DAMAGE_GROUPS; gun = every
        other type), the info panel's 'Live' column. None before a second has
        been watched since clear_recent. Kept across segments, so a gate does not zero it."""
        if not self.recent or self.recent_t0 is None:
            return None
        last = self.recent[-1][0]
        span = min(max(NOW_WINDOW, min(NOW_WINDOW_MAX, window)), last - self.recent_t0)
        if span < 1.0:
            return None
        rows = [split for t, _v, split in self.recent if t > last - span]
        return {g: sum(s[g] for s in rows) / span for g in GROUPS}

    def clear_recent(self):
        """Out of level combat (boss fight, Epiphany, a pause, the catacombs): 'Now' starts over when it resumes."""
        self.recent.clear()
        self.recent_t0 = None

    def flush(self):
        """Write the summed segment (nothing when it has no sample) and start over."""
        if self.n and self.key:
            run, stage, segment = self.key
            rec = dict(run=run, stage=stage, segment=segment, level=self.level, samples=self.n,
                       mean={k: round(self.sums[k] / self.n, 2) for k in COUNTS},
                       peak={k: self.peaks[k] for k in COUNTS},
                       hp=round(sum(h for h, _ in self.hp) / len(self.hp), 1) if self.hp else None,
                       maxhp=round(sum(m for _, m in self.hp) / len(self.hp), 1) if self.hp else None,
                       xs={str(x): n for x, n in sorted(self.xs.items())},
                       px={str(x): n for x, n in sorted(self.px.items())},
                       secs=round((self.t1 or 0) - (self.t0 or 0), 1),
                       deaths={'%g' % r: self.deaths[r] for r in DEATH_RADII},
                       bl=round(sum(self.bl) / len(self.bl), 2) if self.bl else 0.0,
                       bl_on=round(sum(1 for b in self.bl if b > 0) / len(self.bl), 2) if self.bl else 0.0,
                       dots={k: round(self.dots[k] / (max(1, self.far_n[k[:-4]]) if k.endswith('_far') else self.n),
                                      2) for k in DOTS},
                       flow={k: round(self.flow[k], 1) if k in FLOW_ROUND else self.flow[k] for k in FLOW},
                       priests={g: dict(seen=self.pseen[g], killed=self.pkilled[g])
                                for g in sorted(set(self.pseen) | set(self.pkilled))},
                       types={t: round(v, 1) for t, v in sorted(self.types.items())},
                       type_kills=dict(sorted(self.type_kills.items())),
                       hits={k: round(v, 1) for k, v in sorted(self.hits.items())},
                       hit_sizes=dict(sorted(self.hit_sizes.items(), key=lambda kv: int(kv[0]))))
            if self.obs:
                rec['obs'] = dict({k: round(v, 1) for k, v in sorted(self.obs.items())},
                                  masked_to=dict(sorted(self.masked_to.items())))
            log.debug('crowd %s', json.dumps(rec, separators=(',', ':')))
            runlog.write('crowd', rec)
        self.reset()


def summary(records):
    """{stage: dict(samples, segments, mean={count: weighted mean}, peak={count: max}, hp, maxhp, xs=Counter,
    pseen / pkilled = Counter of priests by gem, flow = per second: arrive_rate, supply (arriving max HP),
    kill_rate, pass_rate, dealt; None for older lines; types / type_kills = Counter of HP lost / kills by DamageType
    name over type_secs game seconds, 0 for older lines)} over the records, each segment weighted by its samples."""
    out = {}
    for r in records:
        s = out.setdefault(r.get('stage'), dict(samples=0, segments=0, sums=Counter(), peak=Counter(), hp=[],
                                                xs=Counter(), secs=0.0, deaths=Counter(), bl=0.0, bl_on=0.0,
                                                dots=Counter(), dot_samples=0, flow=Counter(), flow_secs=0.0, has=set(),
                                                pseen=Counter(), pkilled=Counter(), types=Counter(),
                                                type_kills=Counter(), type_secs=0.0, obs=Counter(),
                                                masked_to=Counter()))
        n = r.get('samples') or 0
        s['samples'] += n
        s['segments'] += 1
        for k, v in (r.get('mean') or {}).items():
            s['sums'][k] += v * n
            s['has'].add(k)
        for k, v in (r.get('peak') or {}).items():
            s['peak'][k] = max(s['peak'][k], v)
        if r.get('hp') is not None:
            s['hp'].append((r['hp'], r.get('maxhp') or r['hp'], n))
        s['xs'].update({float(x): c for x, c in (r.get('xs') or {}).items()})
        s['secs'] += r.get('secs') or 0.0
        s['deaths'].update(r.get('deaths') or {})
        s['bl'] += (r.get('bl') or 0.0) * n
        s['bl_on'] += (r.get('bl_on') or 0.0) * n
        if r.get('dots'):
            s['dot_samples'] += n
            for k, v in r['dots'].items():
                s['dots'][k] += v * n
                s['has'].add(k)
        if r.get('flow'):
            s['flow_secs'] += r.get('secs') or 0.0
            s['flow'].update(r['flow'])
        if r.get('types') is not None:               # from 0.9134
            s['types'].update(r['types'])
            s['type_kills'].update(r.get('type_kills') or {})
            s['type_secs'] += r.get('secs') or 0.0
        if r.get('obs'):                             # from 0.9139
            s['obs'].update({k: v for k, v in r['obs'].items() if k != 'masked_to'})
            s['masked_to'].update(r['obs'].get('masked_to') or {})
        for g, c in (r.get('priests') or {}).items():
            s['pseen'][g] += c.get('seen') or 0
            s['pkilled'][g] += c.get('killed') or 0
    for s in out.values():
        n = s['samples'] or 1
        has = s.pop('has')                       # what older lines did not count stays out (None)
        s['mean'] = {k: s['sums'][k] / n if k in has else None for k in COUNTS}
        s['death_rate'] = {k: c / s['secs'] for k, c in s['deaths'].items()} if s['secs'] > 0 else {}
        s['bl'], s['bl_on'] = s['bl'] / n, s['bl_on'] / n
        s['dots'] = ({k: s['dots'][k] / s['dot_samples'] if k in has else None for k in DOTS} if s['dot_samples']
                     else None)
        f, secs = s.pop('flow'), s.pop('flow_secs')
        s['flow'] = dict(arrive_rate=f['arrived'] / secs, supply=f['arrived_hp'] / secs, kill_rate=f['killed'] / secs,
                         pass_rate=f['passed'] / secs, dealt=f['dealt'] / secs) if secs > 0 else None
        w = sum(c for _, _, c in s['hp']) or 1
        s['hp'], s['maxhp'] = (sum(h * c for h, _, c in s['hp']) / w if s['hp'] else None,
                               sum(m * c for _, m, c in s['hp']) / w if s['hp'] else None)
        del s['sums']
    return out
