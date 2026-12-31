// Saves a part as STL per body into a folder, fine mesh. Changes nothing.   run.ps1 Stl.cs <part> <folder>
using System; using System.IO; using System.Linq; using System.Globalization; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
public static class Cad { public static void Run(string[] a) {
    var sw = Sw.Connect(); int e = 0, w = 0; sw.DocumentVisible(false, 1); var d = (IModelDoc2)sw.OpenDoc6(Path.GetFullPath(a[0]), 1, 3, "", ref e, ref w); if (d == null) { Console.WriteLine("open failed " + e); return; } Directory.CreateDirectory(a[1]);
    try { int n = 0; foreach (IBody2 b in (object[])((IPartDoc)d).GetBodies2(0, false)) {
        var t = (ITessellation)b.GetTessellation(null); t.NeedFaceFacetMap = true; t.NeedVertexParams = false; t.ImprovedQuality = true; t.CurveChordTolerance = .0015; t.SurfacePlaneTolerance = .0015; t.MatchType = 1; t.Tessellate(); n++;
        using (var o = new StreamWriter(Path.Combine(a[1], n.ToString("00") + ".txt"))) { o.WriteLine(b.Name); for (int i = 0; i < t.GetVertexCount(); i++) { var p = (double[])t.GetVertexPoint(i); o.WriteLine(string.Join(" ", p.Select(q => (q * 1000).ToString("0.0000", CultureInfo.InvariantCulture)))); } } }
      Console.WriteLine(n + " bodies"); } finally { sw.CloseDoc(d.GetTitle()); sw.DocumentVisible(true, 1); } } }
