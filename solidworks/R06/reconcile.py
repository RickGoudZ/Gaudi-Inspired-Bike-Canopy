from pathlib import Path
p=Path('HANDOVER.md')
s=p.read_text().replace('Single collar|168','Single collar|166').replace('Additional twin collar|42','Crown keeper collar|2|One primary panel plus an opposite upper keeper|\n|Additional twin collar|40')
s=s[:s.index('The frame has')]+'''There are **214 physical collars**. The 174 original stations comprise 166 singles, six shared positions and two stations with added crown keepers. Two of the six shared positions, the two extra keepers and 40 new twin collars cover 44 beam-separated interfaces. '''+s[s.index('Every one of'):]
s=s[:s.index('The connection register lists')]+'''The connection register groups the two keeper assemblies with the six shared collars, so filtering for Shared returns eight rows.

'''+s[s.index('## Assembly checks'):]
p.write_text(s)
PY=Path('blender.py')
PY.write_text(PY.read_text().replace('168 single','166 single').replace('Six shared collars','Six shared collars and two crown keepers').replace('42 paired','40 paired'))
