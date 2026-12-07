"""The demon's voice: the ONE most urgent piece of advice right now, said in the speech bubble over the info panel.

He only talks when there is something to act on: low HP, the gate or reroll in front of you, the shop, the gem
handover, or news about the build (it just leaned toward an archetype, committed to it, or got deeper). Otherwise he
sits on the panel and says nothing; there is no filler like "stay the course".

Every advice feature of the overlay says what it advises each frame with Voice.say(); Voice.pick() returns the most
urgent line. A line that was showing stays for at least HOLD seconds unless something more urgent comes, so a gate
coming in and out of range does not make the bubble flicker. Each change of what the demon says is logged.

Personality: each situation has a few lines in his voice (LINES). The line is picked by a hash of the situation, so
the same advice always gets the same words (no flicker, no slot-machine) while different situations vary.

The lines come from advice that is already planned once (esp.Encounter, the gate cache): the demon only chooses
which one matters most, it never re-plans.
"""
import logging
import time
import zlib
from collections import namedtuple

log = logging.getLogger('overlay')

# source -> priority: survival first, then the decision in front of you, then news about the build
PRIORITY = dict(danger=90, reroll=70, gate=60, gems=55, shop=50, news=20)
HOLD = 1.5                    # seconds a shown line stays unless something more urgent comes
NEWS_SECONDS = 7.0            # how long build news is said after the build changed

# bubble: what he says; head / sub: the plain version (logs); row: the panel row it is about (it gets an accent)
Line = namedtuple('Line', 'source prio bubble head sub mood row')

# his voice, by situation; {side}, {Side}, {n}, {gem}, {name} are filled in
LINES = {
    'danger': ("You're dying!", "Bleeding out. MOVE!", "Not yet, mortal. Dodge!"),
    'gate': ("{Side}. Trust me.", "Go {side}, mortal.", "{Side}. Obviously."),
    'gate_lesser': ("Both reek. {Side}.", "Pick your poison: {side}.", "{Side}. It hurts less."),
    'reroll': ("Reroll it. Both are trash.", "Roll again. I insist.", "Neither. Burn a die."),
    'shop_buy': ("Buy it. Now.", "Take it. You need it.", "That one. Pay up."),
    'shop_buy_many': ("Buy them all.", "Empty that shelf.", "Take them. All of them."),
    'shop_buy_reroll': ("Buy, then roll again.", "Grab it, then reroll.", "Take it. Then roll."),
    'shop_reroll': ("Roll the shop. Again.", "Junk. Reroll.", "Your gold itches. Roll."),
    'shop_done': ("Done. Get out.", "That's all. Leave.", "Nothing left. Go."),
    'shop_skip': ("Nothing here. Leave.", "Rubbish. Walk away.", "Keep your gold."),
    'gems': ("Feed him {n} {gem}.", "Give {n} {gem}. Spare the rest.", "{n} {gem}. He'll live with it."),
    'news_open': ("No build yet. Hunt a pivot.", "Shapeless. Find a pivot."),
    'news_leaning': ("I smell {name}...", "{name}? Commit.", "Leaning {name}. Seal it."),
    'news_committed': ("{name}. Now we burn.", "{name}. Feed it.", "Ahh, {name}. Delicious."),
    'news_deeper': ("{name} grows. More!", "Deeper into {name}. Good.", "{name} hungers. Feed it."),
}


def flavor(kind, key='', **fmt):
    """One of his LINES for `kind`, picked by a stable hash of (kind, key), filled with fmt."""
    lines = LINES[kind]
    text = lines[zlib.crc32(('%s|%s' % (kind, key)).encode('utf-8')) % len(lines)]
    side = fmt.get('side')
    if side:
        fmt.setdefault('Side', side[:1].upper() + side[1:])
    return text.format(**fmt)


class Voice:
    def __init__(self):
        self.lines = []
        self.current, self.since = None, 0.0

    def begin(self):
        """Start of a frame: forget what was said last frame."""
        self.lines = []

    def say(self, source, bubble, head='', sub='', mood='talk', row=None, prio=None):
        """Advice from one feature. mood 'warn' makes the demon snarl (danger); row names the panel row the line
        is about ('Pivot', 'Commit', 'Seek'), which then gets an accent."""
        self.lines.append(Line(source, PRIORITY.get(source, 0) if prio is None else prio, bubble, head, sub, mood, row))

    def pick(self, now=None):
        """The line to show this frame, or None (he stays quiet)."""
        now = time.time() if now is None else now
        best = max(self.lines, key=lambda l: l.prio) if self.lines else None     # max() keeps the first of equals
        cur = self.current
        if cur is not None:
            same = next((l for l in self.lines if l.source == cur.source), None)
            if same is not None and (best is None or best.prio <= same.prio):
                best = same                              # the same feature still talking: its latest words
            elif now - self.since < HOLD and (best is None or best.prio <= cur.prio):
                return cur                               # gone (or outranked by nothing): hold it a moment
        if best != cur:
            if best is None or cur is None or best.bubble != cur.bubble or best.source != cur.source:
                log.info('demon: %s', '%s [%s] %s%s' % (best.bubble, best.source, best.head,
                                                        (' · ' + best.sub) if best.sub else '') if best else 'quiet')
                self.since = now
            self.current = best
        return best


class BuildNews:
    """Says something when the build changes (open -> leaning -> committed, or a committed build gets deeper), for
    NEWS_SECONDS, then goes quiet. The first build seen (joining a run, a reload) is not news."""

    def __init__(self):
        self.last, self.news, self.until = None, None, 0.0

    def update(self, b, now=None):
        """b: archetypes.describe. Returns dict(bubble, head, row) while there is news, else None."""
        now = time.time() if now is None else now
        sig = (b['state'], b['name'], b.get('strength', 0)) if b else None
        if sig != self.last:
            prev, self.last = self.last, sig
            if prev is not None and sig is not None:
                self.news, self.until = news_line(prev, b), now + NEWS_SECONDS
        if self.news and now < self.until:
            return self.news
        return None


def news_line(prev, b):
    """The build news for a change from prev (state, name, strength) to b, or None (a step back is not news)."""
    rows = {lbl: txt for lbl, txt, _ in b.get('rows', ())}
    first = (lambda t: (t or '').split(' · ')[0])
    name = b['name']
    if b['state'] == 'committed':
        deeper = prev[0] == 'committed' and prev[1] == name and b.get('strength', 0) > prev[2]
        if prev[0] == 'committed' and prev[1] == name and not deeper:
            return None
        kind = 'news_deeper' if deeper else 'news_committed'
        return dict(bubble=flavor(kind, name, name=name), head='%s: seek %s' % (name, first(rows.get('Seek'))),
                    row='Seek')
    if b['state'] == 'leaning' and (prev[0] != 'leaning' or prev[1] != name):
        return dict(bubble=flavor('news_leaning', name, name=name),
                    head='Commit: %s' % first(rows.get('Commit')), row='Commit')
    if b['state'] == 'open' and prev[0] != 'open' and rows.get('Pivot'):
        return dict(bubble=flavor('news_open', name), head='Pivot: %s' % first(rows['Pivot']), row='Pivot')
    return None
