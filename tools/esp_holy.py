"""The holy cooldown cue in the middle of the screen: two holy hammers beside the player over the second half of the
holy cooldown. The game's own cooldown readout sits in the bottom right corner, out of the way. (A Holy Bash strip on
the floor was tried and dropped: the game already shows the bash's reach.)

The cooldown is read from the game (esp_scene.Scene.read_holy: Player.holyCooldownT, holyCharges, autoHoly), never
guessed; its full length is the countdown's value right after a cast. Every holy rune shares it, so the hammers serve
every holy build. (Swaying wisps came first, then fists; the hammers read as holy.)"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from esp_log import log  # noqa: E402
from esp_style import scale  # noqa: E402

# --- tuning (real seconds, metres in the game world, px at 1080p) ---------------------------------------------------
SHOW_SHARE = 0.5                    # the hammers show over the last this share of the holy cooldown
FLARE = 0.45                        # after a cast the hammers swing up white, this long (real seconds)
HAMMER_SIDE = 0.9                   # the hammers stand this far left and right of the player's centre
HAMMER_LIFT = 0.35                  # their base, this high above the floor
HAMMER_H = (30, 48)                 # a hammer's height in px: just appearing, at the cast
HAMMER_RISE = 10                    # px they rise as the cast nears
HAMMER_SWING = 28                   # px the cast's swing lifts them
READY_AT = 0.9                      # from this share of the ramp (and while a charge waits) the hammers turn holy blue
                                    # with a lightning bolt; earlier they are see-through (panel_art.HAMMER_OPACITY)

class HolyCue:
    """The cue's state: the last cooldown read (to see a cast: a charge spent or the countdown jumping back up) and
    when the last cast was seen (the flare). Reaches the rest through self.core."""

    def __init__(self, core):
        self.core = core
        self._last = None                   # the previous read_holy dict
        self._cast_at = None                # wall time of the last cast seen
        self._full = None                   # the cooldown's full length: the largest countdown since the last cast
        self._mode = None                   # what the cue last drew ('near', 'ready', 'flare', 'off'), logged on change

    def leave(self):
        self._last = self._cast_at = self._full = None

    def observe(self, cd, now):
        """Note a cast: the charges went down, or the countdown jumped back up (an auto cast spends the charge the
        frame it arrives, so the overlay may never see the charge)."""
        last, self._last = self._last, cd
        if last and (cd['charges'] < last['charges'] or cd['t'] > last['t'] + 0.5):
            self._cast_at = now
            self._full = cd['t']
            log.debug('holy cue: cast seen (%.2f s left -> %.2f, charges %d -> %d)', last['t'], cd['t'],
                      last['charges'], cd['charges'])

    def shapes(self, fr, ids, ctx, holy, w, h, now=None):
        """The cue for this frame: [] without holy, the cooldown or the player's position. holy: the build has a holy
        effect (holy.describe state 'holy')."""
        cd = fr.get('holy') if fr else None
        if not holy or not cd or not fr.get('player'):
            self._last = None
            return []
        now = time.time() if now is None else now
        self.observe(cd, now)
        self._full = max(self._full or 0.0, cd['t'])
        since = now - self._cast_at if self._cast_at is not None else None
        flare = 1.0 - since / FLARE if since is not None and since < FLARE else None
        lead = SHOW_SHARE * self._full                          # game seconds: the share needs no game speed
        waiting = cd['charges'] > 0 and not cd['auto']          # a charge ready and the holy key not pressed
        ramp = 1.0 if waiting else max(0.0, 1.0 - cd['t'] / lead) if 0 < lead and cd['t'] <= lead else None
        mode = 'flare' if flare is not None else 'ready' if waiting else 'near' if ramp is not None else 'off'
        if mode != self._mode:
            self._mode = mode
            log.debug('holy cue: %s (%.2f game s left, charges %d, auto %s)', mode, cd['t'], cd['charges'], cd['auto'])
        P = self.core.level.projector(fr, w, h)
        if ramp is None and flare is None:
            return []
        return self.hammer_shapes(P, fr['player'], ramp or 0.0, flare, waiting, h, now)

    @staticmethod
    def hammer_shapes(P, player, ramp, flare, waiting, h, now):
        """Two holy hammers, one each side of the player, leaning outward: they rise and grow as the cast nears (ramp
        0..1), see-through steel grey filling in and lighting toward the Holy Gem's pale gold, holy blue with a lightning
        bolt when the cast is ready (READY_AT, or a charge waiting for the holy key: then they bob); at the cast (flare
        1..0) they swing up, white."""
        px, _, pz = player
        k = scale(h)
        if flare is not None:
            tone = 'hot' if flare > 0.4 else 'lit'
            size, lift = HAMMER_H[1], HAMMER_SWING * math.sin(math.pi * (1.0 - flare))
        else:
            tone = ('ready' if waiting or ramp >= READY_AT else 'dim' if ramp < 0.35 else 'mid' if ramp < 0.7
                    else 'lit')
            bob = 0.5 + 0.5 * math.sin(now * 6.0) if waiting else 0.0
            size, lift = HAMMER_H[0] + (HAMMER_H[1] - HAMMER_H[0]) * ramp, HAMMER_RISE * ramp + 4 * bob
        height = max(8, 2 * round(size * k / 2))                     # whole even px: few cached sizes
        out = []
        for side, name in ((-1, 'l'), (1, 'r')):
            foot = P((px + side * HAMMER_SIDE, HAMMER_LIFT, pz))
            if foot is not None:
                out.append(('image', foot[0], foot[1] - lift * k, 'hammer_%s_%s' % (tone, name), height, 's'))
        return out
