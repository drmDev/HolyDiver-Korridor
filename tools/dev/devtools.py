"""KORRIDOR dev tools: test keys that WRITE game memory. NOT part of the release (make_release.py ships a whitelist).

F9  to the boss: MainManager.currentSegment = 31; LevelManager spawns the boss once by itself.
F10 invincibility: the game's own static flag Player.invincible (Player.TakeDamage returns early).
F11 finish the boss: every boss on screen gets 1 HP (OpponentHealth.hp), the next shot kills it and the game
    counts a normal win (boss phases are timed, death is checked on hp <= 0) - handy for testing the shop.
Rosaries: a run starts with 3 Rosaries in total (rosary.py, best guess, switch in the window).
F4  +3 Rosaries on top (rosary.py).
F6  fast-forward x10: Time.timeScale (what the developers' debug fast-forward does). Turns itself off near the
    boss, on choices / pause and at low HP.
Runs on its own (separate small window); the helper itself stays read-only.
"""
import ctypes
import os
import sys
import time
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import live as L  # noqa: E402
import rosary as RO  # noqa: E402
import timescale as TS  # noqa: E402

BOSS_SEGMENT = 31
VK_F4, VK_F6, VK_F9, VK_F10, VK_F11 = 0x73, 0x75, 0x78, 0x79, 0x7A
BG, FG, DIM, RED, GREEN, YEL = '#16161a', '#e6e6e6', '#8a8a94', '#ff6b6b', '#7bd88f', '#ffcc66'


class DevTools:
    def __init__(self, root):
        self.root = root
        self.lv = L.Live()
        self.ts = None
        self.fast = False
        self.keys = {}
        self.hp_peak = 0.0
        self.msg = 'waiting for the game…'
        self.rosary = RO.Rosary(lambda: self.g, self.log)
        self.rosary_on = tk.BooleanVar(value=True)
        root.title('KORRIDOR: test keys (they change game memory)')
        root.configure(bg=BG)
        root.geometry('720x240')
        root.attributes('-topmost', True)
        tk.Label(root, text='FOR TESTING ONLY: these keys change game memory', bg=BG, fg=RED,
                 font=('Segoe UI', 10, 'bold')).pack(pady=(8, 2))
        tk.Label(root, text='F9 — to boss    F11 — finish boss    F10 — invincible    F6 — speed ×10    F4 — +3 Rosaries', bg=BG,
                 fg=FG).pack()
        self.state = tk.Label(root, text='', bg=BG, fg=DIM, justify='left', font=('Consolas', 10))
        self.state.pack(pady=6)
        row = tk.Frame(root, bg=BG)
        row.pack()
        for text, fn in (('To boss (F9)', self.to_boss), ('Finish boss (F11)', self.finish_boss),
                         ('Invincible (F10)', self.toggle_god),
                         ('+3 Rosaries (F4)', self.add_rosaries),
                         ('Speed (F6)', self.toggle_fast)):
            tk.Button(row, text=text, bg='#2a2a32', fg=FG, relief='flat', activebackground='#3a3a48',
                      command=fn).pack(side='left', padx=4)
        tk.Checkbutton(root, text='3 Rosaries per run (a revive each)', variable=self.rosary_on, bg=BG, fg=FG,
                       selectcolor=BG, activebackground=BG, activeforeground=FG).pack()
        self.status = tk.Label(root, text='', bg=BG, fg=YEL)
        self.status.pack(pady=6)
        self.tick()

    # ------------------------------------------------------------------ game access
    @property
    def g(self):
        return self.lv.g

    def read(self):
        self.lv.attach()
        return self.lv.read()

    def pressed(self, vk):
        down = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        hit = down and not self.keys.get(vk)
        self.keys[vk] = down
        return hit

    # ------------------------------------------------------------------ actions
    def to_boss(self):
        st = self.read()
        mm = self.lv.singleton('MainManager')
        seg = self.g.num(mm, 'MainManager', 'currentSegment') if mm else None
        if st.get('in_level') and st.get('started') and st.get('state') == 'play' and seg is not None \
                and seg < BOSS_SEGMENT:
            self.g.pm.write_int(mm + self.g.off('MainManager', 'currentSegment'), BOSS_SEGMENT)
            self.msg = 'F9: segment %d → %d, the boss should appear' % (seg, BOSS_SEGMENT)
        else:
            self.msg = 'F9: only while playing a level'

    def bosses(self):
        """MainManager.currentBoss plus every active opponent whose class is a boss (Philip & Joan are two)."""
        g = self.g
        out = []
        mm = self.lv.singleton('MainManager')
        b = g.ptr(mm, 'MainManager', 'currentBoss') if mm else 0
        if b:
            out.append(b)
        om = self.lv.singleton('OpponentsManager')
        for p in (g.list_ptrs(g.ptr(om, 'OpponentsManager', 'activeOpponents')) if om else []):
            if p and p not in out and (g.learn(p) or '').startswith('OpponentBehavior_Boss'):
                out.append(p)
        return out

    def log(self, text):
        try:
            d = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'logs')
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, 'devtools.txt'), 'a', encoding='utf-8') as f:
                f.write(time.strftime('%H:%M:%S ') + text + '\n')
        except OSError:
            pass

    def finish_boss(self):
        """F11: arm. The boss gets 1 HP as soon as the fight is really on (GameState.boss): MainManager.currentBoss
        is filled long before the boss comes out, and its Setup() would reset any earlier write."""
        st = self.read()
        if not (st.get('in_level') and st.get('started')):
            self.msg = 'F11: only in a level'
            return
        self.boss_armed = not getattr(self, 'boss_armed', False)
        self.msg = ('F11: will finish the boss as soon as the fight starts' if self.boss_armed else 'F11: cancelled')
        self.log('F11 pressed: armed=%s state=%s segment=%s' % (self.boss_armed, st.get('state'), st.get('segment')))
        self.apply_boss_hp(st)

    def apply_boss_hp(self, st):
        if getattr(self, 'boss_armed', False) and st.get('state') in ('win', 'choosePermanentRune') or                 getattr(self, 'boss_armed', False) and not st.get('in_level'):
            self.boss_armed = False                   # the fight is over
            self.msg = 'F11: boss defeated'
            self.log('F11 done: state=%s' % st.get('state'))
            return
        if not getattr(self, 'boss_armed', False) or st.get('state') != 'boss':
            return
        g = self.g
        done, left = 0, []
        for b in self.bosses():
            bc = g.learn(b) or 'OpponentBehavior_Boss'     # subclass: its field table includes the parent's
            if g.num(b, bc, 'dead', 'b'):
                continue
            h = g.ptr(b, bc, 'health')
            hc = (g.learn(h) or 'OpponentHealth') if h else None
            off = g.off(hc, 'hp') if hc else None
            doff = g.off(hc, 'displayedHP') if hc else None
            if not h or off is None:
                continue
            hp = g.num(h, hc, 'hp', 'f') or 0
            disp = g.num(h, hc, 'displayedHP', 'f') if doff is not None else None
            before = (hp, disp)
            if hp > 1:
                # hp takes the damage; the boss's CheckDeath looks at displayedHP (< 1), which only slides toward
                # hp: set both, so the next hit kills
                g.pm.write_float(h + off, 1.0)
                if doff is not None:
                    g.pm.write_float(h + doff, 1.0)
                hp = g.num(h, hc, 'hp', 'f') or 0          # read back
            left.append(hp)
            done += hp <= 1.0
            self.log('F11 state=%s boss=%s before hp/disp=%s after hp=%s disp=%s' % (
                st.get('state'), hex(b), before, hp, doff is not None and g.num(h, hc, 'displayedHP', 'f')))
        if done:
            # stay armed for the whole fight: a boss can get its HP back once (seen: hp 0 -> 15000 at once),
            # so 1 HP is written again until the game says "win"
            self.msg = 'F11: boss at 1 HP (%s), finish it with a shot' % ', '.join('%.0f' % x for x in left)
        elif left:
            self.msg = 'F11: the write did not hold (HP %s), trying again' % ', '.join('%.0f' % x for x in left)

    def toggle_god(self):
        st = self.read()
        a = self.g.static('Player', 'invincible')
        if a and st.get('in_level') and st.get('started'):
            new = 0 if self.g.u8(a) else 1
            self.g.pm.write_uchar(a, new)
            self.msg = 'F10: invincible %s' % ('on' if new else 'off')
        else:
            self.msg = 'F10: only in a level'

    def add_rosaries(self):
        st = self.read()
        if st.get('started'):
            self.rosary.request(3)
            self.msg = 'F4: +3 Rosaries requested'
        else:
            self.msg = 'F4: only during a run'

    def toggle_fast(self):
        st = self.read()
        if st.get('in_level') and st.get('started') and st.get('state') == 'play':
            self.fast = not self.fast
            self.msg = 'F6: speed ×10 %s' % ('on' if self.fast else 'off')
        else:
            self.msg = 'F6: only while playing a level'

    # ------------------------------------------------------------------ loop
    def tick(self):
        try:
            self.step()
        except Exception as ex:          # game closed / restarting
            self.lv = L.Live()
            self.ts = None
            self.msg = 'no game: %s' % ex
        self.status.config(text=self.msg)
        self.root.after(100, self.tick)

    def step(self):
        st = self.read()
        if self.ts is None:
            self.ts = TS.TimeScale(self.g)
        if self.pressed(VK_F9):
            self.to_boss()
        if self.pressed(VK_F10):
            self.toggle_god()
        if self.pressed(VK_F11):
            self.finish_boss()
        if self.pressed(VK_F4):
            self.add_rosaries()
        if self.pressed(VK_F6):
            self.toggle_fast()
        self.apply_boss_hp(st)
        if self.rosary_on.get() or self.rosary.extra:
            note = self.rosary.step(st)
            if note:
                self.msg = note
        playing = st.get('in_level') and st.get('started') and st.get('state') == 'play'
        mm = self.lv.singleton('MainManager')
        seg = self.g.num(mm, 'MainManager', 'currentSegment') if mm else None
        hp = st.get('hp') or 0
        self.hp_peak = max(self.hp_peak, hp) if playing or st.get('state') == 'pause' else 0.0
        stop = (not playing or st.get('boss') or (seg is not None and seg >= BOSS_SEGMENT - 2)
                or (self.hp_peak and hp < 0.4 * self.hp_peak))
        if self.fast and stop:
            self.fast = False
            self.msg = 'speed turned off (%s)' % ('boss is near' if (seg or 0) >= BOSS_SEGMENT - 2 or st.get('boss')
                                                     else 'low HP' if playing else 'pause/choice')
        if playing:
            cur = self.ts.get()
            if self.fast and cur is not None and abs(cur - 10.0) > 0.01:
                self.ts.set(10.0)
            elif not self.fast and cur is not None and cur > 1.5:
                self.ts.set(1.0)               # leave nothing behind after turning it off
        if self.ts.err and self.fast:
            self.msg = 'speed unavailable: %s' % self.ts.err
        inv_a = self.g.static('Player', 'invincible')
        inv = bool(inv_a and self.g.u8(inv_a))
        armed = getattr(self, 'boss_armed', False)
        self.state.config(text='run: %s   stage %s   segment %s   HP %.0f\ninvincible: %s   speed: %s   '
                               'finish boss: %s' % (
                                   st.get('state') or '—', (st.get('stage') or 0) + 1 if st.get('started') else '—',
                                   seg if seg is not None else '—', hp, 'ON' if inv else 'off',
                                   '×10' if self.fast else 'off', 'waiting for the fight' if armed else 'no'),
                          fg=RED if inv or self.fast or armed else DIM)


def main():
    root = tk.Tk()
    DevTools(root)
    root.mainloop()


if __name__ == '__main__':
    main()
