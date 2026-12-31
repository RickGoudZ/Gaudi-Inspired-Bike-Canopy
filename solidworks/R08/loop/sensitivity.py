"""The strength sum again with other guesses for what is not known: rubber half and twice as stiff, rubber ten times stiffer square to the panel only, feet fixed instead of pinned.
Changes no result file. Writes loop/sensitivity.txt.   python loop/sensitivity.py"""
import sys, os, json, tempfile, io, contextlib
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); os.chdir(here); sys.path.insert(0, os.getcwd())
src = open('strength.py', encoding='utf-8').read(); tmp = tempfile.mkdtemp().replace('\\', '/'); lines = []
CASES = {'rubber half as stiff': [('PAD = 285.', 'PAD = 142.'), ('SEAT = 2100.', 'SEAT = 1050.'), ('[1100, 1100, 3400,', '[550, 550, 1700,')],
         'rubber twice as stiff': [('PAD = 285.', 'PAD = 570.'), ('SEAT = 2100.', 'SEAT = 4200.'), ('[1100, 1100, 3400,', '[2200, 2200, 6800,')],
         'rubber stuck and hard': [('SEAT = 2100.', 'SEAT = 5300.')], 'feet fixed': [('pinned=True', 'pinned=False')]}
for name, change in CASES.items():
    t = src.replace("os.path.join(HERE, 'strength.json')", repr(tmp + '/s.json')).replace("os.path.join(HERE, 'strength.csv')", repr(tmp + '/s.csv'))
    for a, b in change: assert t.count(a) == 1, a; t = t.replace(a, b)
    out = io.StringIO(); sys.argv = ['strength.py', '--quiet']
    with contextlib.redirect_stdout(out):
        try: exec(compile(t, 'strength.py', 'exec'), {'__name__': '__main__', '__file__': 'strength.py'})
        except SystemExit: pass
    S = json.load(open(tmp + '/s.json'))['summary']; row = '%-24s' % name + ', '.join('%s %.0f%%' % (k, 100 * v['highest_use']) for k, v in S.items() if 'number' in v)
    lines += [row] + ['    ' + q for q in out.getvalue().splitlines() if q.startswith('OVER')]; print('\n'.join(lines[-1 - sum(q.startswith('OVER') for q in out.getvalue().splitlines()):]), flush=True)
open('loop/sensitivity.txt', 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
