"""Secret objects in the catacombs: the memory scan and the labels on them."""
import os
import sys
import math
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402
import heapscan as HS  # noqa: E402
import overlay as O  # noqa: E402
import unitynative as U  # noqa: E402
from esp_common import (
    DIM, GREEN, SECRET_CLASSES, SECRET_LABEL_RANGE, TREASURE_CLASS, TREASURE_HOLY, TREASURE_RING_M, TREASURE_RING_MAX,
    TREASURE_RING_MIN, UNIQUE_NAMES, log, log_once, scale
)  # noqa: E402


class SecretsMixin:
    """Secret objects in the catacombs: the memory scan and the labels on them."""

    def start_secret_scan(self):
        """One background heap scan per visit (per CatacombsManager), never two at once."""
        scene_key = self.lv.singleton('CatacombsManager')
        if scene_key != self.secret_scene and (self.secret_scan is None or not self.secret_scan.is_alive()):
            self.secret_scene = scene_key
            self.secret_scan = threading.Thread(target=self.scan_secrets, daemon=True)
            self.secret_scan.start()

    def secret_shapes(self, w, h):
        """Secret objects in the catacombs, found by a one-time background heap scan per visit."""
        g = self.lv.g
        self.start_secret_scan()
        if not self.secrets:
            return [('text', 140, 60, 'Searching for secrets…' if self.secret_scan and self.secret_scan.is_alive() else '',
                     DIM, 10)]
        cam = self.find_camera()
        if not cam:
            return []
        nat = self.scene.nat
        if not nat.lay:
            nat.discover(cam)
        cw, fov = self.scene.camera(cam)
        if not cw:
            return []
        # all catacomb rooms are loaded at once in the same place: keep objects under the current room's root
        cm = self.lv.singleton('CatacombsManager')
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager') if cm else 0
        if cur and not nat.lay:
            nat.discover(cur)
        room_tr = nat.transform_of(cur) if cur else 0       # the room manager is the root of the room hierarchy
        return self.secret_markers(nat, cw, fov, room_tr, w, h)

    def secret_markers(self, nat, cw, fov, room_tr, w, h):
        """The labelled markers of the scanned secrets that lie in the current room and on screen. Which room an
        object belongs to never changes: cached, and checked BEFORE the label (most secrets are in other rooms, and a
        label costs several string reads); labels are re-read at most once a second."""
        g = self.lv.g
        out = []
        rooms = self.__dict__.setdefault('_secret_rooms', {})
        if len(rooms) > 5000:
            rooms.clear()
        tick, sig = int(time.time()), self.pickup_sig()      # labels: re-read each second, and at once on a pickup
        for cls, col, obj in self.secrets:
            if not g.q(obj + 0x10):
                continue
            tr = nat.transform_of(obj)
            if room_tr:
                inside = rooms.get((obj, room_tr))
                if inside is None:
                    inside = rooms[(obj, room_tr)] = U.is_descendant(nat, tr, room_tr)
                if not inside:
                    continue
            label = self.memo('secret_label_%x' % obj, (tick, sig),
                              lambda cls=cls, obj=obj: self.secret_label(cls, obj))
            if not label:
                continue
            pos = nat.position(obj)
            if not pos:
                continue
            p = U.project(cw[0], cw[1], fov, w, h, pos)
            if p and 0 <= p[0] <= w and 0 <= p[1] <= h:
                near = math.dist(cw[0], pos) <= SECRET_LABEL_RANGE
                out += self.secret_marker(cls, obj, label, p, col, near)
        return out

    def secret_marker(self, cls, obj, label, p, col, near):
        """A quiet icon for a secret object, its text only when you are close (progressive disclosure). A locked door
        shows a padlock: bright green with a short note when you hold its key (something you can act on), dim grey
        when you do not (a note only up close)."""
        x, y = p
        if cls == 'CatacombsDoor':
            have = self.has_door_key(obj)
            out = self.lock_icon(x, y, 9, GREEN if have else DIM)
            if have:
                out.append(('text', x, y - 22, 'You have the key: it opens', GREEN, 11))
            elif near:
                out.append(('text', x, y - 22, label, DIM, 10))
            return out
        out = [('poly', [x, y - 8, x + 6.5, y, x, y + 8, x - 6.5, y], O.IRON_FACE, col, 2, '')]   # small iron diamond
        if near:
            out.append(('text', x, y - 18, label, col, 11))
        return out

    @staticmethod
    def lock_icon(x, y, s, col):
        """A padlock drawn from shapes (no font needed): a U-shaped shackle above a filled body."""
        top, mid = y - s * 0.9, y - s * 0.2
        left, right = x - s * 0.6, x + s * 0.6
        return [('line', left, mid, left, top, col, 2.5), ('line', left, top, right, top, col, 2.5),
                ('line', right, top, right, mid, col, 2.5),
                ('poly', [x - s, mid, x + s, mid, x + s, y + s * 0.9, x - s, y + s * 0.9], O.IRON_FACE, col, 2, '')]

    def has_door_key(self, door):
        """True when the key this door needs is in your hands (picked up and not used yet)."""
        g = self.lv.g
        need = g.num(door, 'CatacombsDoor', 'requiredObject')
        return need in self.state_save_ints('obtainedUniqueObjects') and need not in self.state_save_ints('usedUniqueObjects')

    def unlocked_trivia(self):
        """Trivia ids already in the player's book (SaveFile.unlockedTrivia: kept across runs)."""
        g = self.lv.g
        sf = self.save_file()
        return set(g.list_str(g.ptr(sf, 'SaveFile', 'unlockedTrivia')) or []) if sf else set()

    def secret_label(self, cls, obj):
        """What a secret object gives/does; None = hide it (already taken, open door)."""
        g = self.lv.g
        if cls == 'CatacombsSecretTrivia':
            tid = g.mstr(g.ptr(obj, cls, 'triviaID')) or '?'
            if tid in self.unlocked_trivia():       # the game hides an unlocked page (CatacombsSecretTrivia.Update:
                return None                          # parent.SetActive(!unlockedTrivia.Contains(triviaID)))
            items = [C.title(self.cat.name(i)) for i, it in self.cat.items.items() if it['requiredTrivia'] == tid]
            return 'Trivia %s: %s' % (tid, ('opens ' + ', '.join(items)) if items else 'click')
        if cls == 'CatacombsUniqueObject':
            kind = g.num(obj, cls, 'objectName')
            used = self.state_save_ints('usedUniqueObjects') | self.state_save_ints('obtainedUniqueObjects')
            txt = UNIQUE_NAMES.get(kind, 'item %s' % kind)
            return None if kind in used else txt             # already taken: hide
        if cls == 'CatacombsPathUnlocker':
            return None if g.num(obj, cls, 'open', 'b') else 'lever: opens a passage'
        if cls == 'CatacombsDoor':
            # CatacombsDoor.Locked() = locked && !saveFile.usedUniqueObjects.Contains(requiredObject): the field stays
            # set after you open the door with its object, the used list is what changes
            need = g.num(obj, cls, 'requiredObject')
            if not g.num(obj, cls, 'locked', 'b') or need in self.state_save_ints('usedUniqueObjects'):
                return None
            return 'Locked: needs %s' % UNIQUE_NAMES.get(need, 'item %s' % need).split(':')[0].lower()
        return cls

    def treasure_count(self):
        """How many treasures you can still take in the current catacomb room, or None while that is not known (the heap
        scan is still running, or the room cannot be read). Only a count for the panel: the player looks for them. Re-read
        each second and at once on a pickup (pickup_sig)."""
        self.start_secret_scan()
        key = (int(time.time()), self.pickup_sig(), self.secret_scene)
        return self.memo('treasure_count', key, self.count_treasures)

    def count_treasures(self):
        try:
            if not self.treasures:
                return None if self.secret_scan is not None and self.secret_scan.is_alive() else 0
            g = self.lv.g
            cam = self.find_camera()
            nat = self.scene.nat
            if not cam:
                return None
            if not nat.lay:
                nat.discover(cam)
            cm = self.lv.singleton('CatacombsManager')
            cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager') if cm else 0
            room_tr = nat.transform_of(cur) if cur else 0           # the room manager is the root of the room's objects
            if not room_tr:
                return None
            rooms = self.__dict__.setdefault('_secret_rooms', {})
            data = self.treasure_data()
            n = 0
            for obj in self.treasures:
                if not g.q(obj + 0x10):
                    continue
                inside = rooms.get((obj, room_tr))
                if inside is None:
                    inside = rooms[(obj, room_tr)] = U.is_descendant(nat, nat.transform_of(obj), room_tr)
                if inside and self.treasure_open(obj, data):
                    n += 1
            return n
        except Exception:
            log_once('treasure count')
            return None

    def treasure_rings(self, w, h):
        """The shop's gold ring (rune_pick_ring) around each treasure you can still take in the current room, while
        X has them on (esp.show_treasure). Its radius is TREASURE_RING_M at the spot's distance, clamped, so it
        surrounds the item instead of covering it. Each change of the count drawn is logged."""
        try:
            if not self.treasures:
                return []
            g = self.lv.g
            cam = self.find_camera()
            nat = self.scene.nat
            if not cam:
                return []
            if not nat.lay:
                nat.discover(cam)
            cw, fov = self.scene.camera(cam)
            cm = self.lv.singleton('CatacombsManager')
            cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager') if cm else 0
            room_tr = nat.transform_of(cur) if cur else 0
            if not cw or not room_tr:
                return []
            rooms = self.__dict__.setdefault('_secret_rooms', {})
            data = self.treasure_data()
            k = scale(h)
            focal = h / 2 / math.tan(math.radians(fov) / 2)        # px per metre at 1 m
            out, drawn = [], 0
            for obj in self.treasures:
                if not g.q(obj + 0x10):
                    continue
                inside = rooms.get((obj, room_tr))
                if inside is None:
                    inside = rooms[(obj, room_tr)] = U.is_descendant(nat, nat.transform_of(obj), room_tr)
                if not inside or not self.treasure_open(obj, data):
                    continue
                pos = nat.position(obj)
                p = U.project(cw[0], cw[1], fov, w, h, pos) if pos else None
                if not p or not (0 <= p[0] <= w and 0 <= p[1] <= h):
                    continue
                r = focal * TREASURE_RING_M / max(0.5, math.dist(cw[0], pos)) / k
                out += self.rune_pick_ring(p, None, k, max(TREASURE_RING_MIN, min(TREASURE_RING_MAX, r)))
                drawn += 1
            if drawn != getattr(self, '_rings_logged', None):
                self._rings_logged = drawn
                log.info('catacombs: %d treasure ring(s) on screen', drawn)
            return out
        except Exception:
            log_once('treasure rings')
            return []

    def treasure_open(self, obj, data):
        """True when this treasure spot still holds something you can take (GameSave.treasureSpotData: kind 0 is empty,
        obtained is taken). A spot the save does not list yet counts as open."""
        g = self.lv.g
        entry = data.get(HS.go_name(g, obj) or '')
        if entry is None:
            return True
        kind, taken = entry
        if taken or kind == 0:
            return False
        if kind == TREASURE_HOLY:
            ids = [C.norm_id(i) for i in (self.state or {}).get('items') or [] if i]
            return C.has_holy(C.totals(self.cat, ids))
        return True

    def treasure_data(self):
        """GameSave.treasureSpotData as {spot GameObject name: (treasure kind, obtained)}. Re-read when a pickup changed
        the run state (pickup_sig), else every 2 s (a pickup that changes none of it, like a lore page)."""
        now, sig = time.time(), self.pickup_sig()
        if now - getattr(self, '_td_t', 0) > 2 or sig != getattr(self, '_td_sig', None):
            g = self.lv.g
            sf = self.save_file()
            gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0
            out = {}
            for p in g.list_ptrs(g.ptr(gs, 'GameSave', 'treasureSpotData')) if gs else []:
                c = g.learn(p)
                out[g.mstr(g.ptr(p, c, 'uniqueID'))] = (g.num(p, c, 'treasure'), bool(g.num(p, c, 'obtained', 'b')))
            self._td, self._td_t, self._td_sig = out, now, sig
        return self._td

    def pickup_sig(self):
        """What a pickup changes, from the run state read every frame (items, gold, marks, rerolls, teeth): the
        secret caches refresh the moment it changes."""
        st = self.state or {}
        return (len(st.get('items') or ()), st.get('gold'), st.get('marks'), st.get('rerolls'), st.get('teeth'))

    def state_save_ints(self, field):
        """A list of ints from the save file (cached for a second, or until a pickup changes the run state: every
        secret object asks every frame)."""
        def read():
            g = self.lv.g
            sf = self.save_file()
            return set(g.list_i32(g.ptr(sf, 'SaveFile', field))) if sf else set()
        return self.memo('save_ints_' + field, (int(time.time()), self.pickup_sig()), read)

    def scan_secrets(self):
        """One background pass over the game heap per catacomb visit: the secret objects and the cameras (the
        camera fallback) together. Timed in the log: about 2 s for a 3 GB heap."""
        t0 = time.time()
        try:
            g = self.lv.g
            names = list(SECRET_CLASSES) + [TREASURE_CLASS, 'Camera']
            g.find_klasses_by_name(names, full_scan=True, namespaces={'Camera': 'UnityEngine'})
            t1 = time.time()
            ks = {g.klasses[n]: n for n in names if n in g.klasses}
            res = HS.live_components(g, list(ks))
            found, treasures = [], []
            for k, objs in res.items():
                if ks[k] == 'Camera':
                    self.cameras = objs
                    continue
                if ks[k] == TREASURE_CLASS:
                    for o in objs:
                        g.learn(o)
                    treasures = list(objs)
                    continue
                _, col = SECRET_CLASSES[ks[k]]
                for o in objs:
                    g.learn(o)
                    found.append((ks[k], col, o))
            self.secrets, self.treasures = found, treasures
            log.info('secrets: %d found, %d treasure spots, in %.1fs (classes %.1fs, heap pass %.1fs): %s', len(found),
                     len(treasures), time.time() - t0, t1 - t0, time.time() - t1,
                     ', '.join(sorted({n for n, _, _ in found})) or 'none')
        except Exception:
            log.warning('secrets: scan failed after %.1fs', time.time() - t0, exc_info=True)
            self.secrets, self.treasures = [], []
