"""KORRIDOR in-game overlay (read-only).

Level: danger marks on enemies that can one-shot you or cost most of your HP, floor hazards, the player's HP ring, the gate check mark and the rune gate reroll plaque.
No boss advice.
Catacombs: shop advice (what to buy, which gem to give), ban wall advice, secret objects.
Everything is a list of shape tuples drawn by overlay.Overlay.draw (the shape kinds are listed in overlay.py).
"""
import os
import sys
import time
import tkinter as tk
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holy as H  # noqa: E402
import advice as AD  # noqa: E402
import catalog as C  # noqa: E402
import crowd as CR  # noqa: E402
import decisions as DEC  # noqa: E402
import live as L  # noqa: E402
import overlay as O  # noqa: E402
import unitynative as U  # noqa: E402
# The shared constants and helpers live in esp_common: every public name stays reachable as esp.NAME (the tests
# and build_helper read them there). The private ones the core uses are named.
from esp_common import *  # noqa: F401,F403,E402
from esp_scene import Scene  # noqa: E402
from esp_level import LevelMixin  # noqa: E402
from esp_panel import PanelMixin  # noqa: E402
from esp_shop import ShopMixin  # noqa: E402
from esp_secrets import SecretsMixin  # noqa: E402


# ------------------------------------------------------------------------------------------------ overlay
class Esp(LevelMixin, PanelMixin, ShopMixin, SecretsMixin):
    show_treasure = False              # X: rings around the treasure of the current catacomb room (off in every new room)

    def __init__(self, root, cat=None, live=None):
        self.root = root
        self.cat = cat or C.Catalog()
        self.ov = O.Overlay(root)
        self.lv = live or L.Live()          # shared with the mod (build_helper.Mod)
        self.scene = None
        self.enabled = True
        self.state = {}
        self.boss_names = {n for n, hp in self.cat.enemies.items() if hp and hp[0] >= 10000} | {'Bernard Cross'}
        self.crowd = CR.CrowdSampler()      # crowd.py: enemies around the player, logged per segment
        self.gate_reroll = None              # advice.gate_reroll for the rune gate ahead (reroll_advice)
        self.secrets = []              # [(label, color, obj)] found by a background heap scan
        self.treasures = []            # [obj] CatacombsTreasureSpot objects of the same heap scan (counted; ringed only on X)
        self.secret_scan = None        # thread
        self.secret_scene = None
        self.opts = dict(DEFAULT_OPTS)  # feature switches (build_helper.Mod fills them from config/overlay.json)
        self.key_down = False          # in-game hotkey (V or F7) shows / hides the overlay
        self.treasure_key_down = False # X (TREASURE_VKS) toggles show_treasure
        self.tick()

    def opt(self, name):
        return self.opts.get(name, DEFAULT_OPTS.get(name, True))

    def gem_ids(self, ids):
        """The gems among the item ids (one entry per gem held)."""
        return [i for i in ids if C.item_kind(self.cat, i) == 'gem']

    def mod(self):
        """What the mod reports for the overlay (build_helper.GameWriter.overlay_info), or None without the mod."""
        info = getattr(self, 'mod_info', None)
        return info() if callable(info) else None

    def encounter(self, name, settle=0.0):
        """The Encounter (plan-once advice) for one kind of encounter, created on first use."""
        return self.__dict__.setdefault('_encounters', {}).setdefault(name, Encounter(name, settle))

    def memo(self, name, key, compute):
        """One-slot cache per name: the catacomb ratings only change when the build, purse or offers change, so they
        are not recomputed every frame."""
        slot = self.__dict__.setdefault('_memo', {})
        hit = slot.get(name)
        if hit is None or hit[0] != key:
            hit = slot[name] = (key, compute())
        return hit[1]

    @staticmethod
    def build_key(ids, ctx):
        return (tuple(ids), ctx.get('gold'), ctx.get('marks'), ctx.get('stage'), ctx.get('permanent'))

    def decision_context(self, ids, ctx):
        """What a decision was made in, for the decision log (decisions.record fields): stage (as the run lines show
        it, from 1), gold, marks, dice, the panel's heading ('Holy' / 'No Holy'), holy damage per second and its breakdown (holy_parts,
        holy_cooldown, holy_uptime), and what the build holds (runes and trinkets
        by name, 40 at most; the gems only as a count: there are dozens)."""
        perm = ctx.get('permanent') or ()
        held = Counter()
        for i in ids:
            if C.item_kind(self.cat, i) in ('rune', 'trinket'):
                held[C.title(self.cat.name(i)) + (' (permanent)' if i in perm else '')] += 1
        d = H.describe(self.cat, ids, ctx)
        dps = H.holy_dps(self.cat, ids, ctx)
        return dict(stage=(ctx.get('stage') or 0) + 1, gold=ctx.get('gold'), marks=ctx.get('marks'),
                    rerolls=(getattr(self, 'state', None) or {}).get('rerolls'), build=d['name'],
                    holy_dps=round(d['total'], 2), holy_parts={k: round(v, 2) for k, v in dps['parts'].items()},
                    holy_cooldown=round(dps['cooldown'], 2), holy_uptime=round(dps['uptime'], 3),
                    owned=['%s x%d' % (n, c) if c > 1 else n for n, c in held.most_common(40)],
                    gems=len(self.gem_ids(ids)))

    def log_decision(self, kind, key, **fields):
        """decisions.record with the context of this frame. Never raises: a failure is logged once, and a context that
        cannot be built leaves the record without it."""
        try:
            try:
                base = self.decision_context(getattr(self, '_dec_ids', []), getattr(self, '_dec_ctx', {}))
            except Exception:
                log_once('decision log: context')
                base = {}
            return DEC.record(kind, key, **dict(base, **fields))
        except Exception:
            log_once('decision log: ' + kind)
            return None

    def poll_hotkey(self):
        import ctypes
        down = any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in HOTKEY_VKS)
        if down and not self.key_down and O.game_is_foreground():
            self.enabled = not self.enabled
            log.info('overlay %s (V or F7)', 'shown' if self.enabled else 'hidden')
        self.key_down = down
        down = any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in TREASURE_VKS)
        if down and not self.treasure_key_down and O.game_is_foreground():
            self.show_treasure = not self.show_treasure
            log.info('treasure rings %s (X)', 'on' if self.show_treasure else 'off')
        self.treasure_key_down = down

    def tick(self):
        started = time.time()
        try:
            self.poll_hotkey()
        except Exception:
            log_once('overlay hotkey (V / F7)')
        try:
            self.frame_once()
        except Exception as ex:  # game restarting etc.
            log_once('overlay frame')
            try:                 # keep the reason: the text on screen is easy to miss
                import traceback
                tb = traceback.format_exc()
                if tb != getattr(self, '_last_tb', None):
                    self._last_tb = tb
                    with open(os.path.join(C.ROOT, 'logs', 'overlay_errors.txt'), 'a', encoding='utf-8') as f:
                        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + tb + '\n')
            except OSError:
                log_once('writing logs/overlay_errors.txt')
            self.scene = None
            if not self.lv.alive():          # the game went away: everyone reattaches (a drawing bug keeps it)
                self.lv.reset('overlay frame failed and the game is not running')
            try:
                self.ov.draw([('text', 300, 20, 'overlay: %s' % ex, RED, 10)])
            except Exception:
                log_once('overlay error line')
        self.root.after(max(1, int(TICK_MS - (time.time() - started) * 1000)), self.tick)   # steady ~30 fps

    @staticmethod
    def run_context(run):
        """(item ids, ctx) of the run state: the ids normalised, ctx the gold, marks, stage, level and teeth, and the runes
        kept past the boss ('rune_x-permanent'), which outlast the floor."""
        raw = [i for i in run.get('items') or [] if i]
        ctx = dict(gold=run.get('gold', 0), marks=run.get('marks', 0) or 0, stage=run.get('stage', 0) or 0,
                   teeth=run.get('teeth', 0) or 0,
                   level=run.get('level'),                             # the level sets how many enemies arrive
                   hp=run.get('hp') or 0,                              # current HP: the [full HP] bonuses count only at max HP
                   permanent=frozenset(C.norm_id(i) for i in raw if i.endswith('-permanent')))
        return [C.norm_id(i) for i in raw], ctx


    def frame_once(self):
        if not self.enabled:
            self.ov.show(False)
            return
        r = self.ov.follow_game()
        if not r or not O.game_is_foreground():
            self.ov.show(False)
            return
        self.lv.attach()
        if self.scene is None or self.scene.g is not self.lv.g:     # first frame, or the game was reattached
            self.scene = Scene(self.lv, self.boss_names)
        self.state = self.lv.state(max_age=0.25)
        run = self.state
        playing = run.get('in_level') and run.get('started') and run.get('state') in ('play', 'boss', 'pause')
        ids, ctx = self.run_context(run)
        self._dec_ids, self._dec_ctx = ids, ctx                # what the decision log records a decision against
        if run.get('state') == 'pause' and run.get('in_level'):
            self.ov.show(False)                    # the pause menu sits on top of the corridor: keep it clean
            return
        if not playing:
            self.crowd_flush()
            self._level_since = None                 # the next level starts its own clock
            shapes = self.catacombs_shapes(ids, ctx, r[2], r[3])
            shapes += self.speed_shapes(r[2], r[3])           # 'Speed back to x2' after the boss (win screen, rune pick)
            self.ov.show(bool(shapes))
            if shapes:
                self.ov.draw(shapes)
            return
        fr = self.scene.read()
        if not fr:
            self.ov.show(False)
            return
        self.ov.show(True)
        self.scene.stage = ctx['stage']
        vit = self.memo('vitals', self.build_key(ids, ctx), lambda: C.vitals(self.cat, ids, ctx))   # max HP, armor
        try:
            epi_left = self.epiphany_left()
        except Exception:
            log_once('epiphany timer')
            epi_left = 0.0
        self.crowd_sample(fr, run, ctx, epi_left, ids=ids)
        hp_now = run.get('hp') or vit['hp']          # low HP: the pulsing ring and screen edge say it (player_shapes);
        # no boss advice (strikes, spawns, walls, "move here"): the overlay does not read the boss pattern
        gate, gate_rows = self.gate_advice(fr, ids, ctx, run.get('segment') or 0)
        shapes = []
        if self.markers_wanted(epi_left):           # Epiphany: the panel alone, no markers on the game world
            shapes += self.guide_shapes(fr, r[2], r[3], hp_now, vit['armor'], boss_fight=run.get('state') == 'boss',
                                        hp_max=vit['hp'])
            shapes += self.hazard_shapes(fr, r[2], r[3])     # markers first, the advice goes on top
            if self.opt('hitbox') and self.ring_wanted(hp_now, vit['hp']) and self.ring_ready(run):
                shapes += self.player_shapes(fr, hp_now, vit['hp'], r[2], r[3])
            if self.gate_mark_wanted(run, gate):
                shapes += self.gate_shapes(fr, gate, gate_rows, r[2], r[3])
                shapes += self.reroll_shapes(fr, gate, r[2], r[3], gate_rows)
        if self.corridor_panel_wanted():
            try:
                shapes += self.info_panel_shapes(fr, ids, ctx, r[2], r[3])
            except Exception:
                log_once('info panel')
        shapes += self.speed_shapes(r[2], r[3])
        self.ov.draw(shapes)


    def crowd_sample(self, fr, run, ctx, epi_left, now=None, ids=None):
        """The crowd sampler (crowd.py, logging only): level combat only; the boss fight and Epiphany end the
        segment being summed. With the build (ids) it also counts the enemies' fire and plague stacks and what they
        deal per second."""
        try:
            if run.get('state') == 'play' and not epi_left > 0:
                sampler = self.__dict__.setdefault('crowd', CR.CrowdSampler())
                read = per_tick = None
                if ids is not None and getattr(self, 'scene', None) is not None:
                    read = self.scene.g.list_i32
                    per_tick = self.memo('dot per tick', self.build_key(ids, ctx), lambda: self.dot_per_tick(ids))
                sampler.sample(fr, DEC.current_run(), ctx.get('stage'), run.get('segment') or 0,
                               self.game_clock(time.time() if now is None else now), read=read, per_tick=per_tick,
                               level=run.get('level'))
            else:
                self.crowd_flush()
        except Exception:
            log_once('crowd sampler')

    def game_clock(self, now):
        """Game seconds: wall time x the game speed the mod set (x1 without the mod or on a speed error), so the
        crowd's flow per second is per game second, like the model's damage per second (the speed was x1.1 to x2.6
        on average per stage in run 3 of 2026-12-08)."""
        mod = self.mod() or {}
        speed = 1.0 if mod.get('speed_error') else float(mod.get('speed') or 1.0)
        last, clock = self.__dict__.get('_clock', (now, 0.0))
        clock += max(0.0, now - last) * speed
        self._clock = (now, clock)
        return clock

    def dot_per_tick(self, ids):
        """{fire, plague}: the damage one stack deals per tick for this build (Player.FireDamage() / PlagueDamage()
        x DamageMultiplier(), the full-HP bonus left out)."""
        T = C.totals(self.cat, ids)
        dm = 1 + T['damageMultiplier'] / 100.0
        return dict(fire=max(0.0, T['fire']) * dm, plague=max(0.0, T['plague']) * dm)

    def crowd_flush(self):
        try:
            if 'crowd' in self.__dict__:
                self.crowd.flush()
        except Exception:
            log_once('crowd sampler (flush)')

    def catacombs_shapes(self, ids, ctx, w, h):
        """Off the corridor: the rune pick, or a catacomb room (shop, rune wall, treasure rooms...). The info panel
        shows only at the rune pick: a catacomb room shows its own advice and notes ('Treasure') on its top plaque."""
        self._room_cls = None
        self._rune_pick = False
        out = self.catacomb_room_shapes(ids, ctx, w, h)
        if out is None:                              # not in the catacombs (menus, win screen): nothing at all
            return []
        if self.opt('panel') and self._rune_pick:
            try:
                out = out + self.info_panel_shapes(None, ids, ctx, w, h)
            except Exception:
                log_once('info panel (catacombs)')
        return out

    def catacomb_room_shapes(self, ids, ctx, w, h):
        """The room's own advice (the panel has its own fixed place: never decluttered); None outside the catacombs
        and the rune pick."""
        g = self.lv.g
        rc = self.state.get('rune_choice') or {}
        if self.state.get('state') == 'choosePermanentRune':
            why = ('turned off (runepick in config/overlay.json)' if not self.opt('runepick') else
                   'PermanentRuneChoiceManager not found' if not rc else
                   'no runes offered yet' if not rc.get('items') else
                   'a rune was already picked' if rc.get('picked') else
                   'waiting for the runes to appear' if not self.rune_picker_ready(rc) else None)
            self._rune_pick = True
            self.rune_pick_status(why, rc)
            if why:
                return []
            opts = [C.norm_id(i) for i in rc['items'] if i]
            rows = self.memo('rune_pick', (self.build_key(ids, ctx), tuple(opts)), lambda: AD.rank_runes(
                self.cat, ids, ctx, opts))      # it is for the NEXT floor and stays: judged on what persists
            return self.rune_picker_labels(rows, w, h)
        cm = self.lv.singleton('CatacombsManager')
        if not cm:
            self.secrets, self.treasures, self.secret_scene = [], [], None
            return None
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager')
        cls = self._room_cls = g.learn(cur) if cur else None
        out = []
        if self.opt('secrets'):
            out += self.secret_shapes(w, h)
        if cur != getattr(self, '_treasure_room', None):     # a new room: the rings start off again (X is per room)
            if self.show_treasure:
                log.info('treasure rings off: new room')
            self._treasure_room, self.show_treasure = cur, False
        if self.show_treasure and self.opt('treasure'):
            out += self.treasure_rings(w, h)
        if cls == 'CatacombsInteractionManager_Shop' and self.opt('shop'):
            out += self.shop_shapes(cur, ids, ctx, w, h)
        elif cls == 'CatacombsInteractionManager_BanWall' and self.opt('runes'):
            out += self.banwall_shapes(cur, ids, ctx, w, h)
        if not (cls == 'CatacombsInteractionManager_Shop' and self.opt('shop')):   # the shop adds its own notes
            out = self.room_notes(out, self.treasure_note(), w, h)
        return self.declutter(self.room_plaque(out, w, h, treasure=bool(self.treasure_note())))

    @staticmethod
    def room_plaque(out, w, h, treasure=False):
        """A catacomb room's plaques (the top one: shelf, wall, notes; the second: gems, Turks) as ONE compact plaque
        on the far left (ROOM_LEFT, ROOM_TOP), lines in order, set small (ROOM_BIG for what to do, ROOM_SMALL for
        the rest), with the hide key's hint last ('[V]: Hide'; with treasure in the room also the key that rings it,
        '[V]: Hide  [X]: Treasure'): a top-centre plaque hid treasure. Other shapes stay where they are."""
        slots = (h * PLAQUE_TOP, h * PLAQUE_SECOND)
        plaques = sorted((s for s in out if s[0] == 'plaque' and s[2] in slots), key=lambda s: slots.index(s[2]))
        if not plaques:
            return out
        k = scale(h)
        big = max(8, int(ROOM_BIG * k))
        lines = []
        for s in plaques:
            for t, col, size, serif in s[3]:
                lines.append((t, col, min(size, big) if size > 15 * k else min(size, max(8, int(ROOM_SMALL * k))),
                              serif))
        hint = HIDE_HINT + ('  ' + TREASURE_HINT if treasure else '')
        lines.append((hint, P_DIM, max(8, int(11 * k)), True))           # how to clear the screen (and ring treasure)
        rest = [s for s in out if not (s[0] == 'plaque' and s[2] in slots)]
        return rest + [('plaque', w * ROOM_LEFT, h * ROOM_TOP, lines, 'left')]


    def text_box(self, s):
        """Screen box (x0, y0, x1, y1) of a 'text' (centred) or 'textl' (left-aligned) shape as the overlay draws
        it (overlay.label_box: a big label's banner, not just its letters; they were measured in another font)."""
        x0, y0, x1, y1, _ = self.ov.label_box(s[1], s[2], s[3], s[5], s[0] == 'textl')
        return (x0 - 2, y0, x1 + 2, y1)

    def declutter(self, shapes, taken=()):
        """Move labels that would overlap other labels (or the side panel) up or down, with a thin line back to
        the object they belong to. Larger / starred labels keep their place first."""
        taken = list(taken)
        texts = [s for s in shapes if s[0] == 'text']
        rest = [s for s in shapes if s[0] != 'text']
        out = []

        def hits(b):
            return any(b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3] for o in taken)
        for s in sorted(texts, key=lambda t: (-t[5], t[2])):
            box = self.text_box(s)
            ht = box[3] - box[1] + 2
            for k in (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, -6):
                b = (box[0], box[1] + k * ht, box[2], box[3] + k * ht)
                if not hits(b):
                    break
            taken.append(b)
            if k:
                y = s[2] + k * ht
                out.append(('line', s[1], s[2], s[1], y + (ht / 2 if k < 0 else -ht / 2), s[4], 1))
                s = (s[0], s[1], y) + tuple(s[3:])
            out.append(s)
        return rest + out

    def obj_screen(self, obj, w, h, cam=None, dy=0.0):
        """Screen position of a world object (managed component) `dy` metres above it, or None."""
        nat = self.scene.nat
        if not nat.lay:
            nat.discover(obj)
        cam = cam or self.find_camera()
        if not cam:
            return None
        cw, fov = self.scene.camera(cam)
        pos = nat.position(obj) if cw else None
        return U.project(cw[0], cw[1], fov, w, h, (pos[0], pos[1] + dy, pos[2])) if pos else None

    def go_screen(self, go, w, h, dy=0.0):
        """Screen position of a managed GameObject `dy` metres above it, or None."""
        cam = self.find_camera()
        cw, fov = self.scene.camera(cam) if cam else (None, None)
        pos = self.scene.nat.go_position(go) if cw else None
        return U.project(cw[0], cw[1], fov, w, h, (pos[0], pos[1] + dy, pos[2])) if pos else None

    def obj_chip(self, obj, text, col, size, why, w, h, dy=1.2):
        """A compact chip above a world object (overlay 'chip': a small plate rimmed in `col`, its few words of why
        just above it); [] off screen."""
        s = self.obj_screen(obj, w, h, None, dy)
        return [('chip', s[0], s[1], text, col, size, why, P_PARCH, max(8, int(size * 0.7)))] if s else []

    def obj_label(self, obj, text, col, size, w, h, cam=None, dy=1.2):
        """Text above a world object (managed component) using the given or the catacomb camera."""
        s = self.obj_screen(obj, w, h, cam, dy)
        if text in ('✔', '✖') and s:                # the recommendation marks: a bright badge that reads on any background
            return [('badge', s[0], s[1], size * 0.85, col, text)]
        return [('text', s[0], s[1], text, col, size)] if s else []

    def obj_array(self, ptr):
        g = self.lv.g
        if not ptr:
            return []
        cls = g.learn(ptr) or ''
        if cls.startswith('List'):
            return g.list_ptrs(ptr)
        data, n = g.array(ptr)
        return [g.q(data + 8 * i) for i in range(min(n, 32))]


    def find_camera(self):
        g = self.lv.g
        # the game camera is reachable directly (no heap scan needed): CameraMovement.camera
        cm = self.lv.singleton('CameraMovement')
        direct = g.ptr(cm, 'CameraMovement', 'camera') if cm else 0
        for c in [direct] + list(getattr(self, 'cameras', [])):   # then the heap scan's cameras (scan_secrets)
            n = g.q(c + 0x10) if c else 0
            if n and 10 < g.f32(n + CAM_FOV_OFF) < 120:
                return c
        return None


def main():
    root = tk.Tk()
    root.withdraw()
    Esp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
