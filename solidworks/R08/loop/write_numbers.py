"""Writes the numbers of strength.json into the table and the lines of DESIGN.md. Run after strength.py."""
import json, re
S = json.load(open('strength.json'))['summary']; t = open('DESIGN.md', encoding='utf-8').read()
def put(pattern, text):
    global t
    t, n = re.subn(pattern, text, t); assert n == 1, (n, pattern)
for name, k in {'Sheet': 'sheet', 'Rim': 'rim', 'Weld of a rim corner': 'weld', 'Joint of the two rim halves': 'split', 'Joint bar in a panel': 'bar', 'Rail': 'rail', 'Bolted end of a rail': 'flange', 'Joint bar under the roof': 'joint', 'Collar': 'collar', 'Clamp': 'clamp', 'Clip': 'clip', 'Hanger': 'hanger', 'Arch tube': 'tube'}.items():
    put(r'\| ' + re.escape(name) + r' \| \d+% \|', '| %s | %.0f%% |' % (name, 100 * S[k]['highest_use']))
m, b, f, e = S['movement_mm'], S['buckling'], S['foot'], S['sheet_if_only_the_edge_grip_counts']
put(r'the steel moves up to \d+ mm and the skin up to \d+ mm', 'the steel moves up to %d mm and the skin up to %d mm' % (m['steel'], m['skin']))
put(r'buckles at \d+ times the load\. Bending from the moved shape adds \d+%', 'buckles at %.0f times the load. Bending from the moved shape adds %.0f%%' % (b['lowest_load_factor'], 100 * b['second_order'] - 100))
put(r'at most \d+ kN pull, \d+ kN press and \d+ kN sideways', 'at most %.0f kN pull, %.0f kN press and %.0f kN sideways' % (f['pull_up_kN'] + .5, f['press_down_kN'], f['sideways_kN']))
open('DESIGN.md', 'w', encoding='utf-8').write(t); print('DESIGN.md has the numbers of strength.json')
