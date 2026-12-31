"""Breaks things on purpose: check `mount` must see each of them.   python loop/selftest_mount.py"""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.argv = ['x']
import check as c
from check import *
c._mount_init(); say = lambda what, seen: print('%-60s %s' % (what, 'SEEN' if seen else 'MISSED'), flush=True)
def hits(k): _, ok, h = c._mount_one(k); return (not ok) or bool(h)
say('nothing changed (must be MISSED)', any(hits(k) for k in ('F046', 'C020', 'W001')))
q = dict(c._MO['F046']); c._MO['F046'] = dict(q, vector=(-np.array(q['vector'])).tolist()); say('F046 comes from the wrong side', hits('F046')); c._MO['F046'] = q
q = dict(c._MO['C020']); c._MO['C020'] = dict(q, slide=(np.array(q['slide']) + 5 * R['C020'][2]).tolist()); say('C020 slides out of its plane', hits('C020')); c._MO['C020'] = q
for at in (31, 77, 133):                                   # a 16 mm bar across the way, between two places a coarse test would look at
    q = c._MO['W001']; p = vv(c._MP['W001']).mean(0) + np.array(q['slide']) + np.array(q['vector']) * at / 500 + N['W001'][0] - N['W001'].mean(0); p = (p + vv(c._MP['W001']).mean(0) + np.array(q['slide']) + np.array(q['vector']) * at / 500) / 2
    bar = M.sphere(8., 16).translate(p.tolist()); c._H.append(('ball', bar)); c._HB = np.array([bounds(m) for _, m in c._H]); say('a 16 mm ball %d mm out on the way of W001' % at, hits('W001')); c._H.pop(); c._HB = c._HB[:-1]
late_ = min(c._MO, key=lambda k: c._MO[k]['step']); q = dict(c._MO[late_]); worst = [k for k in ks if c._MO[k]['step'] > 150 and hits(k)]; n = 0
for k in [k for k in ks if c._MO[k]['step'] < 60]:
    s0 = c._MO[k]['step']; c._MO[k]['step'] = 999; n += hits(k); c._MO[k]['step'] = s0
say('an early panel goes in last: %d of 59 are blocked' % n, n > 0)

# ---- newer rules: shims, room for the M10 bolt, studs -------------------------------------------------
import types

only = lambda name: False
class Here:                              # in place of Pool: check.mount makes its own jobs, only the chosen ones run, in this process
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def map(self, f, jobs, chunk=1): return [] if f in (c._mount_one, c._studs_of) or f.__module__ == 'clampway' else [f(j) for j in jobs if only(j[0])]
def mount_says(start):
    real, c.Pool = c.Pool, Here
    try: return [x for x in c.mount() if x.startswith(start)]
    finally: c.Pool = real

r = json.load(open(c.path('late.json')))['rails'][0]; under_ = c.P('under'); msg = r + ' has no shims'
say('nothing changed: shims (must be MISSED)', bool(mount_says(msg)))
c._parts['under'] = [p for p in under_ if p['id'] != r + '-Shim-0']; say('a shim pack of %s removed' % r, bool(mount_says(msg))); c._parts['under'] = under_

c._tool_init()
have = {p['id']: p for p in under_}; line = {q['id']: q['line'] for q in json.load(open(c.path('plan.json')))['rails']}
for p in [p for p in under_ if p['kind'] == 'FlangeBolt'][:16]:          # first bolt that is free as built
    only = lambda name, i=p['id']: name == 'way of ' + i
    if not mount_says('way of %s:' % p['id']): break
say('nothing changed: way of bolt %s (must be MISSED)' % p['id'], bool(mount_says('way of %s:' % p['id'])))
e = np.array(line[p['rail']], float); t = unit(e[1] - e[0]); at = vv(p['solid']).mean(0); w = int((at - e.mean(0)) @ t > 0); sg = 1 if w else -1
face = (vv(have['%s-Shim-%d' % (p['rail'], w)]['solid']) @ t * sg).max()                    # face of the flange on the joint, as in check.mount
mid = at + t * (sg * (face - 50) - at @ t)                                                  # 50 mm from the joint, on the side of the rail
cage = cyl(mid, t, 9., 4., 48)                                                              # a plate in the way of the bolt
S0, TB0 = c._S, c._TB; c._S = S0 + [('cage', cage)]; c._TB = np.concatenate([TB0, bounds(cage)[None]])
say('something stands where that M10 bolt goes in', bool(mount_says('way of %s:' % p['id']))); c._S, c._TB = S0, TB0

st = json.load(open(c.path('studs.json')))
studs = [q for k in ks for q in c._SC.get(k, []) if q['id'] in st and st[q['id']]['wait']]
free = lambda q: c._stud(q, st[q['id']]['mm'], True) is None

# a stud waiting right at a joint block; d in steps of 4, the steps in which check._stud pushes along the groove
blocks = defaultdict(list)
for q in c.P('rims'):
    if q['kind'] in ('Cleat', 'Pin'): blocks[q['panels'][0]].append(q)
def at_a_block():
    for q in studs:
        k = q['panels'][0]; s_ = np.array(q['notch'], float)
        for d in range(4, 241, 4):
            m = q['solid'].translate((s_ * d).tolist())
            b = next((b for b in blocks[k] if (m ^ b['solid']).volume() > 3), None)
            if b:
                if free(q): yield q, d, b
                break
tried = 0; seen = None
for q, d, b in at_a_block():
    h = c._stud(q, d); tried += 1
    if h and ('-Cleat' in h or '-Pin' in h): seen = q, d, h; break
    if tried == 20: break
say('a stud waiting right at a joint block' + (': %s at %d mm, %s' % (seen[0]['id'], seen[1], seen[2]) if seen else ' (%d places tried)' % tried), seen is not None)

# a stud so close to its clip that only the plastic spacer touches it
def by_its_clip():
    for q in studs:
        clip = q['id'].split('-Screw-')[0]
        if any(clip.startswith('Clip-' + x + '-') for x in c._LATE) or not clip.startswith('Clip-') or not free(q): continue
        own = [m for i, m in c._H if i in (clip, clip + '-' + q['panels'][0])]; s_ = np.array(q['notch'], float)
        for d in np.arange(23., 11., -1.):
            if own and all((q['solid'].translate((s_ * d).tolist()) ^ m).volume() <= 3 for m in own):      # the bare stud is clear of the clip
                h = c._stud(q, d)
                if h and h.startswith(clip) and h.endswith('on the way in'): yield q, d, h; return
tried = next(by_its_clip(), None)
say('the spacer round a waiting stud touches its clip' + (': %s at %d mm' % (tried[0]['id'], tried[1]) if tried else ''), tried is not None)

# a stud missing in studs.json (only the copy in memory)
q = next(q for q in studs if free(q)); k = q['panels'][0]; gone = (q['id'], 'no place in studs.json'); real = c.json
say('nothing changed: studs of %s (must be MISSED)' % k, gone in c._studs_of(k))
c.json = types.SimpleNamespace(load=lambda f: {i: v for i, v in real.load(f).items() if i != q['id']})
try: say('%s missing in studs.json' % q['id'], gone in c._studs_of(k))
finally: c.json = real

# ---- clamps: the back plate comes in from the side ------------------------------------------------------
import clampway as cw
cw.setup(); l = next(l for l in links[8:] if not cw.way(l)[0]); q = {p['kind']: p['solid'] for p in cw.C_[l[0]].values()}; z = unit(bounds(q['Cap']).mean(0) - bounds(q['Back']).mean(0)); say('nothing changed: clamp %s (must be MISSED)' % l[0], bool(cw.way(l)[0]))
S1, B1 = cw.S_, cw.B_; low = bounds(q['Bolt']).mean(0); low = low + z * ((vv(q['Bolt']) @ z).min() - low @ z)
def with_(m): cw.S_ = S1 + [('block', m)]; cw.B_ = np.concatenate([B1, bounds(m)[None]]); w = cw.way(l)[0]; cw.S_, cw.B_ = S1, B1; return bool(w)
say('a plate 1 mm under the bolt of clamp %s' % l[0], with_(cyl(low - z * 4, z, 200., 6., 48)))
T1 = cw.TUBES; post = cyl(low + z * 110, z, 12., 60., 24); cw.TUBES = T1 + [('post', post)]; say('a tube over the bolt head', bool(cw.way(l)[0])); cw.TUBES = T1
