// Puts parts in an assembly at exact places, from place/<name>.json (cad_rest.py, places.py). Every copy is fixed in space.
//   run.ps1 Place.cs <cad folder> <part folder> <name>      writes asm/<name>.SLDASM; fails when a part is missing or sits wrong
// A row: file (in the part folder; a part unless it ends in .SLDASM), id, R (images of the x, y, z axes), t, and may have color, box, in.
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Linq;
using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst; using J = System.Collections.Generic.Dictionary<string, object>;
public static class Cad {
    static string File_(string parts, object f) { string s = (string)f; return parts + "\\" + s + (s.EndsWith(".SLDASM") || s.EndsWith(".SLDPRT") ? "" : ".SLDPRT"); }
    public static void Run(string[] a) {
        var sw = Sw.Connect(); string dir = Path.GetFullPath(a[0]), parts = Path.GetFullPath(a[1]), name = a[2]; var j = (J)Sw.Json(dir + "\\place\\" + name + ".json"); var rows = ((object[])j["rows"]).Cast<J>().ToList(); var t = Stopwatch.StartNew(); int e = 0, w = 0;
        var need = rows.Select(r => File_(parts, r["file"])).Distinct().ToList(); var gone = need.Where(f => !File.Exists(f)).ToList();
        if (rows.Count == 0 || gone.Count > 0) throw new Exception(name + ": " + (rows.Count == 0 ? "no rows" : gone.Count + " files are missing, first " + gone[0]));
        string tpl = sw.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplateAssembly); if (string.IsNullOrEmpty(tpl)) tpl = @"C:\ProgramData\SolidWorks\SOLIDWORKS 2025\templates\Assembly.asmdot";
        sw.CommandInProgress = true; var d = (IModelDoc2)sw.NewDocument(tpl, 0, 0, 0); if (d == null) throw new Exception("no new assembly from " + tpl);
        var asm = (IAssemblyDoc)d; var view = (IModelView)d.ActiveView; if (view != null) view.EnableGraphicsUpdate = false; d.FeatureManager.EnableFeatureTree = false; d.FeatureManager.EnableFeatureTreeWindow = false; var open = new List<string>(); string mine = d.GetTitle(), fail = null;
        try {
            foreach (var f in need) {
                bool sub = f.EndsWith(".SLDASM"); int type = sub ? 2 : 1;      // read only: putting a part in an assembly may never change it
                int opt = (int)(swOpenDocOptions_e.swOpenDocOptions_Silent | swOpenDocOptions_e.swOpenDocOptions_ReadOnly); if (sub) opt |= (int)(swOpenDocOptions_e.swOpenDocOptions_OverrideDefaultLoadLightweight | swOpenDocOptions_e.swOpenDocOptions_LoadLightweight);
                sw.DocumentVisible(false, type); IModelDoc2 p; try { p = (IModelDoc2)sw.OpenDoc6(f, type, opt, "", ref e, ref w); } finally { sw.DocumentVisible(true, type); }
                if (p == null) throw new Exception(name + ": not opened " + f + " error " + e); open.Add(p.GetTitle());
            }
            sw.ActivateDoc3(mine, false, 0, ref e); int done = 0, wrong = 0, seen = 0; double worst = 0;
            for (int n = 0; n < rows.Count; n += 200) {
                var q = rows.Skip(n).Take(200).ToList(); var files = q.Select(r => File_(parts, r["file"])).ToArray(); var tr = q.SelectMany(r => Sw.D(r["R"]).Concat(Sw.D(r["t"])).Concat(new double[] { 1, 0, 0, 0 })).ToArray(); var cs = q.Select(r => "").ToArray();
                var c = asm.AddComponents3(files, tr, cs) as object[]; if (c == null) { Console.WriteLine("block " + n + " not added"); continue; }
                for (int i = 0; i < c.Length; i++) { var k = c[i] as IComponent2; if (k == null) { wrong++; continue; } done++; if (q[i].ContainsKey("color")) k.MaterialPropertyValues = Sw.D(q[i]["color"]);
                    var is_ = (double[])k.Transform2.ArrayData; var R = Sw.D(q[i]["R"]); var T = Sw.D(q[i]["t"]); bool bad = Enumerable.Range(0, 9).Any(z => Math.Abs(is_[z] - R[z]) > 1e-6) || Enumerable.Range(0, 3).Any(z => Math.Abs(is_[9 + z] - T[z]) > 1e-5);
                    if (q[i].ContainsKey("box") || q[i].ContainsKey("in")) { var b = k.GetBox(false, false) as double[];
                        if (b == null) bad = true; else {
                            if (q[i].ContainsKey("box")) { var x = Sw.D(q[i]["box"]); double off = Enumerable.Range(0, 3).Max(z => Math.Abs((b[z] + b[z + 3]) / 2 - (x[z] + x[z + 3]) / 2)); worst = Math.Max(worst, off); seen++; if (off > .030 || Enumerable.Range(0, 3).Any(z => x[z] < b[z] - .002 || x[z + 3] > b[z + 3] + .002)) bad = true; }
                            if (q[i].ContainsKey("in")) { seen++; foreach (object o in (object[])q[i]["in"]) { var x = Sw.D(o); if (Enumerable.Range(0, 3).Any(z => x[z] < b[z] - .002 || x[z] > b[z + 3] + .002)) bad = true; } } } }
                    if (bad && wrong++ < 5) Console.WriteLine("WRONG PLACE " + q[i]["id"]); }
            }
            d.ClearSelection2(true); foreach (object o in (asm.GetComponents(true) as object[]) ?? new object[0]) ((IComponent2)o).Select4(true, null, false); asm.FixComponent(); d.ClearSelection2(true);
            Directory.CreateDirectory(dir + "\\asm"); bool ok = d.Extension.SaveAs(dir + "\\asm\\" + name + ".SLDASM", 0, 1, null, ref e, ref w); mine = d.GetTitle();
            var s = string.Format("{0} saved={1} placed={2} of {3} wrong={4} boxes measured={5} middle off by at most {6:0.0000} mm, seconds={7:0}", name, ok, done, rows.Count, wrong, seen, worst * 1000, t.Elapsed.TotalSeconds); Console.WriteLine(s);
            if (!ok || done != rows.Count || wrong > 0) fail = s;
        } finally { d.FeatureManager.EnableFeatureTree = true; d.FeatureManager.EnableFeatureTreeWindow = true; if (view != null) view.EnableGraphicsUpdate = true; sw.CommandInProgress = false; sw.CloseDoc(mine); foreach (var p in open) sw.CloseDoc(p); }
        if (fail != null) throw new Exception(fail);
    }
}
// The box of GetBox is rough: at round or turned parts up to 20 mm too large on one side. So here the true box must lie inside it, and that only finds gross mistakes; cad_check.py measures every body afterwards.
