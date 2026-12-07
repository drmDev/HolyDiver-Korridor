"""Extract KORRIDOR static game data (items, runes, shops, boss patterns) to JSON.

Read-only: parses the game's .assets files and the metadata dump (enum names).
Usage: python -I extract_catalog.py <KORRIDOR_Data dir> <dump/types.json> <out.json>
"""
import json
import struct
import sys

import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unity_assets as U  # noqa: E402


def enums(types_json):
    js = json.load(open(types_json, encoding='utf-8'))
    out = {}
    for t in js:
        if t['image'] == 'Assembly-CSharp.dll' and t['parent'] == 'System.Enum':
            out[t['type']] = {v: k for k, v in t['consts'].items()}
    return out


def read_item(r, end):
    it = {}
    it['itemName'] = r.string()
    it['bonuses'] = [(r.u('i'), r.u('f')) for _ in range(r.u('i'))]
    it['type'] = r.u('i')
    it['requirement'] = r.u('i')
    it['color'] = [round(r.u('f'), 3) for _ in range(4)]
    it['unlockable'] = bool(r.u('B'))
    it['rare'] = bool(r.u('B'))
    r.align()
    r.p += 92                      # sprite, mesh, meshOffset, meshRotation, material, mask, gateColor
    it['associatedRune'] = r.string()
    it['id'] = r.string()
    it['soundName'] = r.string()
    r.string()                     # putDownSoundName
    it['requiredTrivia'] = r.string()
    # tail: associatedLevel, [new in 1.0.13+: gemID, holy, blood], price, sellPrice, currency, offeringAmount, hash.
    # Read the last five from the END so fields added in the middle by a game update do not break the parse.
    rest = end - r.p
    assert rest >= 24 and rest % 4 == 0, (it['id'], rest)
    it['associatedLevel'] = struct.unpack_from('<i', r.b, r.p)[0]
    it['price'], it['sellPrice'], it['currency'], it['offeringAmount'], it['hash'] = \
        struct.unpack_from('<5i', r.b, end - 20)
    mid = r.b[r.p + 4:end - 20]
    if len(mid) >= 4:
        it['gemID'] = struct.unpack_from('<i', mid, 0)[0]
        it['extra'] = mid[4:].hex()            # holy / blood flags (layout not needed by the helper)
    r.p = end
    return it


def main(data_dir, types_json, out_path):
    E = enums(types_json)
    files = U.load_dir(data_dir)
    scripts = U.script_names(files)
    items, by_pid, shops, pools, enemies = [], {}, [], [], {}
    mbs = list(U.monobehaviours(files, scripts))
    for f, o, cls, name, r in mbs:
        end = o['start'] + o['size']
        if cls == 'ItemConfig':
            it = read_item(r, end)
            it['asset'] = name
            it['typeName'] = E['ItemType'].get(it['type'])
            it['requirementName'] = E['ItemRequirement'].get(it['requirement'])
            it['currencyName'] = E['Currency'].get(it['currency'])
            it['bonuses'] = [dict(type=E['BonusType'].get(t, t), amount=round(a, 4)) for t, a in it['bonuses']]
            items.append(it)
            by_pid[(f.name, o['pid'])] = it['id']
        elif cls == 'OpponentConfig':
            oname = r.string()
            r.pptr()
            r.u('i')                                    # poolingAmount
            n = r.u('i')
            hp = [r.u('i') for _ in range(n)] if 0 <= n < 64 else []
            enemies.setdefault(oname, dict(asset=name, baseHpPerStage=hp))
    for f, o, cls, name, r in mbs:
        end = o['start'] + o['size']
        if cls == 'ShopConfig':
            sh = dict(asset=name, shopName=r.string())
            sh['offeredItems'] = [by_pid.get((U.resolve_file(f, fid), pid)) for fid, pid in
                                  (r.pptr() for _ in range(r.u('i')))]
            sh['tail'] = list(struct.unpack_from('<%di' % ((end - r.p) // 4), f.b, r.p))
            shops.append(sh)
        elif cls == 'ItemPool':
            pools.append(dict(asset=name, items=[by_pid.get((U.resolve_file(f, fid), pid)) for fid, pid in
                                                 (r.pptr() for _ in range(r.u('i')))]))
    out = dict(items=items, shops=shops, pools=pools, enemies=enemies,
               enums={k: E[k] for k in ('BonusType', 'ItemType', 'GameState', 'Currency')})
    json.dump(out, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('items', len(items), 'shops', len(shops), 'pools', len(pools), 'enemies', len(enemies))


if __name__ == '__main__':
    main(*sys.argv[1:4])
