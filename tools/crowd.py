"""Crowd sampler: how many enemies the holy effects would reach in ordinary level combat, measured from the frames the
overlay already reads, so the Holy calculator can stop judging every option on one target (docs/PLANS.md).

Logging only: it changes no advice. Once a second during level combat (not the boss fight, not Epiphany, not paused)
it counts the living non-boss enemies around the player; the samples are summed per segment and written as one line
`crowd {json}` (area `crowd`) when the segment, stage or state changes. `python tools/run_report.py --crowd` averages
them per stage.

What a sample counts (world units; z grows ahead of the player, x across the lanes):
  ahead15 / ahead30   enemies ahead within 15 (Holy Bash's reach) / 30, every lane
  lane15 / lane30     the same in the player's own lane (|dx| <= LANE_HALF): Bash, the laser line, Holy Bullet pierce
  near4 / near5 / near6  enemies within that distance of the player (x, z): Cleanse's radius is HolyHammerSize() + 3
  hp / maxhp          mean current and max HP of the enemies ahead within 30 (for an overkill cap later)
  xs / px             where the enemies ahead / the player stand across the track (world x, rounded to 0.5): the
                      lanes show as peaks, so their width can be read off
"""
import json
import logging
import math
from collections import Counter

log = logging.getLogger('crowd')

PERIOD = 1.0                    # seconds between samples
LANE_HALF = 0.6                 # half of Holy Bash's lane (holyBashWidth 1.2)
RADII = (4, 5, 6)
COUNTS = ('ahead15', 'ahead30', 'lane15', 'lane30') + tuple('near%d' % r for r in RADII)


def count(fr):
    """One sample from a frame: dict of COUNTS plus hp, maxhp (None with nobody ahead) and xs (enemy x positions
    ahead within 30, rounded to 0.5). None without a player position."""
    p = fr.get('player')
    if not p:
        return None
    px, pz = p[0], p[2]
    out = dict.fromkeys(COUNTS, 0)
    hps, maxhps, xs = [], [], []
    for e in fr.get('enemies') or ():
        if e.get('boss') or not e.get('pos'):
            continue
        dx, dz = e['pos'][0] - px, e['pos'][2] - pz
        dist = math.hypot(dx, dz)
        for r in RADII:
            if dist <= r:
                out['near%d' % r] += 1
        if 0 < dz <= 30:
            out['ahead30'] += 1
            hps.append(e.get('hp') or 0.0)
            maxhps.append(e.get('maxhp') or e.get('hp') or 0.0)
            xs.append(round(e['pos'][0] * 2) / 2)
            if abs(dx) <= LANE_HALF:
                out['lane30'] += 1
            if dz <= 15:
                out['ahead15'] += 1
                if abs(dx) <= LANE_HALF:
                    out['lane15'] += 1
    out['hp'] = sum(hps) / len(hps) if hps else None
    out['maxhp'] = sum(maxhps) / len(maxhps) if maxhps else None
    out['xs'] = xs
    out['px'] = round(px * 2) / 2
    return out


class CrowdSampler:
    """Sums one sample a second per segment; flush() writes the segment's line. `run` is the decision log's run id."""

    def __init__(self):
        self.key = None             # (run, stage, segment) being summed
        self.last = 0.0             # time of the last sample
        self.reset()

    def reset(self):
        self.n = 0
        self.sums = Counter()
        self.peaks = Counter()
        self.hp = []                # (mean hp, mean maxhp) of samples with someone ahead
        self.xs = Counter()
        self.px = Counter()

    def sample(self, fr, run, stage, segment, now):
        """Count this frame if PERIOD has passed; a new (run, stage, segment) flushes the old one first."""
        key = (run, stage, segment)
        if key != self.key:
            self.flush()
            self.key = key
        if now - self.last < PERIOD:
            return
        s = count(fr)
        if s is None:
            return
        self.last = now
        self.n += 1
        for k in COUNTS:
            self.sums[k] += s[k]
            self.peaks[k] = max(self.peaks[k], s[k])
        if s['hp'] is not None:
            self.hp.append((s['hp'], s['maxhp']))
        self.xs.update(s['xs'])
        self.px[s['px']] += 1

    def flush(self):
        """Write the summed segment (nothing when it has no sample) and start over."""
        if self.n and self.key:
            run, stage, segment = self.key
            rec = dict(run=run, stage=stage, segment=segment, samples=self.n,
                       mean={k: round(self.sums[k] / self.n, 2) for k in COUNTS},
                       peak={k: self.peaks[k] for k in COUNTS},
                       hp=round(sum(h for h, _ in self.hp) / len(self.hp), 1) if self.hp else None,
                       maxhp=round(sum(m for _, m in self.hp) / len(self.hp), 1) if self.hp else None,
                       xs={str(x): n for x, n in sorted(self.xs.items())},
                       px={str(x): n for x, n in sorted(self.px.items())})
            log.info('crowd %s', json.dumps(rec, separators=(',', ':')))
        self.reset()


def summary(records):
    """{stage: dict(samples, segments, mean={count: weighted mean}, peak={count: max}, hp, maxhp, xs=Counter)} over
    the records, each segment weighted by its samples."""
    out = {}
    for r in records:
        s = out.setdefault(r.get('stage'), dict(samples=0, segments=0, sums=Counter(), peak=Counter(), hp=[],
                                                xs=Counter()))
        n = r.get('samples') or 0
        s['samples'] += n
        s['segments'] += 1
        for k, v in (r.get('mean') or {}).items():
            s['sums'][k] += v * n
        for k, v in (r.get('peak') or {}).items():
            s['peak'][k] = max(s['peak'][k], v)
        if r.get('hp') is not None:
            s['hp'].append((r['hp'], r.get('maxhp') or r['hp'], n))
        s['xs'].update({float(x): c for x, c in (r.get('xs') or {}).items()})
    for s in out.values():
        n = s['samples'] or 1
        s['mean'] = {k: s['sums'][k] / n for k in COUNTS}
        w = sum(c for _, _, c in s['hp']) or 1
        s['hp'], s['maxhp'] = (sum(h * c for h, _, c in s['hp']) / w if s['hp'] else None,
                               sum(m * c for _, m, c in s['hp']) / w if s['hp'] else None)
        del s['sums']
    return out
