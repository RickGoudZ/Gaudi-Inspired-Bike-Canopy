"""Where every M6 stud waits while its panel comes in -> studs.json   {stud: mm beside its notch, wait}

The stud stands in the groove of the rim before the panel goes up. It waits beside the clip, and is pushed into the open notch when the panel is in place.
wait false: there is no free place beside the clip; that stud goes in through a slot of the rim when the panel is in place, and is pushed from there.
    python studs.py [panels]      after mount.py; with panels: only those are done again; check.py `mount` tries every place again
"""
import sys; ARGV = sys.argv; sys.argv = ['studs']
import check as c
from check import *


def one(k):
    out = []
    for p in c._SC[k]:
        why = Counter(); got = None; down = -up[k] * R[k][2]; s_ = np.array(p['notch'], float)
        for d in list(range(18, 60, 2)) + list(range(60, 241, 6)):
            h = c._stud(p, d)
            if h is None: got = dict(mm=d, wait=True); break
            why[h.split(',')[0]] += 1
            if 'on the way' not in h and 'coming up' not in h and 'spacer' not in h: break      # the push itself is blocked: further away is no better
        if got is None:
            for d in range(12, 2000, 2):
                m = p['solid'].translate((s_ * d).tolist())
                if any((m.translate((down * z).tolist()) ^ c._RIM[k]).volume() > 3 for z in (0, 3, 6, 10)): continue
                if c._stud(p, d, False) is None: got = dict(mm=d, wait=False)
                break
        out.append((p['id'], got, why.most_common(3)))
    return out


if __name__ == '__main__':
    with Pool(few(3), c._mount_init) as pool: r = [x for q in pool.imap(one, [k for k in ks if k in ARGV[1:]] or ks, 4) for x in q]
    lost = [(i, w) for i, g, w in r if g is None]; f_ = os.path.join(HERE, 'studs.json'); old = json.load(open(f_)) if any(k in ARGV[1:] for k in ks) else {}; new = {i for i, _, _ in r}; here = {p['id'] for p in load_parts('under') if p['kind'] == 'Screw'}
    json.dump({**{i: g for i, g in old.items() if i in here - new}, **{i: g for i, g, _ in r if g}}, open(f_, 'w'), indent=0)
    print('studs', len(r), 'wait beside the clip', sum(bool(g and g['wait']) for _, g, _ in r), 'later through a slot', sum(bool(g and not g['wait']) for _, g, _ in r), 'no way', len(lost)); [print('  ', *x) for x in lost[:30]]
    print('blocked by', Counter(w[0][0].split(' on')[0].rsplit('-', 1)[0][:30] for _, g, w in r if w and not (g and g['wait'])).most_common(10))
