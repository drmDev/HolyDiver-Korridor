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
from esp_log import log, log_once  # noqa: E402
from esp_style import P_GOLD, scale, sigil_ring  # noqa: E402

SECRET_LABEL_RANGE = 14.0           # a secret object's text appears when it is this close (metres from the camera)
# each secret's colour, in the house palette (overlay P_*: the title banner's lettering), not marker neons
SECRET_CLASSES = {'CatacombsSecretTrivia': ('trivia', O.P_PARCH), 'CatacombsUniqueObject': ('item', O.P_GOLD),
                  'CatacombsPathUnlocker': ('lever', O.P_CYAN),
                  'CatacombsDoor': ('door', O.P_AMBER)}
SECRET_LABEL = 16                  # px at 1080p: a secret's label, the house's outlined lettering (overlay PLATE_MIN_SIZE
                                   # and up gets the banner's diamonds, as the shop's 'Buy ...' captions)
SECRET_LABEL_DY = 26               # px at 1080p: the label this far above the marker
SECRET_STUD = 9                    # px at 1080p: the marker, a stud of the sigil ring (ink-edged diamond)
ROOM_SCAN_WAIT = 4.0               # seconds after entering a room that an unknown treasure count reads 'Scanning…' (the
                                   # heap scan takes about 2 s); past it the room plaque says Done, never stuck
PLATE_MIN = O.PLATE_MIN_SIZE
DEAL_MAKER_CLASS = 'CatacombsDealMaker'      # scanned with the secrets: the price a shop's deal takes (Shop.deal_price)
TREASURE_CLASS = 'CatacombsTreasureSpot'    # scanned with the secrets: counted on the plaque, ringed only while X is on
TREASURE_HOLY = 5                           # a holy treasure: TryObtain calls Player.HasHoly, nothing to take without one
TREASURE_RING_M = 0.7               # metres: the ring's radius around a treasure spot, so it surrounds the item, not on it
TREASURE_RING_MIN, TREASURE_RING_MAX = 26, 110   # px at 1080p: the ring's radius clamped (far away / up close)
TREASURE_EDGE = 44                  # px at 1080p: a treasure off screen gets its pointer this far inside the edge
UNIQUE_NAMES = {1: 'Key: door Rome → Lyon', 2: 'Key: door Clermont → Paris', 3: 'Key: door to Lisbon',
                4: 'Fire: burns the door to Avignon', 5: 'Key: passage to Malta', 6: 'Key: door to Constantinople',
                7: 'Eye', 8: 'Cup: +1 reroll at the start', 9: 'Cup: +1 reroll at the start',
                10: 'Cup: +1 reroll at the start', 11: 'Bed: "the key is in a dream"', 12: 'Water way'}


class Secrets:
    """Secret objects in the catacombs: the memory scan, the labels on them, the treasure count and (X) the treasure
    rings. Owns the scan's results and the X toggle; reaches the game, the save and the camera through `core`."""

    def __init__(self, core):
        self.core = core
        self.found = []                # [(class, color, obj)] found by a background heap scan
        self.treasures = []            # [obj] CatacombsTreasureSpot objects of the same heap scan (counted; ringed only on X)
        self.cameras = []              # the scan's cameras: the camera fallback (core.find_camera)
        self.deal_makers = []          # the scan's CatacombsDealMaker objects: what each deal costs (Shop.deal_price)
        self.scan = None               # thread
        self.scene_key = None          # the CatacombsManager the scan was made for
        self.show_treasure = False     # X: rings around the treasure of the current catacomb room (off in every new room)
        self._treasure_room = None
        self._room_at = 0.0            # when the current room was entered (room_scanning)
        self._secret_rooms = {}        # (obj, room transform) -> inside that room
        self._rings_logged = None

    def forget(self):
        """Out of the catacombs: the next visit scans again."""
        self.found, self.treasures, self.scene_key, self.deal_makers = [], [], None, []

    def toggle_treasure(self):
        self.show_treasure = not self.show_treasure
        log.debug('treasure rings %s (X)', 'on' if self.show_treasure else 'off')

    def enter_room(self, cur):
        """A new catacomb room turns the rings off again (X is per room)."""
        if cur != self._treasure_room:
            if self.show_treasure:
                log.debug('treasure rings off: new room')
            self._treasure_room, self.show_treasure = cur, False
            self._room_at = time.time()

    def room_scanning(self):
        """True while the current room's treasure count is still unknown (the heap scan or the room read not done)
        and the room was entered under ROOM_SCAN_WAIT seconds ago: the room plaque says 'Scanning…', not Done
        (2026-12-11: Done, then 'Treasure' half a second later)."""
        return self.treasure_count() is None and time.time() - self._room_at < ROOM_SCAN_WAIT

    def scanning(self):
        """True while this visit's heap scan is running (its deal makers not known yet)."""
        return self.scan is not None and self.scan.is_alive()

    def start_secret_scan(self):
        """One background heap scan per visit (per CatacombsManager), never two at once."""
        scene_key = self.core.lv.singleton('CatacombsManager')
        if scene_key != self.scene_key and (self.scan is None or not self.scan.is_alive()):
            self.scene_key = scene_key
            self.scan = threading.Thread(target=self.scan_secrets, daemon=True)
            self.scan.start()

    def secret_shapes(self, w, h):
        """Secret objects in the catacombs, found by a one-time background heap scan per visit."""
        g = self.core.lv.g
        self.start_secret_scan()
        if not self.found:
            return [('text', 140, 60, 'Searching for secrets…' if self.scan and self.scan.is_alive() else '',
                     O.P_DIM, max(8, int(12 * scale(h))))]
        cam = self.core.find_camera()
        if not cam:
            return []
        nat = self.core.scene.nat
        if not nat.lay:
            nat.discover(cam)
        cw, fov = self.core.scene.camera(cam)
        if not cw:
            return []
        # all catacomb rooms are loaded at once in the same place: keep objects under the current room's root
        cm = self.core.lv.singleton('CatacombsManager')
        cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager') if cm else 0
        if cur and not nat.lay:
            nat.discover(cur)
        room_tr = nat.transform_of(cur) if cur else 0       # the room manager is the root of the room hierarchy
        return self.secret_markers(nat, cw, fov, room_tr, w, h)

    def secret_markers(self, nat, cw, fov, room_tr, w, h):
        """The labelled markers of the scanned secrets that lie in the current room and on screen. Which room an
        object belongs to never changes: cached, and checked BEFORE the label (most secrets are in other rooms, and a
        label costs several string reads); labels are re-read at most once a second."""
        g = self.core.lv.g
        out = []
        rooms = self._secret_rooms
        if len(rooms) > 5000:
            rooms.clear()
        tick, sig = int(time.time()), self.core.save.pickup_sig()      # labels: re-read each second, and at once on a pickup
        for cls, col, obj in self.found:
            if not g.q(obj + 0x10):
                continue
            tr = nat.transform_of(obj)
            if room_tr:
                inside = rooms.get((obj, room_tr))
                if inside is None:
                    inside = rooms[(obj, room_tr)] = U.is_descendant(nat, tr, room_tr)
                if not inside:
                    continue
            label = self.core.plans.memo('secret_label_%x' % obj, (tick, sig),
                              lambda cls=cls, obj=obj: self.secret_label(cls, obj))
            if not label:
                continue
            pos = nat.position(obj)
            if not pos:
                continue
            p = U.project(cw[0], cw[1], fov, w, h, pos)
            if p and 0 <= p[0] <= w and 0 <= p[1] <= h:
                near = math.dist(cw[0], pos) <= SECRET_LABEL_RANGE
                out += self.secret_marker(cls, obj, label, p, col, near, scale(h))
        return out

    def secret_marker(self, cls, obj, label, p, col, near, k=1.0):
        """A quiet icon for a secret object, its text only when you are close (progressive disclosure), in the house
        style (2026-12-11: the small neon labels did not match the other labels): the marker is a stud of the sigil
        ring in the secret's colour, the label the outlined lettering of the shop's captions. A locked door shows a
        padlock: green with a short note when you hold its key (something you can act on), dim when you do not (a
        note only up close)."""
        x, y = p
        size, dy = max(PLATE_MIN, int(SECRET_LABEL * k)), SECRET_LABEL_DY * k
        if cls == 'CatacombsDoor':
            have = self.has_door_key(obj)
            out = self.lock_icon(x, y, 9 * k, O.P_GREEN if have else O.P_DIM)
            if have:
                out.append(('text', x, y - dy, 'You have the key: it opens', O.P_GREEN, size))
            elif near:
                out.append(('text', x, y - dy, label, O.P_DIM, size))
            return out
        col = O.TONE.get(col, col)
        out = [('poly', O.diamond(x, y, (SECRET_STUD + 3) * k), O.INK, '', 0, ''),
               ('poly', O.diamond(x, y, SECRET_STUD * k), col, O.IRON_LO, 1, '')]
        if near:
            out.append(('text', x, y - dy, label, col, size))
        return out

    @staticmethod
    def lock_icon(x, y, s, col):
        """A padlock drawn from shapes (no font needed): a U-shaped shackle above a filled body."""
        top, mid = y - s * 0.9, y - s * 0.2
        left, right = x - s * 0.6, x + s * 0.6
        body = [x - s, mid, x + s, mid, x + s, y + s * 0.9, x - s, y + s * 0.9]
        return [('line', left, mid, left, top, O.INK, 5), ('line', left, top, right, top, O.INK, 5),     # ink edge
                ('line', right, top, right, mid, O.INK, 5),
                ('line', left, mid, left, top, col, 2.5), ('line', left, top, right, top, col, 2.5),
                ('line', right, top, right, mid, col, 2.5),
                ('poly', body, O.IRON_FACE, O.INK, 4, ''), ('poly', body, O.IRON_FACE, col, 2, '')]

    def has_door_key(self, door):
        """True when the key this door needs is in your hands (picked up and not used yet)."""
        g = self.core.lv.g
        need = g.num(door, 'CatacombsDoor', 'requiredObject')
        return need in self.core.save.ints('obtainedUniqueObjects') and need not in self.core.save.ints('usedUniqueObjects')

    def secret_label(self, cls, obj):
        """What a secret object gives/does; None = hide it (already taken, open door)."""
        g = self.core.lv.g
        if cls == 'CatacombsSecretTrivia':
            tid = g.mstr(g.ptr(obj, cls, 'triviaID')) or '?'
            if tid in self.core.save.unlocked_trivia():       # the game hides an unlocked page (CatacombsSecretTrivia.Update:
                return None                          # parent.SetActive(!unlockedTrivia.Contains(triviaID)))
            items = [C.title(self.core.cat.name(i)) for i, it in self.core.cat.items.items() if it['requiredTrivia'] == tid]
            return 'Trivia %s: %s' % (tid, ('opens ' + ', '.join(items)) if items else 'click')
        if cls == 'CatacombsUniqueObject':
            kind = g.num(obj, cls, 'objectName')
            used = self.core.save.ints('usedUniqueObjects') | self.core.save.ints('obtainedUniqueObjects')
            txt = UNIQUE_NAMES.get(kind, 'item %s' % kind)
            return None if kind in used else txt             # already taken: hide
        if cls == 'CatacombsPathUnlocker':
            return None if g.num(obj, cls, 'open', 'b') else 'lever: opens a passage'
        if cls == 'CatacombsDoor':
            # CatacombsDoor.Locked() = locked && !saveFile.usedUniqueObjects.Contains(requiredObject): the field stays
            # set after you open the door with its object, the used list is what changes
            need = g.num(obj, cls, 'requiredObject')
            if not g.num(obj, cls, 'locked', 'b') or need in self.core.save.ints('usedUniqueObjects'):
                return None
            return 'Locked: needs %s' % UNIQUE_NAMES.get(need, 'item %s' % need).split(':')[0].lower()
        return cls

    def treasure_count(self):
        """How many treasures you can still take in the current catacomb room, or None while that is not known (the heap
        scan is still running, or the room cannot be read). Only a count for the panel: the player looks for them. Re-read
        each second and at once on a pickup (pickup_sig)."""
        self.start_secret_scan()
        key = (int(time.time()), self.core.save.pickup_sig(), self.scene_key, self._treasure_room)   # per room: the
        # last room's count, memoised in the same second, was this room's first (Done, then Treasure)
        return self.core.plans.memo('treasure_count', key, self.count_treasures)

    def count_treasures(self):
        try:
            if not self.treasures:
                return None if self.scan is not None and self.scan.is_alive() else 0
            g = self.core.lv.g
            cam = self.core.find_camera()
            nat = self.core.scene.nat
            if not cam:
                return None
            if not nat.lay:
                nat.discover(cam)
            cm = self.core.lv.singleton('CatacombsManager')
            cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager') if cm else 0
            room_tr = nat.transform_of(cur) if cur else 0           # the room manager is the root of the room's objects
            if not room_tr:
                return None
            rooms = self._secret_rooms
            data = self.core.save.treasure_data()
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
        X has them on (show_treasure). Its radius is TREASURE_RING_M at the spot's distance, clamped, so it
        surrounds the item instead of covering it. One in front of the camera but off screen gets a pointer at the
        screen edge instead (edge_pointer: the camera of a room is fixed, and the Rome shop's treasure sat just past
        the right edge). Each change of what is drawn is logged, with the treasures not ringed and why."""
        try:
            if not self.treasures:
                return []
            g = self.core.lv.g
            cam = self.core.find_camera()
            nat = self.core.scene.nat
            if not cam:
                return []
            if not nat.lay:
                nat.discover(cam)
            cw, fov = self.core.scene.camera(cam)
            cm = self.core.lv.singleton('CatacombsManager')
            cur = g.ptr(cm, 'CatacombsManager', 'currentInteractionManager') if cm else 0
            room_tr = nat.transform_of(cur) if cur else 0
            if not cw or not room_tr:
                return []
            rooms = self._secret_rooms
            data = self.core.save.treasure_data()
            k = scale(h)
            focal = h / 2 / math.tan(math.radians(fov) / 2)        # px per metre at 1 m
            out, drawn, missed = [], 0, []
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
                if p and not (0 <= p[0] <= w and 0 <= p[1] <= h):
                    out += self.edge_pointer(p, w, h, k)
                if not p or not (0 <= p[0] <= w and 0 <= p[1] <= h):
                    missed.append('%s %s' % (HS.go_name(g, obj) or '%#x' % obj, 'has no position' if not pos else
                                             'is behind the camera (at %.1f, %.1f, %.1f)' % pos if not p else
                                             'is off screen at %.0f,%.0f, pointed at from the edge (at %.1f, %.1f, %.1f)'
                                             % (p[0], p[1], *pos)))
                    continue
                r = focal * TREASURE_RING_M / max(0.5, math.dist(cw[0], pos)) / k
                out += sigil_ring(p, None, k, max(TREASURE_RING_MIN, min(TREASURE_RING_MAX, r)))
                drawn += 1
            said = (drawn, tuple(m.split(' (')[0] for m in missed))     # positions jitter: log what changes
            if said != self._rings_logged:
                self._rings_logged = said
                log.debug('catacombs: %d treasure ring(s) on screen%s (camera at %.1f, %.1f, %.1f)', drawn,
                         ''.join('; not drawn: ' + m for m in missed), *cw[0])
            return out
        except Exception:
            log_once('treasure rings')
            return []

    @staticmethod
    def edge_pointer(p, w, h, k):
        """A treasure off screen at p: a gold arrow TREASURE_EDGE px inside the screen edge, on the line from the
        screen's centre to p and pointing at it, with 'Treasure' beside it on the inner side."""
        cx, cy = w / 2, h / 2
        dx, dy = p[0] - cx, p[1] - cy
        m = TREASURE_EDGE * k
        t = min((cx - m) / abs(dx) if dx else float('inf'), (cy - m) / abs(dy) if dy else float('inf'))
        x, y = cx + dx * t, cy + dy * t                                  # where the line leaves the inner frame
        n = math.hypot(dx, dy) or 1.0
        ux, uy = dx / n, dy / n
        s = 16 * k
        tip, back = (x + ux * s, y + uy * s), (x - ux * s, y - uy * s)
        left, right = (back[0] - uy * s * 0.8, back[1] + ux * s * 0.8), (back[0] + uy * s * 0.8, back[1] - ux * s * 0.8)
        arrow = [tip[0], tip[1], left[0], left[1], right[0], right[1]]
        return [('poly', arrow, P_GOLD, O.INK, max(1, int(2 * k)), ''),
                ('text', x - ux * 46 * k, y - uy * 30 * k, 'Treasure', P_GOLD, max(8, int(14 * k)))]

    def treasure_open(self, obj, data):
        """True when this treasure spot still holds something you can take (GameSave.treasureSpotData: kind 0 is empty,
        obtained is taken). A spot the save does not list yet counts as open."""
        g = self.core.lv.g
        entry = data.get(HS.go_name(g, obj) or '')
        if entry is None:
            return True
        kind, taken = entry
        if taken or kind == 0:
            return False
        if kind == TREASURE_HOLY:
            ids = [C.norm_id(i) for i in (self.core.state or {}).get('items') or [] if i]
            return C.has_holy(C.totals(self.core.cat, ids))
        return True

    def scan_secrets(self):
        """One background pass over the game heap per catacomb visit: the secret objects and the cameras (the
        camera fallback) together. Timed in the log: about 2 s for a 3 GB heap."""
        t0 = time.time()
        try:
            g = self.core.lv.g
            names = list(SECRET_CLASSES) + [TREASURE_CLASS, 'Camera', DEAL_MAKER_CLASS]
            g.find_klasses_by_name(names, full_scan=True, namespaces={'Camera': 'UnityEngine'})
            t1 = time.time()
            ks = {g.klasses[n]: n for n in names if n in g.klasses}
            res = HS.live_components(g, list(ks))
            found, treasures = [], []
            for k, objs in res.items():
                if ks[k] == 'Camera':
                    self.cameras = list(objs)
                    continue
                if ks[k] == DEAL_MAKER_CLASS:          # every room's (all are loaded at once): Shop.deal_price
                    for o in objs:
                        g.learn(o)
                    self.deal_makers = list(objs)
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
            self.found, self.treasures = found, treasures
            log.debug('secrets: %d found, %d treasure spots, in %.1fs (classes %.1fs, heap pass %.1fs): %s', len(found),
                     len(treasures), time.time() - t0, t1 - t0, time.time() - t1,
                     ', '.join(sorted({n for n, _, _ in found})) or 'none')
        except Exception:
            log.warning('secrets: scan failed after %.1fs', time.time() - t0, exc_info=True)
            self.found, self.treasures = [], []
