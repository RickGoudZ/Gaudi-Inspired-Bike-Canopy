"""Turns the notch of every stud that found no way in (loop/studs.log). A stud that was turned already is turned back and listed."""
import json, re
L = json.load(open('late.json')); T = set(L['turn']); lost = [l.split()[0] for l in open('loop/studs.log') if l.startswith('   ')]; again = [i for i in lost if i in T]
for i in lost: T ^= {i}
L['turn'] = sorted(T); json.dump(L, open('late.json', 'w'), indent=1); print(' '.join(sorted({i.rsplit('-', 1)[1] for i in lost}))); print('were turned before:', again)
