// The rails under the skin as real weldments: one 3D sketch and one structural member feature per tube size, every tube named after its rail.
//   run.ps1 Rails.cs <cad folder>        reads rails.json, writes asm/Rails.SLDPRT
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Linq; using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst; using J = System.Collections.Generic.Dictionary<string, object>;
public static class Cad {
    static IModelDoc2 d;
    static List<IBody2> Bodies() { var b = ((IPartDoc)d).GetBodies2(0, false) as object[]; return b == null ? new List<IBody2>() : b.Cast<IBody2>().ToList(); }
    static double[] Mass(IBody2 b) { return (double[])b.GetMassProperties(7850); }
    static double[] Dark = { .14, .19, .21, .5, 1, .4, .35, 0, 0 };      // as the tubes (cad_rest.py LOOK steel)
    public static void Run(string[] a) {
        var sw = Sw.Connect(); string dir = Path.GetFullPath(a[0]); var rails = ((object[])Sw.Json(dir + "\\rails.json")).Cast<J>().ToList(); var t = Stopwatch.StartNew();
        string profile = @"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\weldment profiles\BSI\chs.sldlfp"; int snap = (int)swUserPreferenceToggle_e.swSketchInference; bool was = sw.GetUserPreferenceToggle(snap); sw.SetUserPreferenceToggle(snap, false); sw.CommandInProgress = true;
        d = (IModelDoc2)sw.NewDocument(sw.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart), 0, 0, 0); if (d == null) { sw.SetUserPreferenceToggle(snap, was); sw.CommandInProgress = false; throw new Exception("no new part"); } var fm = d.FeatureManager; var sk = d.SketchManager; var view = (IModelView)d.ActiveView; if (view != null) view.EnableGraphicsUpdate = false;
        try {
            if (!Sw.SetMaterial(d, Sw.STEEL)) throw new Exception("no steel"); bool first = true; double worst = 0;
            foreach (var g in rails.GroupBy(r => (string)r["size"]).OrderBy(g => g.Key)) {
                d.ClearSelection2(true); sk.Insert3DSketch(true); sk.AddToDB = true; sk.DisplayWhenAdded = false; var seg = new List<object>();
                foreach (var r in g) { var p = Sw.D(r["a"]); var q = Sw.D(r["b"]); seg.Add(sk.CreateLine(p[0], p[1], p[2], q[0], q[1], q[2])); }
                sk.AddToDB = false; sk.DisplayWhenAdded = true; sk.Insert3DSketch(true); ((Feature)d.FeatureByPositionReverse(0)).Name = "Middle lines " + g.Key; if (first) { fm.InsertWeldmentFeature(); first = false; }
                var groups = seg.Select(x => { var u = fm.CreateStructuralMemberGroup(); u.Segments = new[] { new DispatchWrapper(x) }; u.ApplyCornerTreatment = false; return new DispatchWrapper(u); }).ToArray(); d.ClearSelection2(true);
                var f = fm.InsertStructuralWeldment5(profile, (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false, groups, g.Key); if (f == null) throw new Exception("no weldment for " + g.Key); f.Name = "Rails " + g.Key;
            }
            var left = Bodies(); int bad = left.Count == rails.Count ? 0 : 1; Console.WriteLine("bodies " + left.Count + " of " + rails.Count);
            foreach (var r in rails) {
                var p = Sw.D(r["a"]); var q = Sw.D(r["b"]); var c = p.Zip(q, (x, y) => (x + y) / 2).ToArray(); Func<IBody2, double> off = b => { var m = Mass(b); return Math.Sqrt(Enumerable.Range(0, 3).Sum(i => (m[i] - c[i]) * (m[i] - c[i]))); };
                var best = left.OrderBy(off).First(); double v = Mass(best)[3] * 1e9 / Convert.ToDouble(r["volume"]) - 1; worst = Math.Max(worst, Math.Abs(v)); if (off(best) > 2e-4 || Math.Abs(v) > .002) { bad++; Console.WriteLine("WRONG " + r["id"] + " off " + off(best) * 1000 + " mm, volume " + v); } left.Remove(best); best.Name = (string)r["id"];
            }
            int err = 0; for (var f = (Feature)d.FirstFeature(); f != null; f = (Feature)f.GetNextFeature()) { bool w; if (f.GetErrorCode2(out w) != 0) { err++; Console.WriteLine("ERROR " + f.Name); } }
            d.MaterialPropertyValues = Dark; Directory.CreateDirectory(dir + "\\asm"); int e = 0, w2 = 0; bool ok = d.Extension.SaveAs(dir + "\\asm\\Rails.SLDPRT", 0, 1, null, ref e, ref w2); Console.WriteLine("saved " + ok + " errors " + err + " worst volume " + worst.ToString("0.00000") + " seconds " + t.Elapsed.TotalSeconds.ToString("0"));
            if (!ok || err > 0 || bad > 0) throw new Exception("rails: saved " + ok + ", feature errors " + err + ", wrong rails " + bad);
        } finally { if (view != null) view.EnableGraphicsUpdate = true; sw.CloseDoc(d.GetTitle()); sw.SetUserPreferenceToggle(snap, was); sw.CommandInProgress = false; }
    }
}
