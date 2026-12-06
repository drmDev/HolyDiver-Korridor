"""Dev-only (NOT shipped, WRITES game memory): a run starts with 3 Rosaries (trinket_revive) in total.

Best guess, unverified in the game: the player's stats are summed from GameSave.itemIDs when a level loads, and a used
Rosary is taken out of that list. So the Rosaries are appended to itemIDs once per run, between rooms (never during
play), and what the game consumes stays consumed: 3 in total, not 3 per level. Appending reuses the string object of
the Rosary's own ItemConfig.ItemId and needs spare room in the list's backing array (it cannot grow the array).
"""
import struct
import threading
import time

import heapscan as HS

ITEM = 'trinket_revive'
TOTAL = 3


def owned(items):
    """How many Rosaries the build holds (ids carry suffixes such as '-rome1')."""
    return sum(1 for i in items or [] if isinstance(i, str) and i.split('-')[0] == ITEM)


def wanted(items, granted, started, state):
    """Rosaries to add now: only once per run, with the run going, and not while playing a level."""
    if granted or not started or state == 'play':
        return 0
    return max(0, TOTAL - owned(items))


def append_ptr(g, list_obj, ptr, n=1):
    """Append the managed string `ptr` n times to a List<string>. Returns how many fit (no growing)."""
    if not list_obj or not ptr:
        return 0
    arr, size = g.q(list_obj + 0x10), g.i32(list_obj + 0x18)
    _, cap = g.array(arr)
    room = max(0, min(n, cap - size))
    for k in range(room):
        g.pm.write_bytes(arr + 0x20 + 8 * (size + k), struct.pack('<Q', ptr), 8)
    if room:
        g.pm.write_int(list_obj + 0x18, size + room)                    # _size
        g.pm.write_int(list_obj + 0x1C, g.i32(list_obj + 0x1C) + 1)     # _version
    return room


class Rosary:
    """Finds the Rosary's id string once (background heap scan), then tops the run up to TOTAL."""

    def __init__(self, game_getter, log=lambda s: None):
        self.game = game_getter
        self.log = log
        self.ptr = 0
        self.scan = None
        self.granted = False
        self.note = ''
        self.retry_at = 0.0
        self.extra = 0                                            # Rosaries asked for with the hotkey
        self.scan_retry_at = 0.0

    def find_string(self):
        g = self.game()
        g.find_klasses_by_name(['ItemConfig'], full_scan=True)
        k = g.klasses.get('ItemConfig')
        if not k:
            return
        for obj in HS.find_instances(g, [k]).get(k, []):
            p = g.ptr(obj, 'ItemConfig', 'ItemId')
            if p and g.mstr(p) == ITEM:
                self.ptr = p
                return

    def request(self, n=3):
        """Hotkey: n more Rosaries on top of the per-run top-up (added as soon as the item is located)."""
        self.extra += n

    def locate(self):
        """None once the Rosary's id string is known, otherwise a status line (a scan runs in the background)."""
        if self.ptr:
            return None
        if self.scan is None:
            self.scan = threading.Thread(target=self.safe_find, daemon=True)
            self.scan.start()
        if self.scan.is_alive():
            return 'Rosary: looking for the item in game memory…'
        if time.time() > self.scan_retry_at:                      # scan finished without finding it: try again later
            self.scan_retry_at = time.time() + 30
            self.scan = None
        return 'Rosary: item not found in memory (retrying)'

    def step(self, st):
        """Call every tick with the live state; returns a short status line."""
        if not st.get('started'):
            self.granted = False                                  # next run gets its own Rosaries
            return ''
        auto = wanted(st.get('items'), self.granted, st.get('started'), st.get('state'))
        if not auto and not self.extra:
            self.granted = self.granted or owned(st.get('items')) >= TOTAL
            return self.note
        status = self.locate()
        if status:
            return status
        if time.time() < self.retry_at:
            return self.note
        g = self.game()
        sf = g.q(g.static('Data', 'saveFile'))
        gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0
        lst = g.ptr(gs, 'GameSave', 'itemIDs') if gs else 0
        need = auto + self.extra
        added = append_ptr(g, lst, self.ptr, need)
        self.log('rosary: needed %d (%d auto + %d hotkey), added %d' % (need, auto, self.extra, added))
        self.granted = self.granted or (auto > 0 and added >= auto)
        self.extra = max(0, self.extra - max(0, added - auto))
        if added == need:
            self.note = 'Rosary: +%d' % added + (' (takes effect when the next level loads)' if st.get('state') == 'play' else '')
        else:
            self.note = 'Rosary: no room in the item list (added %d of %d)' % (added, need)
            self.retry_at = time.time() + 5
        return self.note

    def safe_find(self):
        try:
            self.find_string()
        except Exception as ex:
            self.log('rosary scan failed: %s' % ex)
