// One native SolidWorks part per panel, from cad/panels/<panel>.json (cad_export.py).
//   run.ps1 Panel.cs <cad folder> <panel> [panel ...]        writes cad/parts/Panel <id>.SLDPRT and a line in cad/panels.log
// Tree: sketch of the outer edges -> weldment of the rim extrusion -> corner blocks -> holes -> screws, cleats, joint bars, sheets, gasket.
using System; using System.Collections.Generic; using System.Diagnostics; using System.Globalization; using System.IO; using System.Linq; using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
using J = System.Collections.Generic.Dictionary<string, object>;
public class Cad {
    static ISldWorks sw; static IModelDoc2 d; static IFeatureManager fm; static ISketchManager sk; static string dir;
    static object[] A(object o) { return (object[])o; }
    static double N(object o) { return Convert.ToDouble(o); }
    static Feature Last() { return (Feature)d.FeatureByPositionReverse(0); }
    static List<IBody2> Bodies() { var b = ((IPartDoc)d).GetBodies2((int)swBodyType_e.swSolidBody, false) as object[]; return b == null ? new List<IBody2>() : b.Cast<IBody2>().ToList(); }

    static void Sketch(string name, Action draw) {
        d.ClearSelection2(true); d.Extension.SelectByID2("Front Plane", "PLANE", 0, 0, 0, false, 0, null, 0); sk.InsertSketch(true); sk.AddToDB = true; sk.DisplayWhenAdded = false;
        draw(); sk.AddToDB = false; sk.DisplayWhenAdded = true;
    }
    static void Loops(object[] loops) {
        foreach (var o in loops) { var l = A(o);
            if (!(l[0] is object[])) { sk.CreateCircleByRadius(N(l[0]) / 1000, N(l[1]) / 1000, 0, N(l[2]) / 1000); continue; }
            var p = l.Select(q => A(q).Select(N).ToArray()).ToArray();
            for (int i = 0; i < p.Length; i++) { var q = p[(i + 1) % p.Length]; sk.CreateLine(p[i][0] / 1000, p[i][1] / 1000, 0, q[0] / 1000, q[1] / 1000, 0); }
        } }
    // extrude the open sketch from z0 to z1; scope: the bodies it joins, null = a new body
    static Feature Extrude(double z0, double z1, IEnumerable<IBody2> scope, string name) {
        d.ClearSelection2(false); bool merge = scope != null;
        var skf = Last(); d.ClearSelection2(true); 
        if (sk.ActiveSketch != null) { sk.InsertSketch(true); skf = Last(); }
        skf.Select2(false, 0);
        if (merge) { var sel = (ISelectionMgr)d.SelectionManager; var data = (SelectData)sel.CreateSelectData(); data.Mark = 8; foreach (var b in scope) b.Select2(true, data); }
        var f = fm.FeatureExtrusion3(true, false, false, 0, 0, (z1 - z0) / 1000, 0, false, false, false, false, 0, 0, false, false, false, false, merge, merge, false, (int)swStartConditions_e.swStartOffset, Math.Abs(z0) / 1000, z0 < 0);
        if (f == null) throw new Exception("extrude failed: " + name); f.Name = name; return f;
    }
    static Feature Cut(double z0, double z1, string name) {
        sk.InsertSketch(true); var skf = Last(); skf.Select2(false, 0);
        var f = fm.FeatureCut4(true, false, true, 0, 0, (z1 - z0) / 1000, 0, false, false, false, false, 0, 0, false, false, false, false, false, true, true, true, true, false, (int)swStartConditions_e.swStartOffset, Math.Abs(z0) / 1000, z0 < 0, false);
        if (f == null) throw new Exception("cut failed: " + name); f.Name = name; return f;
    }
    // round pin or hole of 6 mm in the mid-plane: centre, direction into the panel, from and to along it
    static void Pin(double[] q, double from, double to, bool cut, string name) {
        double half = (to - from) / 2, mid = (to + from) / 2, x = (q[0] + q[2] * mid) / 1000, y = (q[1] + q[3] * mid) / 1000, u = q[2] * half / 1000, v = q[3] * half / 1000, a = -q[3] * .003, b = q[2] * .003;
        Sketch("", () => { sk.CreateCenterLine(x - u, y - v, 0, x + u, y + v, 0); sk.CreateLine(x - u, y - v, 0, x + u, y + v, 0); sk.CreateLine(x + u, y + v, 0, x + u + a, y + v + b, 0); sk.CreateLine(x + u + a, y + v + b, 0, x - u + a, y - v + b, 0); sk.CreateLine(x - u + a, y - v + b, 0, x - u, y - v, 0); });
        if (!cut) { sk.InsertSketch(true); Last().Select2(false, 0); }
        var f = fm.FeatureRevolve2(true, true, false, cut, false, false, 0, 0, 2 * Math.PI, 0, false, false, .01, .01, 0, 0, 0, cut, true, true);
        if (f == null) throw new Exception("revolve failed: " + name); f.Name = name;
    }
    static HashSet<string> known = new HashSet<string>();
    static List<IBody2> New() { var n = Bodies().Where(b => !known.Contains(b.Name)).ToList(); return n; }
    static void Keep(IEnumerable<IBody2> bs, string name, string material) {
        int i = 0; var l = bs.ToList(); foreach (var b in l) { i++; try { b.Name = l.Count == 1 ? name : name + " " + i; } catch { } known.Add(b.Name); if (material != null) { b.MaterialPropertyValues2 = Look(material); } }
    }
    static void Stack(object[] layers, string name, string material) {          // one body (or a few loose pieces) from its layers
        int i = 0; List<IBody2> mine = null;
        foreach (var o in layers) { var l = A(o); Sketch(name, () => Loops(A(l[2]))); Extrude(N(l[0]), N(l[1]), mine, layers.Length == 1 ? name : name + " layer " + (++i)); mine = New(); }
        Keep(New(), name, material);
    }
    static double[] Look(string m) { return m.StartsWith("PC") ? new[] { .80, .90, .93, .5, 1, .4, .35, .55, 0 } : m == "Rubber" ? new[] { .07, .08, .09, .5, 1, .2, .2, 0, 0 } : m.StartsWith("AISI") ? new[] { .45, .48, .52, .5, 1, .5, .4, 0, 0 } : new[] { .72, .75, .78, .5, 1, .5, .4, 0, 0 }; }
    static readonly Dictionary<string, string> MAT = new Dictionary<string, string> { { "aluminium", "6063-T6" }, { "stainless", "AISI 304" }, { "polycarbonate sheet 16", "PC High Viscosity" }, { "EPDM", "Rubber" } };

    static string Build(string id) {
        var t = Stopwatch.StartNew(); var r = (J)Sw.Json(dir + "\\panels\\" + id + ".json"); known.Clear();
        d = (IModelDoc2)sw.NewDocument(sw.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart), 0, 0, 0); fm = d.FeatureManager; sk = d.SketchManager;
        var view = (IModelView)d.ActiveView; if (view != null) view.EnableGraphicsUpdate = false; fm.EnableFeatureTree = false; fm.EnableFeatureTreeWindow = false;
        try {
            // rim: outer edge lines, then the extrusion along them with mitred corners
            var chains = A(r["chains"]).Select(c => A(c).Select(p => A(p).Select(N).ToArray()).ToArray()).ToArray(); var segs = new List<List<object>>();
            Sketch("Outer edge", () => { foreach (var c in chains) { var l = new List<object>(); for (int i = 0; i + 1 < c.Length; i++) l.Add(sk.CreateLine(c[i][0] / 1000, c[i][1] / 1000, 0, c[i + 1][0] / 1000, c[i + 1][1] / 1000, 0)); segs.Add(l); } });
            sk.InsertSketch(true); Last().Name = "Outer edge of the panel"; fm.InsertWeldmentFeature();
            var groups = segs.Select(l => { var g = fm.CreateStructuralMemberGroup(); g.Segments = l.Select(x => new DispatchWrapper(x)).ToArray(); g.ApplyCornerTreatment = true; g.CornerTreatmentType = (int)swSolidworksWeldmentEndCondOptions_e.swEndConditionMiter; g.Angle = ANGLE; g.MirrorProfile = MIRROR; g.MirrorProfileAxis = AXIS; return new DispatchWrapper(g); }).ToArray();
            d.ClearSelection2(true); var w = fm.InsertStructuralWeldment5(dir + "\\profiles\\Rim 47x25.sldlfp", (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false, groups, "");
            if (w == null) throw new Exception("rim weldment failed"); w.Name = "Rim 47x25"; Keep(New(), "Rim bar", MAT["aluminium"]);
            int n = 0; foreach (var c in A(r["clips"])) { var q = (J)c; if (A(q["cut"]).Length == 0 || A(A(q["cut"])[0]).Length == 0) continue; n++; Sketch("", () => Loops(A(A(q["cut"])[0]))); Cut(-20, 20, "Cut off point " + n); if (A(q["plate"]).Length > 0) Stack(A(q["plate"]), "Closing plate " + n, MAT["aluminium"]); }
            n = 0; foreach (var b in A(r["blocks"])) Stack(A(b), "Corner block " + (++n), MAT["aluminium"]);
            var mill = (J)r["mill"]; Sketch("", () => Loops(A(mill["pockets"]))); Cut(-13, 10.5, "Pockets for joint blocks");
            if (A(mill["entries"]).Length > 0) { Sketch("", () => Loops(A(mill["entries"]))); Cut(-13, -9, "Entry slots for T-nuts"); }
            Sketch("", () => Loops(A(mill["drains"]))); Cut(-13, -10, "Drain holes"); known = new HashSet<string>(Bodies().Select(b => b.Name));
            Sketch("", () => Loops(A(mill["blocks"]))); Extrude(-12.5, 10.3, null, "Joint blocks"); Keep(New(), "Joint block", MAT["aluminium"]);
            n = 0; foreach (var o in A(mill["pins"])) { var q = A(o).Select(N).ToArray(); Pin(q, -15, 10.2, true, "Pin hole " + (++n)); } known = new HashSet<string>(Bodies().Select(b => b.Name));
            n = 0; foreach (var o in A(mill["pins"])) { var q = A(o).Select(N).ToArray(); Pin(q, -9.8, 9.8, false, "Spring pin " + (++n)); Keep(New(), "Spring pin " + n, MAT["stainless"]); }
            foreach (var p in A(r["parts"]).Cast<J>()) if (A(p["layers"]).Length > 0) Stack(A(p["layers"]), ((string)p["id"]).Substring(id.Length + 1), MAT[(string)p["material"]]);
            if (Sw.BodyMaterials(d, Sw.PanelMaterial) < 0) throw new Exception("materials missing");
            // measure
            double got = Bodies().Sum(b => ((double[])b.GetMassProperties(1000))[3]) * 1e9, want = N(r["rim_volume"]) + A(r["parts"]).Cast<J>().Sum(p => N(p["volume"]));
            double rim = Bodies().Where(b => b.Name.StartsWith("Rim") || b.Name.StartsWith("Corner") || b.Name.StartsWith("Closing")).Sum(b => ((double[])b.GetMassProperties(1000))[3]) * 1e9;
            int err = 0; for (var f = (Feature)d.FirstFeature(); f != null; f = (Feature)f.GetNextFeature()) { bool warn; if (f.GetErrorCode2(out warn) != 0) err++; }
            fm.EnableFeatureTree = true; fm.EnableFeatureTreeWindow = true; if (view != null) view.EnableGraphicsUpdate = true;
            Directory.CreateDirectory(dir + "\\parts"); int e = 0, q2 = 0; string file = dir + "\\parts\\Panel " + id + ".SLDPRT"; bool ok = d.Extension.SaveAs(file, 0, 1, null, ref e, ref q2);
            return string.Format(CultureInfo.InvariantCulture, "{0} saved={1} bodies={2} errors={3} volume={4:0} of {5:0} ({6:0.000}%) rim={7:0} of {8:0} seconds={9:0.0}", id, ok, Bodies().Count, err, got, want, 100 * got / want, rim, N(r["rim_volume"]), t.Elapsed.TotalSeconds);
        } finally { fm.EnableFeatureTree = true; fm.EnableFeatureTreeWindow = true; if (KEEP == false) sw.CloseDoc(d.GetTitle()); }
    }
    static double ANGLE = 0; static bool MIRROR = false; static int AXIS = 0; static bool KEEP = false;
    public static void Run(string[] a) {
        sw = Sw.Connect(); dir = Path.GetFullPath(a[0]); var names = new List<string>();
        foreach (var x in a.Skip(1)) { if (x.StartsWith("angle=")) ANGLE = double.Parse(x.Substring(6)) * Math.PI / 180; else if (x.StartsWith("mirror=")) { MIRROR = true; AXIS = int.Parse(x.Substring(7)); } else if (x == "keep") KEEP = true; else names.Add(x); }
        sw.CommandInProgress = true; int snap = (int)swUserPreferenceToggle_e.swSketchInference; bool was = sw.GetUserPreferenceToggle(snap); sw.SetUserPreferenceToggle(snap, false);
        try { foreach (var id in names) { string s; try { s = Build(id); } catch (Exception x) { s = id + " FAILED " + x.Message; } Console.WriteLine(s); File.AppendAllText(dir + "\\panels.log", s + "\r\n"); } }
        finally { sw.SetUserPreferenceToggle(snap, was); sw.CommandInProgress = false; }
    }
}
