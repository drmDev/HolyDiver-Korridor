"""KORRIDOR in-game overlay (reads game memory only).

Level: danger marks on enemies that can one-shot you or cost most of your HP, floor hazards, the player's HP ring, the
gate check mark and the rune gate reroll plaque. No boss advice.
Catacombs: shop advice (what to buy, which gem to give), ban wall advice, secret objects.
Everything is a list of shape tuples drawn by overlay.Overlay.draw (the shape kinds are listed in overlay.py).

The core (Esp) owns the window, the game reader, the run state of this frame (Frame), the plans (plans.Planner), the
save reads (esp_save.Save) and the world-to-screen helpers. Each feature is its own object that owns its state and
reaches the rest through the core: Level (esp_level), Panel (esp_panel), Shop (esp_shop), Secrets (esp_secrets).
"""
import os
import sys
import time
import tkinter as tk
from collections import Counter, namedtuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holy as H  # noqa: E402
import boss as BOSS  # noqa: E402
import catalog as C  # noqa: E402
import crowd as CR  # noqa: E402
import decisions as DEC  # noqa: E402
import live as L  # noqa: E402
import overlay as O  # noqa: E402
import runlog  # noqa: E402
import unitynative as U  # noqa: E402
from esp_log import guarded, log, log_once  # noqa: E402
import esp_style as ST  # noqa: E402
import survival as SV  # noqa: E402
import target as TG  # noqa: E402
from esp_style import (P_DIM, P_GOLD, P_GREEN, P_PARCH, RED, PLAQUE_SECOND, PLAQUE_TOP, scale, version_line,  # noqa: E402
                       with_version)
from plans import Planner  # noqa: E402
from esp_save import Save  # noqa: E402
from esp_scene import CAM_FOV_OFF, Scene  # noqa: E402
from esp_level import Level  # noqa: E402
from esp_panel import Panel  # noqa: E402
from esp_shop import Shop  # noqa: E402
from esp_secrets import Secrets  # noqa: E402
import panel_art  # noqa: E402
import title_banner as TB  # noqa: E402
from version import __version__ as MOD_VERSION  # noqa: E402

BOSS_ASSET = 'OpponentConfig_Boss_'     # a boss's enemy config (catalog enemy_assets): boss_names
TICK_MS = 33                        # target time between overlay redraws: smooth markers
# feature switches: name -> default (overridden by config/overlay.json, edited by hand)
DEFAULT_OPTS = dict(panel=True, danger=True, hitbox=True, hazards=True,
                    gates=True, runepick=True, runes=True, shop=True, secrets=True, treasure=True,
                    plan=True, markimps=True)
HOTKEY_VKS = (0x56, 0x76)           # V (visible) or F7: hide / show the overlay in game; the mod keeps running
HIDE_HINT = '[V]: Hide'             # the last line of a catacomb room's plaque
ROOM_SCANNING = 'Scanning...'         # a catacomb room whose treasure count is not known yet (esp_secrets.room_scanning)
ROOM_DONE = '✔ Done'                # a catacomb room with nothing left to advise (the plaque never goes blank)
TREASURE_VKS = (0x58,)              # X: show / hide rings around the room's treasure (off at start: finding it is the
TREASURE_HINT = '[X]: Treasure'     # player's job, the rings are for when it cannot be spotted); joins HIDE_HINT
ROOM_LEFT = 0.045                   # a catacomb room's advice: one compact plaque on the far left (left edge, share of
ROOM_TOP = 0.29                     # the width; top edge, share of the height), under the game's gold and dice and
                                    # above its HP orb, where the info panel sits in the corridor. The middle of the
                                    # screen stays clear: treasure can be anywhere there. room_plaque gathers the
                                    # room's PLAQUE_TOP / PLAQUE_SECOND plaques into it.
ROOM_BIG, ROOM_SMALL = 17, 13       # its line sizes at 1080p: what to do, then notes

# What the run state means this frame, read once (read_frame) before anything is drawn: the item ids and ctx
# (holy.run_context), whether a level is being played, and whether the pause menu is up.
Frame = namedtuple('Frame', 'run ids ctx playing paused')
NO_FRAME = Frame({}, [], H.context(), False, False)


# ------------------------------------------------------------------------------------------------ overlay
class Esp:
    def __init__(self, root=None, cat=None, live=None):
        """With a Tk root: the overlay window, the game reader (shared with the mod: build_helper.Mod passes it) and
        the redraw loop. Without one (tests): only the core and its features, nothing started."""
        self.root = root
        self.cat = cat if cat is not None or root is None else C.Catalog()
        self.ov = O.Overlay(root) if root is not None else None
        self.lv = live if live is not None or root is None else L.Live()
        self.scene = None
        self.enabled = True
        self.state = {}                      # the run state of this frame (live.Live.state)
        self.frame = NO_FRAME                # what it means (read_frame): the decision log records against it
        self.room_cls = None                 # the catacomb room's interaction manager class, None outside one
        self.room_logged = None              # the room last written as a 'room' run record (log_room)
        self.crowd = CR.CrowdSampler()       # crowd.py: enemies around the player, logged per segment
        self.boss = BOSS.BossFight()         # boss.py: the boss fight, one run-file record per fight
        self.opts = dict(DEFAULT_OPTS)       # feature switches (build_helper.Mod fills them from config/overlay.json)
        self.mod_info = None                 # build_helper.Mod sets it: game_writer.GameWriter.overlay_info
        self.key_down = False                # in-game hotkey (V or F7) shows / hides the overlay
        self.treasure_key_down = False       # X (TREASURE_VKS) toggles the treasure rings (Secrets.show_treasure)
        self._clock = None                   # (wall time, game seconds) of the last game_clock call
        self._last_tb = None
        self.plans = Planner()
        self.save = Save(self)
        self.level = Level(self)
        self.panel = Panel(self)
        self.secrets = Secrets(self)
        self.shop = Shop(self)
        self.title_diff = None                # (difficulty shown, when it last changed): the picker's glow
        self.title_target = None              # (target shown, when it last changed): the target picker's glow
        self.book_open = False                # the title screen's book was open last frame (logged on change)
        self.title_starting = False           # MenuManager.starting last seen (title_wanted logs a change)
        self.title = TB.install(panel_art.RUNTIME, TB.Title(MOD_VERSION))   # the title banner's two lines, this session
        if root is not None:
            self.tick()

    # ---- what the features may ask the core
    def opt(self, name):
        return self.opts.get(name, DEFAULT_OPTS.get(name, True))

    def gem_ids(self, ids):
        """The gems among the item ids (one entry per gem held)."""
        return [i for i in ids if C.item_kind(self.cat, i) == 'gem']

    def mod(self):
        """What the mod reports for the overlay (game_writer.GameWriter.overlay_info), or None without the mod."""
        return self.mod_info() if callable(self.mod_info) else None

    def target(self):
        """The build the advice coaches (target.py), from the mod's title-screen picker; 'holy' without the mod."""
        return (self.mod() or {}).get('target') or 'holy'

    def boss_names(self):
        """The enemies that are a boss: the game's OpponentConfig_Boss_* configs (the stage-6 Sloth, whose stage-1 HP
        is 1, included; shields and crosses, OpponentConfig_BossShield_ / BossCross_, are other enemies). A catalog
        without assets: the old rule (stage-1 HP of 10,000 or more)."""
        assets = getattr(self.cat, 'enemy_assets', None) or {}
        named = {n for n, a in assets.items() if a and a.startswith(BOSS_ASSET)}
        return named or {n for n, hp in self.cat.enemies.items() if hp and hp[0] >= 10000}

    def decision_context(self, ids, ctx):
        """What a decision was made in, for the decision log (decisions.record fields): stage (as the run lines show
        it, from 1), gold, marks, teeth (10 g each when sold, advice.TOOTH_GOLD), dice, the panel's heading ('Holy' / 'No Holy'), holy damage per second and its
        breakdown (holy_parts, holy_cooldown, holy_uptime), and what the build holds (runes and trinkets by name, 40 at
        most; the gems only as a count: there are dozens)."""
        perm = ctx.get('permanent') or ()
        held = Counter()
        for i in ids:
            if C.item_kind(self.cat, i) in ('rune', 'trinket'):
                held[C.title(self.cat.name(i)) + (' (permanent)' if i in perm else '')] += 1
        d = H.describe(self.cat, ids, ctx)
        dps = H.holy_dps(self.cat, ids, ctx)
        extra = {}
        if TG.survival(ctx):                       # Survival: its heading and numbers beside the holy ones
            sv = SV.score(self.cat, ids, ctx)
            extra = dict(target='survival', survival=round(sv['total'], 4), defense=round(sv['defense'], 2),
                         armor=sv['armor'], regen=round(sv['regen'], 2), taken=round(sv['taken'], 2),
                         bats=round(sv['bats'], 2), healed=round(sv['healed'], 2),
                         survival_parts={k: round(v, 2) for k, v in sv['parts'].items()})
        return dict(stage=(ctx.get('stage') or 0) + 1, gold=ctx.get('gold'), marks=ctx.get('marks'),
                    teeth=ctx.get('teeth') or 0, rerolls=(self.state or {}).get('rerolls'),
                    build=SV.describe(self.cat, ids, ctx)['name'] if extra else d['name'], **extra,
                    holy_dps=round(d['total'], 2), holy_parts={k: round(v, 2) for k, v in dps['parts'].items()},
                    holy_cooldown=round(dps['cooldown'], 2), holy_uptime=round(dps['uptime'], 3),
                    owned=['%s x%d' % (n, c) if c > 1 else n for n, c in held.most_common(40)],
                    gems=len(self.gem_ids(ids)))

    def log_decision(self, kind, key, **fields):
        """decisions.record with the context of this frame (self.frame). Never raises: a failure is logged once, and a
        context that cannot be built leaves the record without it."""
        try:
            base = guarded('decision log: context', lambda: self.decision_context(self.frame.ids, self.frame.ctx), {})
            return DEC.record(kind, key, **dict(base, **fields))
        except Exception:
            log_once('decision log: ' + kind)
            return None

    # ---- the loop
    def poll_hotkey(self):
        import ctypes
        down = any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in HOTKEY_VKS)
        if down and not self.key_down and O.game_is_foreground():
            self.enabled = not self.enabled
            log.debug('overlay %s (V or F7)', 'shown' if self.enabled else 'hidden')
        self.key_down = down
        down = any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in TREASURE_VKS)
        if down and not self.treasure_key_down and O.game_is_foreground():
            self.secrets.toggle_treasure()
        self.treasure_key_down = down

    def tick(self):
        """One redraw, then the next one scheduled (~30 fps). A failing frame is logged once, its traceback kept in
        logs/overlay_errors.txt and its reason drawn in red; the loop goes on."""
        started = time.time()
        guarded('overlay hotkey (V / F7)', self.poll_hotkey)
        try:
            self.frame_once()
        except Exception as ex:  # game restarting etc.
            self.frame_failed(ex)
        self.root.after(max(1, int(TICK_MS - (time.time() - started) * 1000)), self.tick)   # steady ~30 fps

    def frame_failed(self, ex):
        log_once('overlay frame')
        try:                 # keep the reason: the text on screen is easy to miss
            import traceback
            tb = traceback.format_exc()
            if tb != self._last_tb:
                self._last_tb = tb
                with open(os.path.join(C.ROOT, 'logs', 'overlay_errors.txt'), 'a', encoding='utf-8') as f:
                    f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + tb + '\n')
        except OSError:
            log_once('writing logs/overlay_errors.txt')
        self.scene = None
        if not self.lv.alive():          # the game went away: everyone reattaches (a drawing bug keeps it)
            self.lv.reset('overlay frame failed and the game is not running')
        guarded('overlay error line', lambda: self.ov.draw([('text', 300, 20, 'overlay: %s' % ex, RED, 10)]))

    @staticmethod
    def read_frame(run, target='holy'):
        """What the run state means for this frame (Frame): ids and ctx (holy.run_context), playing a level (in it,
        started, and playing, at the boss or paused), and the pause menu up over the corridor."""
        ids, ctx = H.run_context(run, target)
        playing = bool(run.get('in_level') and run.get('started') and run.get('state') in ('play', 'boss', 'pause'))
        paused = bool(run.get('state') == 'pause' and run.get('in_level'))
        return Frame(run, ids, ctx, playing, paused)

    def frame_once(self):
        """Read the frame, then draw it: off the corridor the catacomb room (catacombs_shapes), in it the level
        (level_shapes); nothing over the pause menu or while hidden."""
        if not self.enabled:
            self.ov.show(False)
            return
        r = self.ov.follow_game()
        if not r or not self.game_in_view():
            self.ov.show(False)
            return
        w, h = r[2], r[3]
        self.lv.attach()
        if self.scene is None or self.scene.g is not self.lv.g:     # first frame, or the game was reattached
            self.scene = Scene(self.lv, self.boss_names())
        self.state = self.lv.state(max_age=0.25)
        f = self.frame = self.read_frame(self.state, self.target())
        ST.set_target(f.ctx.get('target'))
        if f.paused:
            self.ov.show(False)                    # the pause menu sits on top of the corridor: keep it clean
            return
        book = bool((f.run or {}).get('book_open'))
        if book != self.book_open:
            self.book_open = book
            log.info('overlay: %s', 'hidden, the book is open' if book else 'shown, the book closed')
        if book:
            self.ov.show(False)                    # the book fills the screen: nothing over its pages
            return
        if not f.playing:
            self.crowd_flush()
            self.level.leave()
            shapes = self.catacombs_shapes(f.ids, f.ctx, w, h)
            shapes += self.panel.speed_shapes(w, h)       # 'Speed back to x2' after the boss (win screen, rune pick)
            shapes = with_version(shapes, w, h)           # the title banner below carries its own
            if self.title_wanted(f):
                shapes += self.title_shapes(w, h)
            self.ov.show(bool(shapes))
            if shapes:
                self.ov.draw(shapes)
            return
        fr = self.scene.read()
        if not fr:
            self.ov.show(False)
            return
        self.ov.show(True)
        self.ov.draw(with_version(self.level_shapes(f, fr, w, h), w, h))

    def game_in_view(self):
        """overlay.game_in_view, each change logged once (with the window that hides the game)."""
        shown, cover = O.game_in_view()
        if shown != getattr(self, 'in_view', None):
            self.in_view = shown
            log.info('overlay: %s', 'the game is in view' if shown else 'the game is behind %r' % cover)
        return shown

    def title_wanted(self, f):
        """The title banner: the title screen's MenuManager was read from the game (so the mod is operational) and no
        level is loaded. Read on the title screen: MenuManager present, MainManager and CatacombsManager absent. Hidden
        from the click on start (MenuManager.starting) through the transition to the stage."""
        run = f.run or {}
        starting = bool(run.get('menu_starting'))
        if run.get('menu') and starting != self.title_starting:
            log.info('title banner: %s (MenuManager.starting = %s)', 'hidden, start clicked' if starting else 'shown',
                     starting)
            self.title_starting = starting
        return bool(run.get('menu')) and not run.get('in_level') and not starting

    def title_shapes(self, w, h):
        """The title banner tucked into the top-right corner (its design scaled so 270 units are 15% of the window
        height): small, it is only a signature. Under it, after a gap (DIFF_GAP), the difficulty picker (up / down on the title screen, game_writer.GameWriter.set_difficulty),
        then the build target picker (left / right, GameWriter.set_target)."""
        k = max(90, int(h * 0.15)) / TB.DESIGN_H                 # px per design unit
        height = round(TB.BASE_H * k)
        shapes = [('image', w - 10, 10, TB.NAME, height, 'ne')]
        mod = self.mod()
        if mod and mod.get('difficulty_names'):
            sel, now = mod['difficulty'], time.monotonic()
            if self.title_diff is not None and sel != self.title_diff[0]:
                self.title_diff = (sel, now)                    # changed: glow for TB.FLASH_S
            elif self.title_diff is None:
                self.title_diff = (sel, -1e9)                   # first sight: no glow
            flash = now - self.title_diff[1] < TB.FLASH_S
            art = TB.difficulty_art(panel_art.RUNTIME, mod['difficulty_names'], mod['difficulty_effects'], sel, flash)
            shapes.append(('image', w - 10, 10 + height + round(TB.DIFF_GAP * k), art, round(TB.DIFF_H * k), 'ne'))
        below = 10 + height + round((TB.DIFF_GAP + TB.DIFF_H) * k) + 8          # under the difficulty picker
        if mod and mod.get('target_names'):
            sel, now = mod['target_index'], time.monotonic()
            if self.title_target is not None and sel != self.title_target[0]:
                self.title_target = (sel, now)
            elif self.title_target is None:
                self.title_target = (sel, -1e9)
            flash = now - self.title_target[1] < TB.FLASH_S
            art = TB.target_art(panel_art.RUNTIME, mod['target_names'], mod['target_effects'], sel, flash)
            shapes.append(('image', w - 10, below + round(TB.TARGET_GAP * k), art, round(TB.TARGET_H * k), 'ne'))
            below += round((TB.TARGET_GAP + TB.TARGET_H) * k) + 8                  # under the target picker
        if mod and mod.get('safe_off'):
            shapes += self.safe_mode_shapes(mod['safe_off'], w, h, below)
            below += round(2.9 * 18 * scale(h))
        if mod and mod.get('update'):
            shapes += self.update_shapes(mod['update'], w, h, below)
        return shapes

    @staticmethod
    def update_shapes(version, w, h, y):
        """A downloaded, checked update (updater.stage_latest) on the title screen: F6 installs it now (the mod
        restarts), else the next start does (build_helper.ExitWatcher.on_f6, supervise)."""
        size = round(18 * scale(h))
        return [('texto', w - 14, y + size, 'Update %s ready' % version, P_GOLD, size, 'display', 'e'),
                ('texto', w - 14, y + round(2.3 * size), 'F6: restart to apply', P_DIM, round(size * 0.8), None, 'e')]

    @staticmethod
    def safe_mode_shapes(off, w, h, y):
        """Safe mode (game_writer.GameWriter.off) on the title screen, under the difficulty picker: which writers a
        game update left off, and where the reason is."""
        names = {'rosary': 'Rosaries', 'speed': 'game speed'}
        size = round(18 * scale(h))
        return [('texto', w - 14, y + size, 'Game updated: %s off' % ', '.join(names.get(k, k) for k in off), RED, size,
                 'display', 'e'),
                ('texto', w - 14, y + round(2.3 * size), 'logs\\selfcheck.txt', P_DIM, round(size * 0.8), None, 'e')]

    def level_shapes(self, f, fr, w, h):
        """A level being played: the markers on the game world (danger, hazards, HP ring, gate marks and the reroll
        plaque; none during Epiphany), the info panel and the speed plaques. No boss advice: the overlay does not
        read the boss pattern."""
        run, ids, ctx, lvl = f.run, f.ids, f.ctx, self.level
        self.scene.stage = ctx['stage']
        vit = self.plans.memo('vitals', self.plans.build_key(ids, ctx), lambda: C.vitals(self.cat, ids, ctx))
        epi_left = guarded('epiphany timer', lvl.epiphany_left, 0.0)
        self.crowd_sample(fr, run, ctx, epi_left, ids=ids)
        if run.get('state') == 'boss':
            guarded('boss fight', lambda: self.boss.sample(fr, run, self.cat, ids, ctx, self.game_speed()))
        hp_now = run.get('hp') or vit['hp']          # low HP: the pulsing ring and screen edge say it (player_shapes)
        gate, gate_rows = lvl.gate_advice(fr, ids, ctx, run.get('segment') or 0)
        shapes = []
        if lvl.markers_wanted(epi_left):           # Epiphany: the panel alone, no markers on the game world
            shapes += lvl.guide_shapes(fr, w, h, hp_now, vit['armor'], boss_fight=run.get('state') == 'boss',
                                       hp_max=vit['hp'])
            shapes += guarded('mark imps', lambda: lvl.mark_imp_shapes(fr, w, h), [])   # where the +max HP imps are
            shapes += lvl.hazard_shapes(fr, w, h)     # markers first, the advice goes on top
            if self.opt('hitbox') and lvl.ring_wanted(hp_now, vit['hp']) and lvl.ring_ready(run):
                shapes += lvl.player_shapes(fr, hp_now, vit['hp'], w, h)
            if lvl.gate_mark_wanted(run, gate):
                shapes += lvl.gate_shapes(fr, gate, gate_rows, w, h)
                shapes += lvl.reroll_shapes(fr, gate, w, h, gate_rows)
        if lvl.corridor_panel_wanted(run):
            shapes += guarded('info panel', lambda: self.panel.info_panel_shapes(fr, ids, ctx, w, h), [])
        shapes += self.panel.speed_shapes(w, h)
        return shapes

    # ---- the crowd measurement (logging only)
    def crowd_sample(self, fr, run, ctx, epi_left, now=None, ids=None):
        """The crowd sampler (crowd.py, logging only): level combat only; the boss fight and Epiphany end the
        segment being summed. With the build (ids) it also counts the enemies' fire and plague stacks and what they
        deal per second."""
        try:
            if run.get('state') == 'play' and not epi_left > 0:
                read = per_tick = None
                if ids is not None and self.scene is not None:
                    read = self.scene.g.list_i32
                    per_tick = self.plans.memo('dot per tick', self.plans.build_key(ids, ctx),
                                               lambda: self.dot_per_tick(ids))
                armor = None
                if ids is not None:
                    armor = self.plans.memo('vitals', self.plans.build_key(ids, ctx),
                                            lambda: C.vitals(self.cat, ids, ctx))['armor']
                self.crowd.sample(fr, DEC.current_run(), ctx.get('stage'), run.get('segment') or 0,
                                  self.game_clock(time.time() if now is None else now), read=read, per_tick=per_tick,
                                  level=run.get('level'), hp=run.get('hp') or None, armor=armor)
            else:
                self.crowd_flush()
        except Exception:
            log_once('crowd sampler')

    def game_clock(self, now):
        """Game seconds: wall time x the game speed the mod set (x1 without the mod or on a speed error), so the
        crowd's flow per second is per game second, like the model's damage per second (the speed was x1.1 to x2.6
        on average per stage in run 3 of 2026-12-08)."""
        speed = self.game_speed()
        last, clock = self._clock or (now, 0.0)
        clock += max(0.0, now - last) * speed
        self._clock = (now, clock)
        return clock

    def game_speed(self):
        """The game speed the mod set (x1 without the mod or on a speed error)."""
        mod = self.mod() or {}
        return 1.0 if mod.get('speed_error') else float(mod.get('speed') or 1.0)

    def dot_per_tick(self, ids):
        """{fire, plague}: the damage one stack deals per tick for this build (Player.FireDamage() / PlagueDamage()
        x DamageMultiplier(), the full-HP bonus left out)."""
        T = C.totals(self.cat, ids)
        dm = 1 + T['damageMultiplier'] / 100.0
        return dict(fire=max(0.0, T['fire']) * dm, plague=max(0.0, T['plague']) * dm)

    def crowd_flush(self):
        guarded('crowd sampler (flush)', self.crowd.flush)
        self.crowd.clear_recent()

    # ---- off the corridor
    def catacombs_shapes(self, ids, ctx, w, h):
        """Off the corridor: the rune pick, or a catacomb room (shop, rune wall, treasure rooms...). The info panel
        shows only at the rune pick: a catacomb room shows its own advice and notes ('Treasure') on its top plaque."""
        self.room_cls = None
        out, rune_pick = self.catacomb_room_shapes(ids, ctx, w, h)
        if out is None:                              # not in the catacombs (menus, win screen): nothing at all
            return []
        if self.opt('panel') and rune_pick:
            out = out + guarded('info panel (catacombs)', lambda: self.panel.info_panel_shapes(None, ids, ctx, w, h),
                                [])
        return out

    def catacomb_room_shapes(self, ids, ctx, w, h):
        """(the room's own advice, at the rune pick): the panel has its own fixed place, never decluttered; None
        outside the catacombs and the rune pick."""
        g = self.lv.g
        rc = self.state.get('rune_choice') or {}
        if self.state.get('state') == 'choosePermanentRune':
            return self.shop.rune_pick_shapes(rc, ids, ctx, w, h), True
        cm = self.lv.singleton('CatacombsManager')
        if not cm:
            self.secrets.forget()
            return None, False
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager')
        cls = self.room_cls = g.learn(cur) if cur else None
        guarded('room record', lambda: self.log_room(cur, cls, ctx))
        out = []
        if self.opt('secrets'):
            out += self.secrets.secret_shapes(w, h)
        self.secrets.enter_room(cur)
        if self.secrets.show_treasure and self.opt('treasure'):
            out += self.secrets.treasure_rings(w, h)
        shop = cls == 'CatacombsInteractionManager_Shop' and self.opt('shop')
        if shop:
            out += self.shop.shop_shapes(cur, ids, ctx, w, h)
        elif cls == 'CatacombsInteractionManager_BanWall' and self.opt('runes'):
            out += self.shop.banwall_shapes(cur, ids, ctx, w, h)
        notes = self.shop.treasure_note()
        if not shop:                                 # the shop adds its own notes
            out = self.shop.room_notes(out, notes, w, h)
        scanning = self.opt('treasure') and not notes and guarded('room scanning', self.secrets.room_scanning, False)
        return self.declutter(self.room_plaque(out, w, h, treasure=bool(notes), done=self.opt('panel'),
                                               scanning=scanning)), False

    def log_room(self, cur, cls, ctx):
        """The player's path between stages: one 'room' run record per catacomb room entered (its interaction
        manager's class without the prefix: Shop, BanWall...; the stage and level read then), so run_report can show
        the route through the catacombs beside the levels. The room object names the visit: two shops in a row are
        two records. Nothing is marked written while no run file is open: after an F5 the overlay's first frames come
        before the mod resumes the run file, and the room the reload happened in was lost (run 26: the naples shop at
        20:04:50)."""
        if not cur or not cls or cur == self.room_logged or runlog.current() is None:
            return
        self.room_logged = cur
        room = cls.replace('CatacombsInteractionManager_', '')
        log.debug('catacombs: entered %s (stage %s, level %s)', room, (ctx.get('stage') or 0) + 1, ctx.get('level'))
        runlog.write('room', room=room, stage=(ctx.get('stage') or 0) + 1, level=ctx.get('level'))

    @staticmethod
    def room_plaque(out, w, h, treasure=False, done=True, scanning=False):
        """A catacomb room's plaques (the top one: shelf, wall, notes; the second: gems, Turks) as ONE compact plaque
        on the far left (ROOM_LEFT, ROOM_TOP), lines in order, set small (ROOM_BIG for what to do, ROOM_SMALL for
        the rest), with the hide key's hint last ('[V]: Hide'; with treasure in the room also the key that rings it,
        '[V]: Hide  [X]: Treasure'), then the mod's version (to see that an F5 reload took): a top-centre plaque hid
        treasure. With nothing left to say the plaque reads ROOM_DONE ('✔ Done'), so no catacomb screen is blank
        (done False: the panel is turned off, nothing then), or ROOM_SCANNING while the room's treasure is still being
        looked for (scanning). Other shapes stay where they are."""
        slots = (h * PLAQUE_TOP, h * PLAQUE_SECOND)
        plaques = sorted((s for s in out if s[0] == 'plaque' and s[2] in slots), key=lambda s: slots.index(s[2]))
        k = scale(h)
        if not plaques and not done:      # the panel turned off (config/overlay.json): nothing of the mod's own
            return out
        if not plaques:                   # nothing left to do here: still say so, never an empty screen
            plaques = [('plaque', w / 2, slots[0], [(ROOM_SCANNING, P_DIM, max(8, int(ROOM_BIG * k)), True)
                                                    if scanning else
                                                    (ROOM_DONE, P_GREEN, max(8, int(ROOM_BIG * k)), True)])]
        big = max(8, int(ROOM_BIG * k))
        lines = []
        for s in plaques:
            for t, col, size, serif in s[3]:
                lines.append((t, col, min(size, big) if size > 15 * k else min(size, max(8, int(ROOM_SMALL * k))),
                              serif))
        hint = HIDE_HINT + ('  ' + TREASURE_HINT if treasure else '')
        lines.append((hint, P_DIM, max(8, int(11 * k)), True))           # how to clear the screen (and ring treasure)
        lines.append(version_line(k))
        rest = [s for s in out if not (s[0] == 'plaque' and s[2] in slots)]
        return rest + [('plaque', w * ROOM_LEFT, h * ROOM_TOP, lines, 'left')]

    # ---- world to screen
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
        """The objects of a managed List<T> or T[] (at most 32 of an array)."""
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
        for c in [direct] + list(self.secrets.cameras):   # then the secrets heap scan's cameras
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
