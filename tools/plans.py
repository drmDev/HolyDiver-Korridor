"""Advice the player acts on is planned once: Encounter (one encounter's plan) and Planner (the overlay's encounters
and its one-slot caches). Every overlay feature plans through the Planner the overlay core owns (esp.Esp.plans)."""
import time

import holy as H
from esp_log import log


class Encounter:
    """Advice for one encounter (a shop shelf, a rune wall, a gem handover), decided ONCE and kept while the player
    acts on it.

    Why this exists: advice that is recomputed every frame from live game state switches as soon as the player
    follows it, because following it changes that state: buy the starred item and the next one gets the star, favor
    the suggested rune and another one is suggested, hand over the suggested gem and a different gem ranks lowest,
    spend a die and the half-refilled shelf gets its own advice. The rule:
      * `key` names the encounter, never the player's progress on it: the shelf's items INCLUDING bought ones, the
        wall's pages INCLUDING acted-on ones, the shop visit. Never the build, purse or gem counts.
      * `compute` runs once per key, after the key held still for `settle` seconds (a reroll refills the shelf one
        display at a time).
      * progress is read live every frame and only ticks things off the plan; it never re-plans.
    get() returns the plan; while the key is still settling `ready` is False (show nothing yet)."""

    def __init__(self, name, settle=0.0):
        self.name, self.settle = name, settle
        self.key = self.since = self.plan = None
        self.ready = False
        self.said = None                  # (scope, payload) of the advice last shown: see say() and held()
        self.lost = None                  # when the plan was lost (a new key), while held() keeps showing the last advice

    def get(self, key, compute, now=None):
        now = time.time() if now is None else now
        if key != self.key:
            self.key, self.since, self.plan, self.ready = key, now, None, False
        if not self.ready and now - self.since >= self.settle:
            self.plan, self.ready = compute(), True
            log.debug('%s: planned once for this encounter (settled %.1fs)', self.name, now - self.since)
        if self.ready:
            self.lost = None
        return self.plan

    def say(self, scope, payload):
        """Remember the advice shown for `scope` (the encounter's place, e.g. a shop) so held() can repeat it."""
        self.said = (scope, payload)

    def held(self, scope, ttl, now=None):
        """While the plan is being remade (not ready): the payload last said() for this scope, word for word, for `ttl`
        seconds counted from when the plan was lost (not from the latest change); ttl None: no time limit, the advice
        stays until a new plan or another scope. Else None. Never a blank or a fallback in between: that read as
        'nothing to do here'."""
        now = time.time() if now is None else now
        if not self.said or self.said[0] != scope:
            return None
        if self.lost is None:
            self.lost = now
        return self.said[1] if ttl is None or now - self.lost < ttl else None


class Planner:
    """The overlay's plans: one Encounter per kind of encounter ('shop shelf', 'rune wall', 'page seller', 'shop gems',
    'cups'), and one-slot caches (memo) for ratings that change only with the build, purse or offers."""

    def __init__(self):
        self.encounters = {}
        self.slots = {}

    def encounter(self, name, settle=0.0):
        """The Encounter (plan-once advice) for one kind of encounter, created on first use."""
        return self.encounters.setdefault(name, Encounter(name, settle))

    def memo(self, name, key, compute):
        """One-slot cache per name: the catacomb ratings only change when the build, purse or offers change, so they
        are not recomputed every frame."""
        hit = self.slots.get(name)
        if hit is None or hit[0] != key:
            hit = self.slots[name] = (key, compute())
        return hit[1]

    @staticmethod
    def build_key(ids, ctx):
        """What a rating of the build depends on: the items, the runes kept past the boss and everything holy_dps
        reads from ctx (holy.ctx_key: purses, stage, level...)."""
        return (tuple(ids), ctx.get('permanent'), H.ctx_key(ctx))
