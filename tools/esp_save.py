"""The game's save as the overlay reads it (never written): the rune pool (banned, favored), the unique objects
picked up and used, the trivia unlocked and the treasure spots taken. Every read is cached: the overlay asks every
frame and each id is a string read from game memory."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402
import decisions as DEC  # noqa: E402


class Save:
    """Reads of the game's SaveFile (static Data.saveFile) for the overlay core `core` (its lv, plans and run state)."""

    def __init__(self, core):
        self.core = core
        self._td, self._td_t, self._td_sig = {}, 0, None

    def save_file(self):
        """The game's SaveFile object, 0 when there is none yet."""
        g = self.core.lv.g
        return g.q(g.static('Data', 'saveFile'))

    def pickup_sig(self):
        """What a pickup changes, from the run state read every frame (items, gold, marks, rerolls, teeth): the
        cached reads refresh the moment it changes."""
        st = self.core.state or {}
        return (len(st.get('items') or ()), st.get('gold'), st.get('marks'), st.get('rerolls'), st.get('teeth'))

    def rune_pool_state(self):
        """(unlocked, banned, favored item ids) from the save: what decides the rune pool on gates. Read at most
        once a second."""
        return self.core.plans.memo('rune_pool_state', int(time.time()), self.read_rune_pool_state)

    def read_rune_pool_state(self):
        g = self.core.lv.g
        sf = self.save_file()
        unlocked = g.list_str(g.ptr(sf, 'SaveFile', 'unlockedItems')) if sf else []
        gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0

        def ids_of(field):
            return [C.norm_id(x) for x in g.list_str(g.ptr(gs, 'GameSave', field))] if gs else []
        banned, favored = ids_of('bannedItems'), ids_of('favoredItems')
        DEC.note_pool(banned, favored)                       # a favor or ban the player just did resolves its record
        return unlocked, banned, favored

    def ints(self, field):
        """A list of ints from the save file as a set (usedUniqueObjects, obtainedUniqueObjects), cached for a second
        or until a pickup changes the run state: every secret object asks every frame."""
        def read():
            g = self.core.lv.g
            sf = self.save_file()
            return set(g.list_i32(g.ptr(sf, 'SaveFile', field))) if sf else set()
        return self.core.plans.memo('save_ints_' + field, (int(time.time()), self.pickup_sig()), read)

    def unlocked_trivia(self):
        """Trivia ids already in the player's book (SaveFile.unlockedTrivia: kept across runs)."""
        g = self.core.lv.g
        sf = self.save_file()
        return set(g.list_str(g.ptr(sf, 'SaveFile', 'unlockedTrivia')) or []) if sf else set()

    def treasure_data(self):
        """GameSave.treasureSpotData as {spot GameObject name: (treasure kind, obtained)}. Re-read when a pickup changed
        the run state (pickup_sig), else every 2 s (a pickup that changes none of it, like a lore page)."""
        now, sig = time.time(), self.pickup_sig()
        if now - self._td_t > 2 or sig != self._td_sig:
            g = self.core.lv.g
            sf = self.save_file()
            gs = g.ptr(sf, 'SaveFile', 'currentGameSave') if sf else 0
            out = {}
            for p in g.list_ptrs(g.ptr(gs, 'GameSave', 'treasureSpotData')) if gs else []:
                c = g.learn(p)
                out[g.mstr(g.ptr(p, c, 'uniqueID'))] = (g.num(p, c, 'treasure'), bool(g.num(p, c, 'obtained', 'b')))
            self._td, self._td_t, self._td_sig = out, now, sig
        return self._td
