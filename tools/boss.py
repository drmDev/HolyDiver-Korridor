"""The boss fight, recorded (logging only: it changes no advice).

The crowd sampler (crowd.py) and the advice model (holy.py) leave the boss fight out. Run 16 (2026-12-10) died at the
final boss with a Collapse build that cleared the corridors, and nothing in the run file said why. This module watches
each boss fight and writes one 'boss' record to the run file (runlog.py) when it ends, so `run_report --boss` can
show what each kind of damage did to the boss:

  bosses        each boss enemy seen (name, max HP, HP at the start and the end, its phases and HP pool (a boss whose
                HP refills, as Simon and Amaury's did 6 times in 39 s on 2026-12-10, starts a phase at each refill:
                hp_pool = the start HP + every refill), the lanes it stood in (`lanes`: lane_of its x, counted per
                frame, from 0.9145; `slots`: the game's slotID, always 0 for a boss) and its mean x: which lane decides
                Holy Collapse's multiplier (x1 at the walls, x0.25 in the middle, docs/FORMULAS.md). Every boss stands
                still (it throws things down the lanes); the bosses are esp.boss_names (OpponentConfig_Boss_*, the
                stage-6 Sloth too from 0.9145); shields and crosses are other enemies
  by_type       the boss HP lost, split by the boss's OpponentBehavior.lastDamageType in the frame it was lost
                (DamageType, docs/FORMULAS.md: holyBash 9 is Bash and Collapse, holyHammer 8 Cleanse, laser 5, ...):
                {type: {dealt, frames, biggest}}; `biggest` is the largest loss in one frame, so a Collapse hit can be
                told from Bash by its size (4% max HP x DamageMultiplier x the lane's multiplier)
  dealt, holy_dealt, secs   boss HP lost in all, the holy share (crowd.HOLY_TYPES), game seconds fought (wall time x
                the game speed the mod set, paused frames left out)
  player_hp_start, player_hp_min   GameSave.hp at the start and its lowest
  curve         [game s, boss HP share of the current phase, player HP, phase, game speed] about once a game second
  model         the advisor's numbers when the fight began: one target (holy.SINGLE: total, parts, gun) and the corridor
                crowd total, without the boss bonuses (fire rate x3.5, holy cooldown x0.5, faster fire / plague ticks)
  others        the other enemies of the fight, by name (count, killed, reached you, max HP, dealt, the damage types
                that hit them), and the BIG_OTHERS biggest one by one: max HP, when it came, how far ahead and how fast,
                how long it lived, killed or reached you, hit_you / hit_n / hit_from (HP it took from you, the hits, and
                the distance ahead it first hit from: a lancer's reach, from 0.9168), and `need` = its max HP over the seconds it took to reach you
                (reached_at, from first sight; else at the speed it came), hp_at_reach = its HP when it got within
                REACHED of you (what you had to absorb), ended_at: the damage per second a check like Philip and
                Joan's RollingJoan asks; an enemy that hardly moves (STILL_SPEED: the Cluny Walls) is `stationary`, with
                broke_in = the seconds it took to break instead of need. From 0.9137 each also has own_dealt (HP it
                lost before any Rosary of its life: your build's share), rosary_dealt (in the ROSARY_BURST game
                seconds after one: the revive's blast), own_dps (own_dealt over the seconds it lived before that
                Rosary, or all its life) and short = need - own_dps (what the build lacked, > 0 a failed check). The game pools its enemy objects: a pointer
                seen again after its enemy ended (or under another name, or back near full HP) is a new enemy
                for (2026-12-10: the stage-2 boss rolls a big enemy at you; failing it cost a Rosary). A boss-sized
                enemy outside esp.boss_names (RollingJoan 10,000 HP at stage 2, under the 10,000 stage-1 cut) is here.
  jumps         one-frame boss HP losses over JUMP_SHARE of its max HP ([game s, from, to, name, game s the frame
                spanned, game speed, hit type, game s to the nearest Rosary or None]): the game setting
                the HP (58,631 of 60,000 in one plague frame, 2026-12-10), not damage: left out of dealt and by_type
  taken         your HP lost (GameSave.hp, frame to frame): by source (the nearest enemy within NEAR_Z / NEAR_X of you
                when it fell, 'nothing near' else: a boss attack or a hazard) with the hits and the biggest, and the
                TAKEN_MAX biggest drops one by one [game s, HP lost, HP left, your lane, nearest names]: absorbing a
                shield against taking the tough lane
  lanes         game seconds you spent in each lane (0..5, from your x; crowd.SLOT wide)
  scenery       enemies standing off the track (|x| over SCENERY_X: the Cluny Closing Walls, 1,000,000 HP at x +-7.2
                and +-8.4): not bosses, their damage kept out of dealt
  death_causes  for each Rosary used, your HP drops in the DEATH_WINDOW game seconds before it, with the nearest enemies
                (run 17: Troll_Buff -4,864, then the Rosary), and `alive` = the DEATH_BIG biggest other enemies alive
                then [name, HP, max HP, how far ahead] (from 0.9137: RollingJoan rolling at you)
  rosaries, deaths   the Rosaries held at the start, and the game seconds at which one was used (a death and
                revive): the saved HP never shows it
  outcome       'win' (the game's state 'win', from 0.9153: run 21's Hugh, 43% of a phase left; the boss died or left
                at low HP while the fight was on; or the run's last boss, ENDLESS_BOSSES, fought to a state other than
                defeat), 'defeat' (state defeat, or the run ended), else 'unknown'; end_state is the state that ended
                the fight

The run's last boss (ENDLESS_BOSSES: the stage-6 Sloth) ends the run as the game counts it: damaging it sends you on
into an endless mode ('you cannot leave'), the state back to 'play'. Its fight's close also writes an 'endless' record
(stage, boss names), so run_report keeps what follows out of the stage tables, the spikes and the pool.

A boss frame's HP loss goes to the type of the boss's last hit that frame: several hits in one frame all count as the
last one's type (the crowd's split has the same limit).

The overlay calls sample() on each boss frame it reads (esp.level_shapes); the mod calls watch() with every run state
it polls (build_helper.Mod.log_run_events), before the run file closes, so a defeat that ends the run is still written.
"""
import logging
import time
from collections import Counter, deque

import crowd as CR
import decisions as DEC
import holy as H
import runlog

log = logging.getLogger('boss')

FIGHT_STATES = ('boss', 'pause')        # states a fight goes on through (a pause inside the fight keeps it open)
MAX_DT = 0.5                            # wall seconds: a longer gap between boss frames (unfocused, paused) adds this
CURVE_EVERY = 1.0                       # game seconds between curve points
CURVE_MAX = 600                         # points at most (10 game minutes)
WIN_SHARE = 0.05                        # a boss last seen at or under this share of its max HP died
REFILL_SHARE = 0.05                     # HP rising by more than this share of max HP in one frame: a new phase
BIG_OTHERS = 8                          # the biggest other enemies written one by one
REACHED = 1.0                           # world z within this of the player (or behind): the enemy reached you
ROSARY_ITEM = 'trinket_revive'          # game_writer.ROSARY_ITEM
JUMP_SHARE = 0.2                        # a one-frame boss HP loss over this share of its max HP is a jump, not damage
WIDE = 2.0                        # the look-again box for 'nothing near' drops: NEAR_Z / NEAR_X times this (logging only)
NEAR_Z, NEAR_X = 3.0, 1.5               # an enemy this close (world z either way, x across) when your HP falls:
                                        # its source
TAKEN_MAX = 40                          # the biggest HP drops written one by one
SCENERY_X = 4.0                         # |world x| past the 7.5-wide track (+-3.75): scenery, not a foe (the Cluny
                                        # Closing Walls were seen at x +-4.48 for a frame, 2026-12-10)
STILL_SPEED = 0.5                       # world units per game s: under this an enemy is stationary (the Cluny Walls
                                        # creep at 0.26; RollingJoan, the slowest that comes at you, 1.1)
DEATH_WINDOW = 3.0                      # game seconds of HP drops before a Rosary written as its cause
REUSE_SHARE = 0.5                       # a pooled pointer back with HP up by this share of max HP: a new enemy
ROSARY_BURST = 3.0                      # game seconds after a Rosary whose damage counts as the revive's (its holy
                                        # blast: one Cleanse hit of 88,954 on RollingJoan, stage 5, 2026-12-10)
ENDLESS_BOSSES = ('Sloth',)              # the run's last boss: what follows its fight is the endless mode
DEATH_BIG = 3                           # the biggest enemies still alive written with each Rosary used


def lane_of(x):
    """The lane (0..5, from the left wall) of a world x on the 7.5-wide track."""
    return max(0, min(5, int((x + 3 * CR.SLOT) // CR.SLOT)))


def rosaries(run):
    """Rosaries in the run's items (game_writer.held_rosaries), None without an item list."""
    items = run.get('items')
    if items is None:
        return None
    return sum(1 for i in items if isinstance(i, str) and i.split('-')[0] == ROSARY_ITEM)


class BossFight:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.fight = None

    # ---- the overlay: one boss frame
    def sample(self, fr, run, cat=None, ids=None, ctx=None, speed=1.0, now=None):
        """One frame of the boss fight (run state 'boss'): fr = esp_scene's frame (enemies with boss, hp, maxhp, hit,
        slot, pos)."""
        now = self.clock() if now is None else now
        f = self.fight
        if f is None:
            f = self.fight = self.begin(run, cat, ids, ctx, now)
        dt = min(MAX_DT, max(0.0, now - f['last']))
        f['last'] = now
        f['secs'] += dt * (speed or 1.0)
        hp = run.get('hp')
        if hp:
            f['player_hp_min'] = hp if f['player_hp_min'] is None else min(f['player_hp_min'], hp)
        self.count_rosaries(f, run)
        seen = set()
        player = fr.get('player') or (None, None, None)
        pz = player[2]
        lane = lane_of(player[0]) if player[0] is not None else None
        if lane is not None:
            f['lanes'][lane] += dt * (speed or 1.0)
        self.taken(f, hp, player, lane, fr.get('enemies') or ())
        f['speed'] = speed or 1.0
        f['frame_dt'] = dt * (speed or 1.0)
        for e in fr.get('enemies') or ():
            if e.get('ptr') is None:
                continue
            if e.get('pos') and abs(e['pos'][0]) > SCENERY_X:
                self.scenery(f, e)
                if f['bosses'].pop(e['ptr'], None) is not None:   # seen on the track a frame before: not a boss
                    log.info('boss fight: %s moved off the track, dropped from the bosses', e.get('name'))
                continue
            if not e.get('boss'):
                self.other(f, e, pz)
                continue
            seen.add(e['ptr'])
            b = f['bosses'].get(e['ptr'])
            if b is None:
                b = f['bosses'][e['ptr']] = dict(name=e.get('name') or '?', maxhp=e.get('maxhp') or e['hp'],
                                                 hp_start=e['hp'], hp_end=e['hp'], slots=Counter(), lanes=Counter(),
                                                 xs=0.0, n=0,
                                                 gone=False, phases=1, pool=e['hp'])
                log.info('boss fight: %s seen, %.0f / %.0f HP', b['name'], e['hp'], b['maxhp'])
            b['maxhp'] = max(b['maxhp'], e.get('maxhp') or 0)
            if e['hp'] - b['hp_end'] > REFILL_SHARE * b['maxhp']:     # refilled: the next phase
                b['phases'] += 1
                b['pool'] += e['hp'] - b['hp_end']
                log.info('boss fight: %s phase %d at %.0f game s (%.0f -> %.0f HP)', b['name'], b['phases'],
                         f['secs'], b['hp_end'], e['hp'])
            lost = max(0.0, b['hp_end'] - e['hp'])
            if lost > JUMP_SHARE * b['maxhp']:                         # the game set the HP: not damage
                f['jumps'].append([round(f['secs'], 1), round(b['hp_end']), round(e['hp']), b['name'],
                                   round(f['frame_dt'], 3), f['speed'], e.get('hit')])
                log.info('boss fight: %s HP jumped %.0f -> %.0f at %.0f game s (not counted as damage)', b['name'],
                         b['hp_end'], e['hp'], f['secs'])
                lost = 0.0
            b['hp_end'] = e['hp']
            b['gone'] = False
            if e.get('slot') is not None:
                b['slots'][e['slot']] += 1
            if e.get('pos'):
                b['xs'] += e['pos'][0]
                b['n'] += 1
                b['lanes'][lane_of(e['pos'][0])] += 1
            if lost > 0:
                self.deal(f, e.get('hit'), lost)
                f['split'][CR.group_of(e.get('hit'))] += lost
        dead = fr.get('dead_hits') or {}
        alive = {e['ptr'] for e in fr.get('enemies') or () if e.get('ptr') is not None}
        for ptr, o in f['others'].items():
            if o['end'] is None and ptr not in alive:
                o['end'] = 'killed' if ptr in dead or o['hp'] <= 0 else (
                    'reached you' if o['near'] is not None and o['near'] <= REACHED else 'gone')
                o['ended_at'] = f['secs']
                if ptr in dead and dead[ptr] is not None:
                    self.hit_other(o, dead[ptr], max(0.0, o['hp']), f)
                    f['split'][CR.group_of(dead[ptr])] += max(0.0, o['hp'])
                    o['hp'] = 0.0
        f['recent'].append((f['secs'], f['split']))        # the info panel's Live DPS in the fight (recent_rate)
        f['split'] = dict.fromkeys(CR.GROUPS, 0.0)
        while f['recent'] and f['recent'][0][0] < f['secs'] - CR.NOW_WINDOW_MAX:
            f['recent'].popleft()
        for ptr, b in f['bosses'].items():
            if ptr not in seen and not b['gone']:
                b['gone'] = True                  # dead (esp_scene skips a dead or 0 HP enemy) or despawned
                log.info('boss fight: %s gone at %.0f / %.0f HP', b['name'], b['hp_end'], b['maxhp'])
        if f['secs'] - f['curve_at'] >= CURVE_EVERY and len(f['curve']) < CURVE_MAX:
            f['curve_at'] = f['secs']
            f['curve'].append([round(f['secs'], 1), round(self.share(f), 3), round(hp or 0),
                               max((b['phases'] for b in f['bosses'].values()), default=1), f['speed']])

    def other(self, f, e, pz):
        """A non-boss enemy in a boss frame: first sight, HP lost by type, how close it came."""
        o = f['others'].get(e['ptr'])
        z = e['pos'][2] if e.get('pos') else None
        ahead = z - pz if z is not None and pz is not None else None
        if o is not None and (o['end'] is not None or o['name'] != (e.get('name') or '?')
                              or e['hp'] - o['hp'] > REUSE_SHARE * max(o['maxhp'], 1.0)):
            if o['end'] is None:                          # replaced while we were not looking: it left unseen
                o['end'], o['ended_at'] = 'gone', o['last']
            f['others_done'].append(o)                    # the game reused the object for a new enemy
            o = None
        if o is None:
            o = f['others'][e['ptr']] = dict(name=e.get('name') or '?', maxhp=e.get('maxhp') or e['hp'], hp=e['hp'],
                                             born=f['secs'], last=f['secs'], ahead0=ahead, near=ahead, end=None,
                                             by_type={}, dealt=0.0, reached_at=None, hp_at_reach=None,
                                             ended_at=None, ahead_now=ahead, own=0.0, rosary=0.0, own_until=None,
                                             hit_you=0.0, hit_n=0, hit_from=None)
        lost = max(0.0, o['hp'] - e['hp'])
        o['hp'] = e['hp']
        o['last'] = f['secs']
        o['maxhp'] = max(o['maxhp'], e.get('maxhp') or 0)
        o['ahead_now'] = ahead
        if ahead is not None:
            o['near'] = ahead if o['near'] is None else min(o['near'], ahead)
            if ahead <= REACHED and o['reached_at'] is None:
                o['reached_at'], o['hp_at_reach'] = f['secs'], e['hp']
        if lost > 0:
            self.hit_other(o, e.get('hit'), lost, f)
            f['split'][CR.group_of(e.get('hit'))] += lost

    @staticmethod
    def scenery(f, e):
        """An enemy off the track (SCENERY_X): kept apart, its HP loss not counted as damage."""
        sc = f['scenery'].get(e['ptr'])
        if sc is None:
            sc = f['scenery'][e['ptr']] = dict(name=e.get('name') or '?', maxhp=round(e.get('maxhp') or e['hp']),
                                               hp=e['hp'], x=round(e['pos'][0], 2), seen_at=round(f['secs'], 1),
                                               lost=0.0)
            log.info('boss fight: %s off the track at x %.1f (scenery, not counted)', sc['name'], e['pos'][0])
        sc['lost'] += max(0.0, sc['hp'] - e['hp'])
        sc['hp'] = e['hp']

    def taken(self, f, hp, player, lane, enemies):
        """Your HP fell since the last frame: the drop, by the nearest enemy (its source)."""
        last, f['hp_last'] = f['hp_last'], hp
        if not hp or last is None or hp >= last:
            return
        lost = last - hp
        near, wide = [], []
        if player[2] is not None:
            for e in enemies:
                if not e.get('pos'):
                    continue
                dz, dx = abs(e['pos'][2] - player[2]), abs(e['pos'][0] - player[0])
                if dz <= NEAR_Z and dx <= NEAR_X:
                    near.append((dz + dx, e.get('name') or '?', e.get('ptr'), e['pos'][2] - player[2]))
                elif dz <= WIDE * NEAR_Z and dx <= WIDE * NEAR_X:
                    wide.append((dz + dx, e.get('name') or '?'))
        by_dist = sorted(near, key=lambda t: t[0])
        names = [t[1] for t in by_dist[:2]]
        if by_dist and by_dist[0][2] is not None:       # the nearest enemy in the box is the one that hit you
            self.hit_by(f, by_dist[0][2], lost, by_dist[0][3])
        src = names[0] if names else 'nothing near'
        g = f['taken'].setdefault(src, dict(lost=0.0, hits=0, biggest=0.0, wide=0.0, wide_names=Counter()))
        g['lost'] += lost
        g['hits'] += 1
        g['biggest'] = max(g['biggest'], lost)
        if not names and wide:                  # nothing in the NEAR box, but something in the WIDE one: NEAR may be too tight
            g['wide'] += lost
            g['wide_names'][sorted(wide)[0][1]] += 1
        f['drops'].append([round(f['secs'], 1), round(lost), round(hp), lane, names])

    @staticmethod
    def hit_by(f, ptr, lost, ahead):
        """An other enemy in the NEAR box took HP from you: its hit total, and the distance (ahead: z, + in front)
        it hit you from. Logging only: a lancer hits from further than REACHED (1.0), so 'reached you' counts it by
        this too. The first hit is logged, so the range is in the log."""
        o = f.get('others', {}).get(ptr)
        if o is None:
            return
        if o['hit_n'] == 0:
            o['hit_from'] = ahead
            log.info('boss fight: %s hit you (%.0f HP) from %.1f ahead at %.1f game s (reached = %.1f)', o['name'],
                     lost, ahead, f['secs'], REACHED)
        o['hit_you'] += lost
        o['hit_n'] += 1

    def recent_rate(self, window=CR.NOW_WINDOW):
        """crowd.CrowdSampler.recent_rate for the open fight: damage per game second on the boss and the other
        enemies over the last `window` game seconds (clamped like the crowd's), by group; None without a fight or
        before a second of it."""
        f = self.fight
        if not f or not f['recent']:
            return None
        span = min(max(CR.NOW_WINDOW, min(CR.NOW_WINDOW_MAX, window)), f['secs'])
        if span < 1.0:
            return None
        rows = [s for t, s in f['recent'] if t > f['secs'] - span]
        return {g: sum(s[g] for s in rows) / span for g in CR.GROUPS}

    @staticmethod
    def hit_other(o, hit, lost, f=None):
        """HP an other enemy lost, by type; with the fight, also as your build's (own: before any Rosary of its life)
        or the revive's (rosary: within ROSARY_BURST game s after one)."""
        key = str(hit) if hit is not None else '?'
        o['by_type'][key] = o['by_type'].get(key, 0.0) + lost
        o['dealt'] += lost
        if f is None:
            return
        since = [d for d in f['deaths'] if d >= o['born']]
        if not since:
            o['own'] += lost
        elif f['secs'] - since[-1] <= ROSARY_BURST:
            o['rosary'] += lost
        if since and o['own_until'] is None:
            o['own_until'] = since[0]

    def count_rosaries(self, f, run):
        """A Rosary fewer than last seen: a death and revive at this game second."""
        n = rosaries(run)
        if n is None:
            return
        if f['rosaries'] is None:
            f['rosaries'] = f['rosaries_now'] = n
        elif n < f['rosaries_now']:
            f['deaths'] += [round(f['secs'], 1)] * (f['rosaries_now'] - n)
            hits = [[d[0], d[1], d[4]] for d in f['drops'] if d[0] >= f['secs'] - DEATH_WINDOW]
            alive = sorted((o for o in f['others'].values() if o['end'] is None and o['hp'] > 0),
                           key=lambda o: -o['maxhp'])[:DEATH_BIG]
            f['death_causes'].append(dict(at=round(f['secs'], 1), hits=hits, alive=[
                [o['name'], round(o['hp']), round(o['maxhp']),
                 round(o['ahead_now'], 1) if o['ahead_now'] is not None else None] for o in alive]))
            log.info('boss fight: a Rosary used at %.0f game s (%d left); the last %.0f s: %s; biggest alive: %s',
                     f['secs'], n, DEATH_WINDOW,
                     ', '.join('-%d %s' % (h[1], '+'.join(h[2]) or 'nothing near') for h in hits) or 'no HP drop seen',
                     ', '.join('%s %.0f/%.0f %s ahead' % (o['name'], o['hp'], o['maxhp'],
                                                          '?' if o['ahead_now'] is None else '%.1f' % o['ahead_now'])
                               for o in alive) or 'none')
        f['rosaries_now'] = n

    def begin(self, run, cat, ids, ctx, now):
        f = dict(t0=now, last=now, secs=0.0, curve_at=-CURVE_EVERY, curve=[], bosses={}, by_type={}, dealt=0.0,
                 holy_dealt=0.0, stage=(run.get('stage') or 0) + 1, level=run.get('level'),
                 player_hp_start=round(run.get('hp') or 0), player_hp_min=None, model=None, others={},
                 rosaries=None, rosaries_now=None, deaths=[], recent=deque(), jumps=[], taken={}, drops=[],
                 hp_last=run.get('hp') or None, lanes=Counter(), others_done=[], scenery={}, death_causes=[],
                 speed=1.0, frame_dt=0.0,
                 split=dict.fromkeys(CR.GROUPS, 0.0))
        if cat is not None and ids is not None:
            try:
                one = H.holy_dps(cat, ids, dict(ctx or {}, single=True))
                # the boss model: one target with the boss fight's bonuses (holy cooldown x0.5, gun fire rate x3.5)
                boss = H.holy_dps(cat, ids, dict(ctx or {}, single=True, boss=True))
                many = H.holy_dps(cat, ids, ctx or {})
                f['model'] = dict(single=round(one['total'], 1),
                                  single_parts={k: round(v, 1) for k, v in one['parts'].items() if v},
                                  single_gun=round(one.get('gun') or 0, 1), crowd=round(many['total'], 1),
                                  boss=round(boss['total'], 1),
                                  boss_parts={k: round(v, 1) for k, v in boss['parts'].items() if v},
                                  boss_gun=round(boss.get('gun') or 0, 1))
            except Exception:
                log.warning('boss fight: the model numbers failed', exc_info=True)
        log.info('boss fight: started, stage %d, player HP %s, model one target %s holy/s, boss model %s holy/s',
                 f['stage'], f['player_hp_start'], (f['model'] or {}).get('single', '?'),
                 (f['model'] or {}).get('boss', '?'))
        return f

    @staticmethod
    def deal(f, hit, lost):
        key = str(hit) if hit is not None else '?'
        t = f['by_type'].setdefault(key, dict(dealt=0.0, frames=0, biggest=0.0))
        t['dealt'] += lost
        t['frames'] += 1
        t['biggest'] = max(t['biggest'], lost)
        f['dealt'] += lost
        if hit in CR.HOLY_TYPES:
            f['holy_dealt'] += lost

    @staticmethod
    def share(f):
        """The bosses' HP left as a share of their max HP (all bosses together)."""
        top = sum(b['maxhp'] for b in f['bosses'].values())
        return sum(0.0 if b['gone'] else b['hp_end'] for b in f['bosses'].values()) / top if top else 1.0

    # ---- the mod: every run state polled
    def watch(self, st):
        """End the open fight once the run state leaves the fight (FIGHT_STATES), and write it."""
        if self.fight is None:
            return
        if st.get('in_level') and st.get('started') and st.get('state') in FIGHT_STATES:
            self.count_rosaries(self.fight, st)           # polled even while the overlay is not drawing
            return
        self.count_rosaries(self.fight, st)
        self.close(st)

    def close(self, st):
        f, self.fight = self.fight, None
        rec = self.record(f, st)
        runlog.write('boss', rec)
        if self.ends_the_run(rec):
            runlog.write('endless', stage=rec['stage'], bosses=[b['name'] for b in rec['bosses']])
            log.info('boss fight: %s fought, the run is won; what follows is the endless mode',
                     ', '.join(b['name'] for b in rec['bosses']))
        for o in rec['others']['big']:
            log.info('boss fight: other %s, %.0f HP, came at %.0f s %s ahead, %s after %.1f s, needed %s/s, '
                     'your build dealt %s/s (%.0f before a Rosary, %.0f by the revive)', o['name'], o['maxhp'],
                     o['born'], o['ahead'], o['end'], o['life'], o['need'], o['own_dps'], o['own_dealt'],
                     o['rosary_dealt'])
        for src, t in list(rec['taken']['by_source'].items())[:5]:
            log.info('boss fight: HP lost to %s: %d in %d hits (biggest %d)', src, t['lost'], t['hits'], t['biggest'])
        if rec['deaths']:
            log.info('boss fight: Rosaries used at %s game s', ', '.join('%.0f' % d for d in rec['deaths']))
        log.info('boss fight: %s after %.0f game s, %s; boss HP lost %.0f (%.0f/s, holy %.0f%%), player HP %s -> %s',
                 rec['outcome'], rec['secs'], ', '.join('%s %.0f -> %.0f of %.0f in %d phase(s), pool %.0f' % (
                     b['name'], b['hp_start'], b['hp_end'], b['maxhp'], b['phases'], b['hp_pool'])
                     for b in rec['bosses']) or 'no boss read',
                 rec['dealt'], rec['dps'], 100.0 * rec['holy_dealt'] / rec['dealt'] if rec['dealt'] else 0.0,
                 rec['player_hp_start'], rec['player_hp_min'])
        return rec

    @staticmethod
    def ends_the_run(rec):
        """True for the fight of the run's last boss (ENDLESS_BOSSES) that did not end in a defeat."""
        return rec['outcome'] == 'win' and any(b['name'] in ENDLESS_BOSSES for b in rec['bosses'])

    def record(self, f, st):
        state = st.get('state') if st.get('in_level') else 'left the level'
        low = self.share(f) <= WIN_SHARE
        gone = bool(f['bosses']) and all(b['gone'] for b in f['bosses'].values())
        last = any(b['name'] in ENDLESS_BOSSES for b in f['bosses'].values())
        if state == 'win' or (last and st.get('started') and state not in ('defeat', 'left the level')):
            outcome = 'win'
        elif f['bosses'] and (low or gone) and state != 'defeat':
            outcome = 'win'
        elif state == 'defeat' or not st.get('started'):
            outcome = 'defeat'
        else:
            outcome = 'unknown'
        bosses = [dict(name=b['name'], maxhp=round(b['maxhp']), hp_start=round(b['hp_start']),
                       hp_end=0 if b['gone'] and b['hp_end'] <= WIN_SHARE * b['maxhp'] else round(b['hp_end']),
                       gone=b['gone'], phases=b['phases'], hp_pool=round(b['pool']),
                       slots={str(k): v for k, v in b['slots'].most_common()},
                       lanes={str(k): v for k, v in b['lanes'].most_common()},
                       x=round(b['xs'] / b['n'], 2) if b['n'] else None) for b in f['bosses'].values()]
        secs = f['secs']
        return dict(run=DEC.current_run(), stage=f['stage'], level=f['level'], outcome=outcome, end_state=state,
                    secs=round(secs, 1), wall_secs=round(f['last'] - f['t0'], 1), bosses=bosses,
                    dealt=round(f['dealt'], 1), holy_dealt=round(f['holy_dealt'], 1),
                    dps=round(f['dealt'] / secs, 1) if secs > 0 else 0.0,
                    by_type={k: dict(dealt=round(v['dealt'], 1), frames=v['frames'], biggest=round(v['biggest'], 1))
                             for k, v in sorted(f['by_type'].items(), key=lambda kv: -kv[1]['dealt'])},
                    player_hp_start=f['player_hp_start'],
                    player_hp_min=round(f['player_hp_min']) if f['player_hp_min'] is not None else None,
                    curve=f['curve'], model=f['model'], others=self.others_record(f),
                    rosaries=f['rosaries'], deaths=f['deaths'], death_causes=f['death_causes'],
                    jumps=[j + [min((round(abs(j[0] - d), 1) for d in f['deaths']), default=None)]
                           for j in f['jumps']],
                    scenery=[dict(sc, hp=round(sc['hp']), lost=round(sc['lost'])) for sc in f['scenery'].values()],
                    taken=dict(by_source={k: dict(lost=round(v['lost']), hits=v['hits'], biggest=round(v['biggest']),
                                                  wide=round(v['wide']), wide_names=dict(v['wide_names'].most_common(3)))
                                          for k, v in sorted(f['taken'].items(), key=lambda kv: -kv[1]['lost'])},
                               biggest=sorted(sorted(f['drops'], key=lambda d: -d[1])[:TAKEN_MAX])),
                    lanes={str(k): round(v, 1) for k, v in sorted(f['lanes'].items())})

    @staticmethod
    def others_record(f):
        """dict(by_name, big): the other enemies of the fight grouped by name, and the BIG_OTHERS biggest one by one
        with the damage per second they asked for (need: max HP / the seconds from first sight to reaching you, at
        the speed it came; None when it never came closer)."""
        groups = {}
        everyone = f['others_done'] + list(f['others'].values())
        for o in everyone:
            g = groups.setdefault(o['name'], dict(n=0, killed=0, reached=0, maxhp=0.0, dealt=0.0, by_type={}))
            g['n'] += 1
            g['killed'] += o['end'] == 'killed'
            g['reached'] += o['end'] == 'reached you' or o.get('reached_at') is not None or o.get('hit_n', 0) > 0
            g['maxhp'] = max(g['maxhp'], o['maxhp'])
            g['dealt'] += o['dealt']
            for k, v in o['by_type'].items():
                g['by_type'][k] = g['by_type'].get(k, 0.0) + v
        by_name = {k: dict(g, maxhp=round(g['maxhp']), dealt=round(g['dealt'], 1),
                           by_type={t: round(v, 1) for t, v in sorted(g['by_type'].items(), key=lambda kv: -kv[1])})
                   for k, g in sorted(groups.items(), key=lambda kv: -kv[1]['maxhp'])}
        big = []
        for o in sorted(everyone, key=lambda o: -o['maxhp'])[:BIG_OTHERS]:
            o.setdefault('own', o['dealt'])               # an enemy made without the fight's tracking (tests)
            o.setdefault('rosary', 0.0)
            o.setdefault('own_until', None)
            life = max(0.0, o['last'] - o['born'])
            own_secs = (o['own_until'] if o['own_until'] is not None else o['last']) - o['born']
            own_dps = o['own'] / own_secs if own_secs > 0 else None
            close = (o['ahead0'] or 0) - (o['near'] if o['near'] is not None else 0)
            speed = close / life if life > 0 and close > 0 else None
            still = o['reached_at'] is None and (speed is None or speed < STILL_SPEED)
            if o['reached_at'] is not None:
                window = o['reached_at'] - o['born']                   # how long it really took
            elif still:
                window = None                                          # it never came: no time limit to read
            else:
                window = (o['ahead0'] - REACHED) / speed if speed and o['ahead0'] is not None else None
            big.append(dict(name=o['name'], maxhp=round(o['maxhp']), born=round(o['born'], 1),
                            ahead=round(o['ahead0'], 1) if o['ahead0'] is not None else None,
                            speed=round(speed, 2) if speed else None, life=round(life, 1),
                            end=o['end'] or 'alive at the end', dealt=round(o['dealt'], 1),
                            need=round(o['maxhp'] / window) if window and window > 0 else None,
                            reached_at=round(o['reached_at'], 1) if o['reached_at'] is not None else None,
                            hp_at_reach=round(o['hp_at_reach']) if o['hp_at_reach'] is not None else None,
                            ended_at=round(o['ended_at'], 1) if o['ended_at'] is not None else None,
                            hit_you=round(o.get('hit_you', 0.0)), hit_n=o.get('hit_n', 0),
                            hit_from=round(o['hit_from'], 1) if o.get('hit_from') is not None else None,
                            stationary=still, own_dealt=round(o['own'], 1), rosary_dealt=round(o['rosary'], 1),
                            own_dps=round(own_dps) if own_dps is not None else None,
                            broke_in=round(o['ended_at'] - o['born'], 1) if still and o['end'] == 'killed'
                            and o['ended_at'] is not None else None,
                            by_type={t: round(v, 1) for t, v in sorted(o['by_type'].items(), key=lambda kv: -kv[1])}))
        for o in big:
            o['short'] = (o['need'] - o['own_dps'] if o['need'] is not None and o['own_dps'] is not None
                          else None)
        return dict(by_name=by_name, big=big)
