"""Shop and setting-out files for the supports, and the mounting list -> make/   (after under.py, mount.py, studs.py and `cad_rest.py Joints "Clips and hangers"`)

    joints.csv     every joint star: middle, foot on the canopy tube, and each arm with its bar, its cut length and its end point
    tubes.csv      the canopy tubes: number, size, which end is first
    rails.csv      supports under the skin: tube, length, ends, on which joint each end stands, turn of the flanges
    clips.csv      every clip: its type (step/<type>.step: z is the axis of the rail, zero lies on that axis), its place along the rail and its turn
    hangers.csv    every hanger: the same, on its canopy tube
    clamps.csv     every seam clamp: its place on the bars of both panels (bars.csv), its pieces (clamps.dxf), its bolt
    clips.dxf      flat plates of the clips and hangers
    flanges.dxf    flanges and shims of the bolted rails, with their holes
    fasteners.csv  bolts, nuts, studs, pins: what, how many, how tight, how locked
    mount.csv      step by step: panel, from which side, which way it slides, where its studs wait
A turn is clockwise when you look from the first end to the last end; 0 is up, and round an upright tube 0 is the x axis of the roof.
Places are in mm in the axes of the roof: x across, y along, z up, 0 at the middle of the roof on the ground.
"""
import re
from fabricate import *
from cad_step import write_step, SW
from cad_rest import middle
SHIM = 3.


def write(name, head, rows):
    with open(os.path.join(MAKE, name), 'w', newline='', encoding='utf-8') as f: w = csv.writer(f); w.writerow(head); w.writerows(rows)
    print(name, len(rows))


xyz = lambda p: ' '.join('%.1f' % x for x in p)


def turn(axis, d):
    """Turn of direction d round an axis in degrees, clockwise when you look along the axis. 0 is up. Round an upright tube 0 is the x axis of the roof."""
    t = unit(np.array(axis, float)); z = np.array([1., 0, 0]) if abs(t[2]) > .97 else np.array([0, 0, 1.]); u = unit(z - t * (z @ t)); d = d - t * (d @ t); return float(np.degrees(np.arctan2(d @ np.cross(t, u), d @ u)) % 360)


def on_tube(j, p):
    """(mm along the middle line of tube j from its first foot, direction of the tube there, point on the middle line)"""
    l = lines[j]; i = int(trees[j].query(p)[1]); a = np.r_[0, np.cumsum(norm(np.diff(l, axis=0), axis=1))]; t = unit(l[min(i + 2, len(l) - 1)] - l[max(i - 2, 0)]); return a[i] + (p - l[i]) @ t, t, l[i] + t * ((p - l[i]) @ t)


def main():
    und = load_parts('under'); have = {p['id']: p for p in und}; plan = {r['id']: r for r in json.load(open(os.path.join(HERE, 'plan.json')))['rails']}; late = json.load(open(os.path.join(HERE, 'late.json')))['rails']
    kind_ = {r['id']: r['file'] for r in json.load(open(os.path.join(HERE, 'cad', 'place', 'Clips and hangers.json')))['rows']}; ends = {(r, w): v for r, w, *v in json.load(open(os.path.join(HERE, 'under.json')))['ends']}
    def span(i):
        e = np.array(plan[i]['line'], float); t = unit(e[1] - e[0]); m = have[i]['solid']; v = vv(m); u = v @ t; mid = vv(m.trim_by_plane(t.tolist(), float(u.mean() - 20)).trim_by_plane((-t).tolist(), -float(u.mean() + 20))).mean(0); c = mid - t * (mid @ t); return t, c, u.min(), u.max()
    S_ = {i: span(i) for i in plan}
    # ---- joints
    rows = []
    for p in sorted((p for p in und if p['kind'] == 'Node'), key=lambda p: p['id']):
        arms = [(r, w, v) for (r, w), v in ends.items() if v[1] == p['id']]; hub = np.array(p['hub'], float); big = max(plan[r]['bar'] for r, *_ in arms); m = p['solid'].volume() / 1e9 * DENSITY['steel']
        if 'tube' in p:
            j = p['tube'] - 1; a, t, x = on_tube(j, hub); f = x + unit(hub - x) * rads[j]
            rows.append([p['id'], '%.2f' % m, xyz(hub), 'stem to tube %02d' % p['tube'], '%.0f' % (1.3 * big), '%.1f' % norm(hub - f), 'curved foot 4 mm fillet all round, %.0f mm along the tube, turned %.1f deg' % (a, turn(t, f - x)), xyz(f)])
        for r, w, v in sorted(arms):
            t, c, u0, u1 = S_[r]; g = r in late; e = c + t * ((u1 + SHIM * g) if w else (u0 - SHIM * g)); sg = t if w else -t; k = e + sg * (48 if g else 6)      # straight piece behind a flange, so that the nuts have room
            rows.append([p['id'], '%.2f' % m, xyz(hub), 'arm to %s, %s end' % (r, 'last' if w else 'first'), '%g' % plan[r]['bar'], ('%.1f + bend + %.1f' % (48, norm(hub - k))) if g else '%.1f' % norm(hub - k), 'flange 10 mm, bar through its bore, welded on the face and ground flat' if g else 'round cap 6 mm, welded on the rail' + (', bar meets it from the side' if np.degrees(np.arccos(np.clip(unit(hub - e) @ sg, -1, 1))) > 45 else ''), xyz(e)])
    write('joints.csv', ['joint', 'mass kg', 'middle x y z', 'bar', 'bar diameter mm', 'length from the middle mm', 'end', 'end point x y z'], rows)
    # ---- clips and hangers: each type in the frame of its tube: z is the axis of the tube, x the mark
    os.makedirs(os.path.join(MAKE, 'step'), exist_ok=True); [os.remove(os.path.join(MAKE, 'step', f)) for f in os.listdir(os.path.join(MAKE, 'step'))]
    place = {r['id']: r for r in json.load(open(os.path.join(HERE, 'cad', 'place', 'Clips and hangers.json')))['rows']}; Rm = lambda i: SW.T @ np.array(place[i]['R']).reshape(3, 3).T @ SW; first = {}; D = Dxf(); drawn = set(); tables = {}
    D.place((-22, 0, 22, 20), 'WING of every clip and hanger, 4 mm S355'); w = s.box(-22, 0, 22, 20) - s.box(-30, 6.6, -7, 13.4) - s.Point(-7, 10).buffer(3.4, 24); D.ring('CUT', w)
    D.place((-54, -54, 54, 54), 'FOOT of a hanger, 6 mm S355, rolled to the tube: 68 mm round, 108 mm with two wings'); D.circle('CUT', (0, 0), 34.); D.circle('CUT', (0, 0), 54.)
    for kind in ('Clip', 'Hanger'):
        rows = []
        for p in sorted((p for p in und if p['kind'] == kind), key=lambda p: p['id']):
            ty = kind_[p['id']]; at = np.array(p['at']); ax = unit(np.array(p['axis'])); R_ = Rm(p['id'])
            if ty not in first:                                # the first one of a type gives the frame
                x = np.array(p['foot']) if 'foot' in p else middle(p['solid']) - at; x = unit(x - ax * (x @ ax)); F = np.array([x, np.cross(ax, x), ax]).T; first[ty] = R_.T @ F, R_.T @ (at - middle(p['solid']))
                g = p['solid'].translate((-at).tolist()).transform(np.c_[SW.T @ F.T, np.zeros(3)]); write_step(os.path.join(MAKE, 'step', ty + '.step'), [(ty, g)])
                for n, q in enumerate(q for q in p['plates'] if q):
                    v = np.array(q[1]) - at; c = F[:, 2]; e1 = unit(v[int(norm(v - v[0], axis=1).argmax())] - v[0]); nn = np.linalg.svd(v - v.mean(0), full_matrices=False)[2][2]; e2 = np.cross(nn, e1); g2 = s.Polygon(np.c_[v @ e1, v @ e2]).buffer(0); D.place(g2.bounds, '%s web %d, %g mm S355' % (ty, n + 1, q[0])); D.ring('CUT', g2)
            F0, off = first[ty]; F = R_ @ F0; o = middle(p['solid']) + R_ @ off
            if kind == 'Clip':
                t, c, u0, u1 = S_[p['rail']]; miss = norm((o - c) - t * ((o - c) @ t)); rows.append([p['id'], ty, p['rail'], '%.1f' % (o @ t - u0), '%.1f' % turn(t, F[:, 0]), 'last' if F[:, 2] @ t > 0 else 'first', ' '.join(p['panels'])])
            else:
                j = p['tube'] - 1; a, t, c = on_tube(j, o); miss = norm(o - c); rows.append([p['id'], ty, '%02d' % (j + 1), '%.1f' % a, '%.1f' % turn(t, F[:, 0]), 'last' if F[:, 2] @ t > 0 else 'first', ' '.join(p['panels']), xyz(o + F[:, 0] * rads[j])])
            assert miss < 2 and abs(abs(F[:, 2] @ t) - 1) < .002, (p['id'], miss, F[:, 2] @ t)
        tables[kind] = rows
    say = ['type (make/step)', '%s', 'mm to the zero of the type, %s', 'turn deg of its x axis', 'its z axis looks to the ... end', 'panels']
    write('clips.csv', ['clip'] + [q % w if '%s' in q else q for q, w in zip(say, ('', 'rail', 'from the first end of the rail, a flange included', '', '', ''))], tables['Clip'])
    write('hangers.csv', ['hanger'] + [q % w if '%s' in q else q for q, w in zip(say, ('', 'canopy tube', 'along its middle line from its first end', '', '', ''))] + ['middle of the foot on the tube x y z'], tables['Hanger']); D.save('clips.dxf')
    # ---- tubes and rails
    arches = json.load(open(os.path.join(HERE, '..', 'R05', 'arches_declustered.json'))); at_ = lambda q: np.array(q)[[0, 2, 1]] * [1000, -1000, 1000]; bends = []
    for j, (a, l) in enumerate(zip(arches, lines)):
        tot = 0
        for n, q in enumerate(a['arcs']):
            p0, p1, p2 = (at_(q[w]) for w in ('start', 'mid', 'end')); r_ = q['radius'] * 1000; arc = 2 * r_ * np.arcsin(norm(p2 - p0) / 2 / r_); tot += arc
            assert min(norm(l - p, axis=1).min() for p in (p0, p1, p2)) < 12, (j, n); bends.append(['%02d' % (j + 1), n + 1, a['size'], '%.0f' % r_, '%.0f' % arc, '%.2f' % np.degrees(arc / r_), xyz(p0), xyz(p1), xyz(p2)])
        assert norm(l[0] - at_(a['arcs'][0]['start'])) < 1 and abs(tot - norm(np.diff(l, axis=0), axis=1).sum()) < 5, (j, tot)
    write('bends.csv', ['canopy tube', 'arc', 'tube', 'radius of the middle line mm', 'length of the arc mm', 'angle of the arc deg', 'start x y z', 'middle x y z', 'end x y z'], bends)
    write('tubes.csv', ['canopy tube', 'diameter mm', 'length mm', 'first end x y z', 'last end x y z'], [['%02d' % (j + 1), '%.1f' % (2 * rads[j]), '%.0f' % norm(np.diff(l, axis=0), axis=1).sum(), xyz(l[0]), xyz(l[-1])] for j, l in enumerate(lines)]); rows = []
    for i in plan:
        t, c, u0, u1 = S_[i]; g = i in late; fl = []
        for w in (0, 1) if g else ():
            b = np.mean([middle(have['%s-Bolt-%d-%d' % (i, w, z)]['solid']) for z in range(4)], 0); fl.append('%.1f' % turn(t, -(b - c)))
        rows.append([i, plan[i]['size'], '%.1f' % (u1 - u0 - 20 * g), 'flanges 10 mm, bolted' if g else 'caps 6 mm, welded', ends[i, 0][1], xyz(c + t * u0), ends[i, 1][1], xyz(c + t * u1), *(fl or ['', ''])])
    write('rails.csv', ['rail', 'tube', 'length of the tube mm', 'ends', 'first end stands on', 'first end x y z', 'last end stands on', 'last end x y z', 'turn deg of the flange side without a bolt, first end', 'last end'], rows)
    # ---- flanges and shims
    D = Dxf(); seen = defaultdict(list)
    for i in late:
        t, c, u0, u1 = S_[i]; q = plan[i]; seen[q['size'], q['bar']].append(i)
    for (size, bar), who in sorted(seen.items()):
        i = who[0]; sh = have[i + '-Shim-0']['solid']; t = S_[i][0]; low = vv(sh).mean(0); e = np.array(plan[i]['line'], float); dn = unit(low - S_[i][1] - t * ((low - S_[i][1]) @ t)); y = np.cross(t, dn); m = trans(sh, np.zeros(3), y, dn, t) if False else None
        u = lambda c_: np.c_[c_ @ y, c_ @ dn]; A = np.array([y, dn, np.cross(y, dn)]); w = sh.transform(np.c_[A, np.zeros(3)]).project(); g = s.Polygon(max((np.asarray(z) for z in w.to_polygons()), key=lambda z: abs(s.Polygon(z).area))); holes = [s.Polygon(z).centroid for z in w.to_polygons() if abs(s.Polygon(z).area) < 200]
        for part, n in (('flange 10 mm S355, on the joint, bore %g for the bar' % bar, 2 * len(who)), ('flange 10 mm S355, on the rail %s' % size, 2 * len(who)), ('shims for %s, steel, per end 1 of each: 0.5 1 1.5 mm' % size, 6 * len(who))):
            D.place(g.bounds, '%d x %s' % (n, part)); D.ring('CUT', g); mid = g.centroid if False else s.Point(*(u(S_[i][1][None])[0]))
            for h in holes: D.circle('DRILL_11', (h.x, h.y), 5.5)
            if 'joint' in part: D.circle('DRILL_BAR', (mid.x, mid.y), bar / 2 + .2)
    D.save('flanges.dxf'); print('flange sizes', {a: len(b) for a, b in seen.items()})
    # ---- seam clamps: place along the bars of both panels, type of each piece, bolt, and the profile of every type
    mk = json.load(open(os.path.join(OUT, 'make.json'))); room = json.load(open(os.path.join(OUT, 'clampway.json'))); typ = {r['id']: r['file'] for r in json.load(open(os.path.join(HERE, 'cad', 'place', 'Clamps.json')))['rows']}; C = defaultdict(list); rows = []; D = Dxf(); done = set(); sizes = Counter(); first_y = {}; Rc = {r['id']: r['R'] for r in json.load(open(os.path.join(HERE, 'cad', 'place', 'Clamps.json')))['rows']}; turned = lambda i: SW.T @ np.array(Rc[i]).reshape(3, 3).T @ SW
    for p in load_parts('clamps'): C[p['link']].append(p)
    ISO = [16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120]; PEAK = {3: 2., 4: 2.8, 5: 3.5, 6: 4., 8: 5.3, 10: 6.4}
    def how(key, k, l):
        w, x, q = room[key]['path'][0]; w = str(w)
        if w.startswith('before'): return 'against the rims, taped there, before %s goes up (mount.csv)' % w.split()[-1]
        if not w.startswith('waits'): return 'from the side, when both panels are in'
        if 'after' in w: return 'lay it in after %s, before %s; it waits %.1f mm low, taped to the rim' % (w.split()[-1], next(i for i in (k, l) if i != w.split()[-1]), q)
        if 'under' in w: return 'before the panels: tape it on the rail, %d mm further under %s, %.0f mm low' % (x, w.split()[-1], q)
        return 'before the panels: tape it on the rail, %.1f mm low' % (1.5 * q)
    rim_ = {p['panels'][0]: p['solid'] for p in load_parts('rims') if p['kind'] == 'Rim'}; edge_ = {}
    def outline(i):      # the edge of a panel seen square to it
        if i not in edge_: edge_[i] = max((s.Polygon(np.asarray(q)) for q in rim_[i].transform(np.c_[R[i], -R[i] @ np.array(N[i].mean(0))]).project().to_polygons()), key=lambda a: a.area).exterior
        return edge_[i]
    pad_side = lambda P_, key, i, c, y: np.sign(np.mean([(vv(p['solid']).mean(0) - c) @ y for p in P_ if p['kind'] == 'Pad' and '-%s-' % i in p['id'].replace(key, '')]))
    for key, k, l, frac, size in links:
        d = int(size[1:]); by = {p['id'].replace(key + '-', ''): p for p in C[key]}; bolt = next(p for p in C[key] if p['kind'] == 'Bolt'); cap = next(p for p in C[key] if p['kind'] == 'Cap'); v = vv(bolt['solid']); c = v.mean(0); z = np.linalg.svd(v - c, full_matrices=False)[2][0]; z = z * np.sign(z @ (vv(cap['solid']).mean(0) - vv(next(p for p in C[key] if p['kind'] == 'Back')['solid']).mean(0)))
        u = np.cross(R[k][2], R[l][2]); t = unit(direct[k, l][1] - direct[k, l][0]); t = unit(u) if norm(u) > 1e-7 and abs(unit(u) @ t) > .999 else unit(t - z * (t @ z)); y = np.cross(z, t); L = np.ptp(v @ z) - .66 * d; free = room[key]['room']; at = []
        for i in (k, l):
            x = local(i, c[None])[0][:2]; m = mk[i]['bars']; j = min(m, key=lambda b: s.LineString(m[b]['plan'][:2]).distance(s.Point(x))); q = np.array(m[j]['plan'], float); at += [i, 'R%d' % (int(j) + 1), '%.1f' % ((x - q[0]) @ unit(q[1] - q[0]))]
        stock = next(x for x in ISO if x >= L - .05 * d - .5); saw = '' if stock <= L + min(free - 2, 6) else '%.1f' % L; sizes[size, stock] += 1
        for p in C[key]:
            f = typ[p['id']]
            if f in done or p['kind'] == 'Bolt': continue
            done.add(f); A = np.array([y, z, np.cross(y, z)]); m = p['solid'].transform(np.c_[A, -A @ c]); b = bounds(m); w = b[1][2] - b[0][2]; g = [s.Polygon(q).buffer(0) for q in m.slice(float(b[1][2] - 3)).to_polygons()] if False else [s.Polygon(np.asarray(q)).buffer(0) for q in m.transform(np.c_[np.eye(3), [0, 0, 0]]).slice(float(b[1][2] - 3)).to_polygons()]
            g = max(g, key=lambda q: q.area); hole = p['kind'] in ('Cap', 'Back', 'Bed'); D.place(g.bounds, '%s: profile, %.0f mm wide%s, %s' % (f, w, ', hole %.1f mm in the middle at x = 0' % ({'Bed': d}.get(p['kind'], d + .7)) if hole else ', x = 0 is the middle of the bolt of this first clamp', p['material'] if p['kind'] in ('Cap', 'Back') else 'EPDM')); D.ring('PROFILE', g, 1.)
            first_y[f] = turned(p['id']).T @ y; D.poly('HOLE_AXIS', [(0, g.bounds[1] - 5), (0, g.bounds[3] + 5)], False)
        pad = lambda side, i: typ[next(p['id'] for p in C[key] if p['kind'] == 'Pad' and side in p['id'] and '-%s-' % i in p['id'].replace(key, ''))]
        one_ = {q_: next(p for p in C[key] if p['kind'] == q_) for q_ in ('Cap', 'Back', 'Bed')}; s_l = pad_side(C[key], key, l, c, y); assert s_l * pad_side(C[key], key, k, c, y) < 0; to = [l if turned(p['id']) @ first_y[typ[p['id']]] @ y * s_l > 0 else k for p in one_.values()]
        far = []
        for side, i in (('Top', k), ('Bottom', k), ('Top', l), ('Bottom', l)):      # where the pad sits, on the face it touches: from the edge of the rim, or from the end of the back plate
            p = next(p for p in C[key] if p['kind'] == 'Pad' and side in p['id'] and '-%s-' % i in p['id'].replace(key, '')); n = R[i][2]; h = -n * np.sign(n @ z); e = unit(np.cross(n, t)); m = vv(p['solid']); e = e * np.sign(e @ (m.mean(0) - c)); f = (m @ h).max(); m = m[abs(m @ h - f) < .15]
            if side == 'Bottom': q = vv(one_['Back']['solid']); q = q[abs(q @ h - f) < .15]; assert len(q), p['id']; far.append('%.1f' % ((q @ e).max() - (m @ e).max()))
            else:
                x = R[i][:2] @ (c - np.array(N[i].mean(0))); d2 = unit(R[i][:2] @ e); cut = [np.array(q.coords[0]) for q in s.get_parts(s.LineString([x - d2 * 60, x + d2 * 200]).intersection(outline(i))) if not q.is_empty]; q = min(cut, key=lambda a: norm(a - x)); far.append('%.1f' % ((m @ e).min() - c @ e - (q - x) @ d2))
        rows.append([key, *at, typ[cap['id']], typ[next(p['id'] for p in C[key] if p['kind'] == 'Back')], typ[next(p['id'] for p in C[key] if p['kind'] == 'Bed')], pad('Top', k), pad('Bottom', k), pad('Top', l), pad('Bottom', l), size, stock, saw, '%.0f' % free if free < 60 else 'free', how(key, k, l), *to, *far])
    write('clamps.csv', ['clamp', 'panel', 'bar', 'mm from the start of the bar', 'other panel', 'its bar', 'mm from the start of that bar', 'cap (clamps.dxf)', 'back plate with press nut', 'rubber bed', 'top pad', 'bottom pad', 'top pad of the other panel', 'its bottom pad', 'bolt', 'length to buy mm', 'saw to mm', 'free room under the bolt mm', 'back plate', '+x of the cap profile looks to', '+x of the back plate profile', '+x of the bed profile', 'top pad: mm from the edge of the rim', 'bottom pad: mm from the end of the back plate', 'top pad of the other panel: mm from the edge of its rim', 'its bottom pad: mm from the other end of the back plate'], rows); D.save('clamps.dxf'); print('clamp bolts', dict(sizes), 'sawn', sum(bool(r[16]) for r in rows))
    # ---- fasteners
    n = Counter(p['kind'] for g in ('under', 'clamps', 'rims') for p in load_parts(g))
    write('fasteners.csv', ['what', 'number', 'standard', 'locked by', 'tightened to'], [
        ['M6 stud A4-70, 17 mm long, glued 7 mm deep in the T-nut of tnut.dxf', n['Screw'], 'thread to ISO 4026, T-nut milled from A4 bar', 'threadlocker, high strength, in the T-nut', 'hand tight'],
        ['M6 flange nut A4, all-metal lock nut', n['Screw'], 'ISO 7044 / DIN 6927', 'its own thread', '6 Nm'], ['M10 x 35 bolt 8.8, zinc flake', n['FlangeBolt'], 'ISO 4017', 'locking patch, DIN 267-28', '40 Nm, 16 mm socket on the head'],
        ['M10 weld nut 8, on the back of the joint flange; keep paint out of the thread', n['FlangeBolt'], 'DIN 929', 'welded in the shop', ''], ['M10 small washer 18 x 1.6, zinc flake', n['FlangeBolt'], 'ISO 7092', '', ''],
        *[['clamp bolt %s x %d A4-70, hexagon head' % q, m, 'ISO 4017 (thread to the head)' if q[1] <= {'M3': 30, 'M5': 50, 'M6': 60, 'M8': 80}[q[0]] else 'as DIN 933, longer than the ISO 4017 list: special order, or threaded rod with a nut as head', 'locking patch, DIN 267-28', 'from above, until the cap just rests on its bed, then %s more; saw length in clamps.csv' % {'M3': '5/8 turn', 'M5': '3/8 turn', 'M6': '1/3 turn', 'M8': '1/4 turn'}[q[0]]] for q, m in sorted(sizes.items())],
        *[['press nut %s, stainless, pressed into the under side of the back plate' % q, m, 'self-clinching nut for 4 mm aluminium', 'pressed in', ''] for q, m in sorted(Counter(l[4] for l in links).items())], ['plastic spacer round a waiting stud, 6 mm thick, 16 mm across, open on one side: pull it off when the stud is at its notch (used again)', n['Screw'], '', '', 'nut finger tight'], ['spring pin 6 x 20 A2', n['Pin'], 'ISO 8752', 'its own spring', 'flush']])
    D = Dxf(); D.place((-11, -6.5, 11, 6.5), 'T-NUT from above: head 22 x 13 x 5, neck 22 x 8 x 5, thread M6 through'); D.poly('CUT', [(-11, -6.5), (11, -6.5), (11, 6.5), (-11, 6.5)]); D.poly('NECK', [(-11, -4), (11, -4), (11, 4), (-11, 4)]); D.circle('M6', (0, 0), 3.)
    D.place((-6.5, -5, 6.5, 5), 'T-NUT from the end'); D.poly('CUT', [(-6.5, 5), (-6.5, 0), (-4, 0), (-4, -5), (4, -5), (4, 0), (6.5, 0), (6.5, 5)]); D.place((-8, -8, 8, 8), 'STUD SPACER, plastic 6 mm thick, clips on from the side'); D.ring('CUT', s.Point(0, 0).buffer(8, 32) - s.Point(0, 0).buffer(3.1, 32) - s.box(-2.7, 0, 2.7, 9)); D.save('tnut.dxf')
    # ---- mounting list
    mo = json.load(open(os.path.join(HERE, 'mount.json'))); st = json.load(open(os.path.join(HERE, 'studs.json'))); sc = defaultdict(list)
    for p in und:
        if p['kind'] == 'Screw': sc[p['panels'][0]].append(p['id'])
    def beside(k, i):      # which way along the bar the stud waits
        p = have[i]; m = mk[k]['bars']; x = local(k, vv(p['solid']).mean(0)[None])[0][:2]; d = R[k][:2] @ (np.array(p['notch'], float) * np.sign(st[i]['mm'] or 1)); j = min(m, key=lambda b: (abs(unit(np.array(m[b]['plan'][1]) - np.array(m[b]['plan'][0])) @ unit(d)) < .9, s.LineString(m[b]['plan'][:2]).distance(s.Point(x)))); q = np.array(m[j]['plan'], float)
        return '%s of R%d' % ('end' if (q[1] - q[0]) @ d > 0 else 'start', int(j) + 1)
    rows = [[mo[k]['step'], k, 'above' if mo[k]['side'] > 0 else 'below', xyz(-np.array(mo[k]['vector'])), xyz(-np.array(mo[k]['slide'])), '; '.join('%s: %s' % (re.sub('-Screw.*', '', i), '%d mm beside its notch, towards the %s' % (abs(st[i]['mm']), beside(k, i)) if st[i]['wait'] else 'put in through the slot %d mm away when the panel is in' % st[i]['mm']) for i in sorted(sc[k]) if i in st)] for k in sorted(mo, key=lambda k: mo[k]['step'])]
    rows += [[len(ks) + 1 + n, i, 'below', '', '', 'shims 3 mm and 4 M10 bolts at each end'] for n, i in enumerate(late)]; write('mount.csv', ['step', 'part', 'comes from', 'way in x y z', 'last slide x y z', 'studs'], rows)


if __name__ == '__main__': main()
