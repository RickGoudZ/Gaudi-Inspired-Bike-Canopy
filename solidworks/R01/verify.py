import ezdxf,numpy as np,shapely as s
d=ezdxf.readfile('F045.dxf')
d.layers.add('NOTICES',color=8)
for i in d.modelspace().query('MTEXT'):i.dxf.layer='NOTICES'
d.saveas('F045-checked.dxf')
d=ezdxf.readfile('F045-checked.dxf')
lines=[s.LineString([list(i.dxf.start)[:2],list(i.dxf.end)[:2]]) for i in d.modelspace() if i.dxf.layer=='0']
q=s.line_merge(s.MultiLineString(lines))
p=s.Polygon(np.loadtxt('blank.txt')*1000)
assert len(lines)==4 and q.is_ring and d.units==4 and q.hausdorff_distance(p.exterior)<.001 and abs(q.length-p.length)<.001 and len(d.modelspace())==6
print('F045 mm 4 unique edges 1 closed ring 0 holes, extents',q.bounds,'lengths',[i.length for i in lines],'max deviation',q.hausdorff_distance(p.exterior))
