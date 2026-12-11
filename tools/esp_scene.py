"""Scene: one frame of the level read from game memory (enemies, hazards, the player, the camera)."""
import os
import sys
import struct
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog as C  # noqa: E402
import unitynative as U  # noqa: E402
from esp_log import guarded, log_once  # noqa: E402

CAM_FOV_OFF = 0x170                 # native Camera fieldOfView (Unity 6000.2, checked against screenshots)


def num_list(g, ptr, idx):
    """element idx of an int[] / List<int> / float[] (damagePerStage-like fields)"""
    if not ptr:
        return 0
    cls = g.learn(ptr) or ''
    if cls.startswith('List'):
        vals = g.list_i32(ptr)
        return vals[min(idx, len(vals) - 1)] if vals else 0
    data, n = g.array(ptr)
    if not n:
        return 0
    at = data + 4 * min(idx, n - 1)
    return g.f32(at) if cls.startswith('Single') else g.i32(at)


class Scene:
    """Reads one frame of the level from memory."""

    def __init__(self, live, boss_names):
        self.lv = live
        self.g = live.g
        self.nat = U.Native(self.g)
        self.names = {}             # config ptr -> name
        self.extra = {}             # config ptr -> (gold, size, OpponentConfig.type)
        self.cls = {}               # enemy ptr -> class name
        self.blocks = {}            # (class, fields) -> block layout
        self.pool_cfg = {}          # OpponentPool ptr -> OpponentConfig ptr
        self.hist = {}              # enemy ptr -> (t, z)
        self.alive = set()          # enemy ptrs alive last frame: one gone from the list is read for its killing hit
        self.boss_names = boss_names
        self.fxcls = {}
        self.stage = 0

    def camera(self, cam):
        g, nat = self.g, self.nat
        cw = nat.world(nat.transform_of(cam)) if cam else None
        camnat = g.q(cam + 0x10) if cam else 0
        fov = g.f32(camnat + CAM_FOV_OFF) if camnat else 60.0
        return (cw, fov) if cw and 10 < fov < 120 else (None, None)

    def block_layout(self, cls, fields):
        """[(name, offset, struct fmt)], start, size: read several fields of one object in a single call."""
        key = (cls, tuple(fields))
        lay = self.blocks.get(key)
        if lay is None:
            offs = [(f, self.g.off(cls, f), fmt) for f, fmt in fields.items()]
            if any(o is None for _, o, _ in offs):
                return None                     # class not learned yet
            lo = min(o for _, o, _ in offs)
            hi = max(o + struct.calcsize('<' + fmt) for _, o, fmt in offs)
            lay = self.blocks[key] = ([(f, o - lo, '<' + fmt) for f, o, fmt in offs], lo, hi - lo)
        return lay

    def read_block(self, obj, lay):
        if not obj or lay is None:
            return None
        fields, lo, size = lay
        b = self.g.bytes(obj + lo, size)
        if not b:
            return None
        return {f: struct.unpack_from(fmt, b, o)[0] for f, o, fmt in fields}

    def vanished_hits(self, ptrs):
        """{ptr: OpponentBehavior.lastDamageType} for enemies alive last frame that left activeOpponents: the game
        takes a dead enemy off the list before the overlay sees its dead flag, but the object stays in its pool, so
        its last hit (the killing one) can still be read (crowd.py types the kill by it)."""
        lay = self.block_layout('OpponentBehavior', dict(lastDamageType='i'))
        out = {}
        for p in ptrs:
            v = self.read_block(p, lay)
            if v and 0 <= v['lastDamageType'] < 64:
                out[p] = v['lastDamageType']
        return out

    def read(self):
        g, lv, nat = self.g, self.lv, self.nat
        om = lv.singleton('OpponentsManager')
        cm = lv.singleton('CameraMovement')
        pm = lv.singleton('PlayerMovement')
        if not (om and cm and pm):
            return None
        ops = [p for p in g.list_ptrs(g.ptr(om, 'OpponentsManager', 'activeOpponents')) if p]
        if not nat.lay:
            for p in ops + [pm]:
                if nat.discover(p):
                    break
            if not nat.lay:
                return None
        cw, fov = self.camera(g.ptr(cm, 'CameraMovement', 'camera'))
        if not cw:
            return None
        ppos = nat.position(pm)
        now = time.time()
        enemies, dead_hits = [], {}       # dead_hits: enemy ptr -> its last hit's DamageType (crowd.py: the kill's type)
        for p in ops:
            if 'OpponentBehavior' not in g.klasses:
                g.learn(p)
            ob = (self.block_layout('OpponentBehavior', dict(dead='B', health='Q', pool='Q', slotID='i',
                                                             lastDamageType='i'))
                  or self.block_layout('OpponentBehavior', dict(dead='B', health='Q', pool='Q', slotID='i')))
            v = self.read_block(p, ob)
            if v is None:
                continue
            hit = v.get('lastDamageType')
            if v['dead']:
                if hit is not None:
                    dead_hits[p] = hit
                continue
            h, pool = v['health'], v['pool']
            if h and 'OpponentHealth' not in g.klasses:
                g.learn(h)
            if pool and 'OpponentPool' not in g.klasses:
                g.learn(pool)
            cfg = self.pool_cfg.get(pool) if pool else 0
            if cfg is None:
                cfg = self.pool_cfg[pool] = g.ptr(pool, 'OpponentPool', 'config')   # a pool keeps its config
            if cfg not in self.names:
                if cfg and 'OpponentConfig' not in g.klasses:
                    g.learn(cfg)
                self.names[cfg] = g.mstr(g.ptr(cfg, 'OpponentConfig', 'opponentName')) if cfg else '?'
                # gold per kill, width and kind (OpponentConfig.moneyGiven / size / type: OpponentType, imp 0,
                # boss 7; a bullet spends a second pierce life on anything but an imp, docs/FORMULAS.md)
                self.extra[cfg] = (g.num(cfg, 'OpponentConfig', 'moneyGiven', 'f') or 0.0,
                                   g.num(cfg, 'OpponentConfig', 'size') or 1,
                                   guarded('enemy kind', lambda: g.num(cfg, 'OpponentConfig', 'type'), None)
                                   ) if cfg else (0.0, 1, None)
            # hp, max HP and the fire / plague stack lists (crowd.py counts them) in one read; hp alone until the
            # stack fields are known
            # scar: OpponentHealth.scar (the scar counter; read as an int, a value out of range reads as None: the
            # 'scar_unread' count in crowd.py says so if the field is not an int)
            lay = (self.block_layout('OpponentHealth', dict(hp='f', maxHp='f', fireStacks='Q', plagueStacks='Q',
                                                            scar='i'))
                   or self.block_layout('OpponentHealth', dict(hp='f', maxHp='f', fireStacks='Q', plagueStacks='Q'))
                   or self.block_layout('OpponentHealth', dict(hp='f', maxHp='f')))
            hv = self.read_block(h, lay) if h else None
            hp = hv['hp'] if hv else 0
            scar = hv.get('scar') if hv else None
            if scar is not None and not 0 <= scar < 100000:
                scar = None
            if hp is None or not hp > 0:
                if hv and hit is not None:
                    dead_hits[p] = hit
                continue
            pos = nat.position(p)
            if not pos:
                continue
            prev = self.hist.get(p)
            vz = (pos[2] - prev[1]) / (now - prev[0]) if prev and now - prev[0] > 1e-3 else None
            self.hist[p] = (now, pos[2])
            name = self.names.get(cfg) or '?'
            money, size, kind = self.extra.get(cfg, (0.0, 1, None))
            cls = self.cls.get(p) or g.learn(p) or ''
            self.cls[p] = cls
            item = None
            if cls.startswith('OpponentBehavior_Priest') or name.startswith('Priest'):   # drops a gem
                if 'OpponentBehavior_Priest' not in g.klasses and cls == 'OpponentBehavior_Priest':
                    g.learn(p)
                item = C.norm_id(g.mstr(g.ptr(p, 'OpponentBehavior_Priest', 'itemID'))) or 'gem_damage'
            enemies.append(dict(ptr=p, name=name, pos=pos, hp=hp, maxhp=hv['maxHp'] or hp,
                                slot=v['slotID'], vz=vz, boss=name in self.boss_names,
                                cls=cls, money=money if 0 <= money < 1e4 else 0.0,
                                size=size if 0 < size < 6 else 1, item=item, troll=name.startswith('Troll'),
                                kind=kind if kind is not None and 0 <= kind < 16 else None,
                                dots=(hv.get('fireStacks') or 0, hv.get('plagueStacks') or 0), hit=hit,
                                scar=scar))
        alive = {e['ptr'] for e in enemies}
        dead_hits.update(self.vanished_hits(self.alive - alive - set(dead_hits) - set(ops)))
        self.alive = alive
        if len(self.hist) > 400:
            self.hist = {k: v for k, v in self.hist.items() if k in alive}
        # gates ahead with their world position
        gates = []
        lm = lv.singleton('LevelManager')
        if lm:
            for p in g.list_ptrs(g.ptr(lm, 'LevelManager', 'activeSegmentGates')):
                if not p:
                    continue
                if 'SegmentGate' not in g.klasses:
                    g.learn(p)
                if g.num(p, 'SegmentGate', 'entered', 'b'):
                    continue
                gp = nat.position(p)
                gates.append(dict(left=C.norm_id(g.mstr(g.ptr(p, 'SegmentGate', 'leftItemID'))),
                                  right=C.norm_id(g.mstr(g.ptr(p, 'SegmentGate', 'rightItemID'))),
                                  seg=g.num(p, 'SegmentGate', 'segment'), pos=gp))
        hazards = self.read_hazards(pz=ppos[2] if ppos else 0)
        bl = g.q(g.static('Player', 'activeBloodlusts'))
        bl_stacks = g.i32(bl + 0x18) if bl else 0
        return dict(t=now, cam=cw, fov=fov, player=ppos, enemies=enemies, dead_hits=dead_hits, gates=gates,
                    hazards=hazards, bl_stacks=bl_stacks if 0 <= bl_stacks < 50 else 0)

    def read_hazards(self, pz):
        """Fire on the floor (DamageZone), telegraphed arrows (FX_ArcherArrow) and instant attacks (FX_InstantAttack)
        from R.fx.activeFXs. Returns hazards in world coordinates (zone / strike boxes, drawn by hazard_shapes)."""
        g, nat = self.g, self.nat
        out = []
        try:
            fx = g.q(g.static('R', 'fx')) if g.klass('R') else 0
            if not fx:
                return out
            if 'FXManager' not in g.klasses:
                g.learn(fx)
            stage = self.stage
            for f in g.list_ptrs(g.ptr(fx, 'FXManager', 'activeFXs')):
                if not f or not g.q(f + 0x10):
                    continue
                cls = self.fxcls.get(f) or g.learn(f) or ''
                self.fxcls[f] = cls
                if cls not in ('DamageZone', 'FX_ArcherArrow', 'FX_InstantAttack'):
                    continue
                pos = nat.position(f)
                if not pos:
                    continue
                if cls == 'DamageZone':
                    # DamageZone.InRange: |dx| < actualSize and (unless checkOnlyWidth) |dz| < actualSize
                    half = g.num(f, cls, 'actualSize', 'f') or g.num(f, cls, 'size', 'f') or 0.75
                    half = half if 0.1 < half < 20 else 0.75
                    lane = g.bytes(f + g.fields(cls)['checkOnlyWidth'][0], 1) == b'\x01'
                    hole = g.bytes(f + g.fields(cls)['blackhole'][0], 1) == b'\x01'
                    dps = num_list(g, g.ptr(f, cls, 'damagePerSecondPerStage'), stage) or (0 if hole else 100)
                    tele = (g.num(f, cls, 'telegraphDuration', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                    out.append(dict(kind='zone', x0=pos[0] - half, x1=pos[0] + half,
                                    z0=pz - 2 if lane else pos[2] - half, z1=pz + 40 if lane else pos[2] + half,
                                    dps=dps if not hole else 100, start=max(0.0, tele),
                                    label='black hole' if hole else ('fire along the lane' if lane else 'fire'),
                                    pos=pos, r=half))
                elif cls == 'FX_ArcherArrow':
                    at = (g.num(f, cls, 'strikeTime', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                    rng = g.num(f, cls, 'strikeRange', 'f') or 0.8
                    if at >= 0:
                        out.append(dict(kind='strike', x0=pos[0] - rng, x1=pos[0] + rng, z0=pz - 1, z1=pz + 1, at=at,
                                        damage=num_list(g, g.ptr(f, cls, 'damagePerStage'), stage) or 100,
                                        label='arrow', pos=pos, r=rng))
                else:
                    at = (g.num(f, cls, 'telegraphDuration', 'f') or 0) - (g.num(f, cls, 't', 'f') or 0)
                    size = g.num(f, cls, 'size', 'f') or 1.0
                    length = g.num(f, cls, 'length', 'f') or 2.0
                    if at >= 0:
                        out.append(dict(kind='strike', x0=pos[0] - size / 2, x1=pos[0] + size / 2, z0=pos[2] - length / 2,
                                        z1=pos[2] + length / 2, at=at,
                                        damage=num_list(g, g.ptr(f, cls, 'damagePerStage'), stage) or 100,
                                        label='strike', pos=pos, r=size / 2))
        except Exception:
            log_once('floor hazards (fire, arrows, strikes)')
        return out
