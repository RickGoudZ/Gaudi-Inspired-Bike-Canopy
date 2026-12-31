// Reads a part: bodies with volume, material, box; features with errors; cut list items with their properties. Changes nothing.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
public static class Cad {
    public static void Run(string[] a) {
        var sw = Sw.Connect(); int e = 0, w = 0; string f = Path.GetFullPath(a[0]);
        for (var d0 = (IModelDoc2)sw.GetFirstDocument(); d0 != null; d0 = (IModelDoc2)d0.GetNext()) Console.WriteLine("open: " + d0.GetPathName() + " | " + d0.GetTitle() + " visible " + d0.Visible);
        var act = (IModelDoc2)sw.ActiveDoc; Console.WriteLine("active: " + (act == null ? "none" : act.GetTitle()));
        var d = (IModelDoc2)sw.OpenDoc6(f, 1, 1, "", ref e, ref w); if (d == null) { Console.WriteLine("open failed " + e); return; }
        try {
            foreach (IBody2 b in (object[])((IPartDoc)d).GetBodies2(0, false)) { var m = (double[])b.GetMassProperties(7850); var x = (double[])b.GetBodyBox(); Console.WriteLine("body {0} | {2:0.000000} m3 {3:0.0} kg | {4}", b.Name, 0, m[3], m[3] * 7850, string.Join(" ", x.Select(q => (q * 1000).ToString("0")))); }
            int n = 0; for (var q = (Feature)d.FirstFeature(); q != null; q = (Feature)q.GetNextFeature()) { bool warn; int c = q.GetErrorCode2(out warn); n++; if (c != 0) Console.WriteLine("ERROR " + q.Name + " " + c); if (a.Length > 1) Console.WriteLine(q.Name + " | " + q.GetTypeName2()); 
                if (q.GetTypeName2() == "SolidBodyFolder") for (var s = (Feature)q.GetFirstSubFeature(); s != null; s = (Feature)s.GetNextSubFeature()) { var p = s.CustomPropertyManager; var names = (object[])p.GetNames(); string t = ""; if (names != null) foreach (string z in names) { string v1, v2; p.Get4(z, false, out v1, out v2); t += z + "=" + v2 + "; "; } Console.WriteLine("  cut list " + s.Name + ": " + t); } }
            Console.WriteLine(n + " features");
        } finally { sw.CloseDoc(d.GetTitle()); }
    }
}
