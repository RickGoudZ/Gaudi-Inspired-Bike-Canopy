// What really is in an assembly, for cad_check.py. Opens it read-only and saves nothing.
//   run.ps1 Dump.cs "<assembly .SLDASM>" <out .json>
// Every component, down to its bodies: name, file, material, volume, centre of mass, tight box, second moments and some corner
// points, all in mm and in the axes of the opened assembly (open the top one, so these are its axes). Mass properties are read
// once per part file and configuration, then moved with the transform of each component.
using System; using System.Collections.Generic; using System.Diagnostics; using System.Globalization; using System.IO; using System.Linq; using System.Text;
using System.Web.Script.Serialization; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;

public static class Cad {
    const int POINTS = 60;
    class Body { public IBody2 b; public string name, material; public double volume; public double[] com; public double[] c; public List<double[]> points, corners; public Dictionary<string, double[]> boxes = new Dictionary<string, double[]>(); }
    static readonly Dictionary<string, List<Body>> cache = new Dictionary<string, List<Body>>(StringComparer.OrdinalIgnoreCase);
    static readonly HashSet<string> seenDoc = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    static readonly List<string> errors = new List<string>();
    static readonly JavaScriptSerializer js = new JavaScriptSerializer();
    static bool calibrated; static int[] at = { 0, 1, 2 }; static double[] sign = { 1, 1, 1 }; static double[] probe = new double[12];

    // SolidWorks does not say which sign and order its products of inertia have. So measure them on a temporary body of known shape:
    // a long thin cylinder along (1,2,3), away from the origin. Its true products are positive and stand as xy : xz : yz = 2 : 3 : 6.
    static void Calibrate(ISldWorks sw) {
        try {
            double n = Math.Sqrt(14), r = .05, h = 1; var mod = (IModeler)sw.GetModeler();
            var body = (IBody2)mod.CreateBodyFromCyl(new double[] { .5, .3, .2, 1 / n, 2 / n, 3 / n, r, h });
            probe = (double[])body.GetMassProperties(1);
            var order = Enumerable.Range(0, 3).OrderBy(i => Math.Abs(probe[9 + i])).ToArray();   // smallest is xy, then xz, then yz
            double k = Math.PI * r * r * h * (h * h / 12 - r * r / 4) / 14; double[] want = { 2 * k, 3 * k, 6 * k };
            calibrated = true;
            for (int i = 0; i < 3; i++) { at[i] = order[i]; sign[i] = Math.Sign(probe[9 + order[i]]); if (Math.Abs(Math.Abs(probe[9 + order[i]]) / want[i] - 1) > .02) calibrated = false; }
        } catch (Exception x) { calibrated = false; errors.Add("calibration of the products of inertia failed: " + x.Message); }
    }

    static void FeatureErrors(IModelDoc2 m, string file) {
        if (!seenDoc.Add(file)) return;
        for (var f = (Feature)m.FirstFeature(); f != null; f = (Feature)f.GetNextFeature()) {
            One(f, file);
            for (var s = (Feature)f.GetFirstSubFeature(); s != null; s = (Feature)s.GetNextSubFeature()) One(s, file);
        }
    }
    static void One(Feature f, string file) {
        bool warn; int code = f.GetErrorCode2(out warn);
        if (code != 0) errors.Add((warn ? "warning " : "error ") + Path.GetFileName(file) + ": " + f.Name + " code " + code);
    }

    static List<Body> Part(IModelDoc2 m, string key) {
        List<Body> list; if (cache.TryGetValue(key, out list)) return list;
        list = new List<Body>(); var part = (IPartDoc)m; string db; string whole = Sw.Named(m);
        var all = part.GetBodies2((int)swBodyType_e.swSolidBody, false) as object[];
        foreach (IBody2 b in all ?? new object[0]) {
            var x = new Body { b = b, name = b.Name }; string own = b.GetMaterialPropertyName(((Configuration)m.GetActiveConfiguration()).Name, out db); x.material = string.IsNullOrEmpty(own) ? whole : own;
            var p = (double[])b.GetMassProperties(1);                        // density 1: moments are those of the volume
            x.volume = p[3] * 1e9; x.com = new[] { p[0] * 1000, p[1] * 1000, p[2] * 1000 };
            double ix = p[6] * 1e15, iy = p[7] * 1e15, iz = p[8] * 1e15;
            x.c = new[] { (iy + iz - ix) / 2, (ix + iz - iy) / 2, (ix + iy - iz) / 2, sign[0] * p[9 + at[0]] * 1e15, sign[1] * p[9 + at[1]] * 1e15, sign[2] * p[9 + at[2]] * 1e15 };
            // Points of the body from its surface mesh: that holds every corner, also points on round faces, and reads 7 times faster than corner by corner.
            var mesh = (ITessellation)b.GetTessellation(null); mesh.NeedVertexNormal = false; mesh.NeedVertexParams = false; mesh.NeedFaceFacetMap = false; mesh.ImprovedQuality = false;
            if (!mesh.Tessellate()) errors.Add("error " + key + ": no mesh of " + x.name);
            var seen = new HashSet<string>(); x.corners = new List<double[]>(); int many = mesh.GetVertexCount();
            for (int i = 0; i < many; i++) { var q = (double[])mesh.GetVertexPoint(i); if (seen.Add(Math.Round(q[0], 7) + " " + Math.Round(q[1], 7) + " " + Math.Round(q[2], 7))) x.corners.Add(q); }
            x.points = new List<double[]>(); int take = Math.Min(POINTS, x.corners.Count); for (int i = 0; i < take; i++) { var q = x.corners[(int)((long)i * x.corners.Count / take)]; x.points.Add(new[] { q[0] * 1000, q[1] * 1000, q[2] * 1000 }); }
            list.Add(x);
        }
        var rest = part.GetBodies2((int)swBodyType_e.swSheetBody, false) as object[];
        if (rest != null && rest.Length > 0) errors.Add("error " + key + ": " + rest.Length + " surface bodies");
        cache[key] = list; return list;
    }

    // tight box in assembly axes: the furthest points of the body along the assembly axes, seen from the part
    static double[] Box(Body x, double[] a, double s) {
        string key = string.Join(",", a.Take(9).Select(v => Math.Round(v, 7).ToString("R", CultureInfo.InvariantCulture))); double[] e;
        if (!x.boxes.TryGetValue(key, out e)) {
            e = new double[6];
            for (int i = 0; i < 3; i++) for (int k = 0; k < 2; k++) {
                double u = (k == 0 ? -1 : 1), dx = u * a[i], dy = u * a[3 + i], dz = u * a[6 + i], px, py, pz;
                if (!x.b.GetExtremePoint(dx, dy, dz, out px, out py, out pz)) throw new Exception("no extreme point of " + x.name);
                e[i + 3 * k] = (a[i] * px + a[3 + i] * py + a[6 + i] * pz) * 1000;
                foreach (var q in x.corners) { double at_ = (a[i] * q[0] + a[3 + i] * q[1] + a[6 + i] * q[2]) * 1000; e[i + 3 * k] = k == 0 ? Math.Min(e[i + 3 * k], at_) : Math.Max(e[i + 3 * k], at_); }      // GetExtremePoint misses up to 2 mm at slanted ends
            }
            x.boxes[key] = e;
        }
        return Enumerable.Range(0, 6).Select(i => e[i] * s + a[9 + i % 3] * 1000).ToArray();
    }

    static string Num(double v) { return Math.Round(v, 4).ToString("R", CultureInfo.InvariantCulture); }
    static string Arr(IEnumerable<double> v) { return "[" + string.Join(",", v.Select(Num)) + "]"; }

    // a: SolidWorks transform. Images of the x, y, z axes of the part in a[0..2], a[3..5], a[6..8], move in a[9..11], scale in a[12].
    static string Move(Body x, double[] a) {
        double s = a[12]; var M = new double[3, 3]; for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) M[i, j] = a[3 * j + i];
        Func<double[], double[]> pt = p => Enumerable.Range(0, 3).Select(i => s * (M[i, 0] * p[0] + M[i, 1] * p[1] + M[i, 2] * p[2]) + a[9 + i] * 1000).ToArray();
        var C = new double[,] { { x.c[0], x.c[3], x.c[4] }, { x.c[3], x.c[1], x.c[5] }, { x.c[4], x.c[5], x.c[2] } }; var T = new double[3, 3];
        for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) { double sum = 0; for (int k = 0; k < 3; k++) for (int l = 0; l < 3; l++) sum += M[i, k] * C[k, l] * M[j, l]; T[i, j] = sum * Math.Pow(s, 5); }
        // without calibration the products are not known, and a turned part mixes them into the rest
        string c = calibrated ? "[" + string.Join(",", new[] { T[0, 0], T[1, 1], T[2, 2], T[0, 1], T[0, 2], T[1, 2] }.Select(v => v.ToString("G12", CultureInfo.InvariantCulture))) + "]" : "null";
        return "{\"name\":" + js.Serialize(x.name) + ",\"material\":" + js.Serialize(x.material ?? "") + ",\"volume\":" + Num(x.volume * s * s * s) + ",\"com\":" + Arr(pt(x.com)) + ",\"box\":" + Arr(Box(x, a, s)) + ",\"c\":" + c + ",\"points\":[" + string.Join(",", x.points.Select(p => Arr(pt(p)))) + "]}";
    }

    public static void Run(string[] args) {
        if (args.Length < 2) throw new Exception("use: Dump.cs <assembly> <out.json>");
        var sw = Sw.Connect(); string file = Path.GetFullPath(args[0]), to = Path.GetFullPath(args[1]); var t = Stopwatch.StartNew(); int e = 0, w = 0;
        if (!File.Exists(file)) throw new Exception("no such file " + file);
        var d = (IModelDoc2)sw.GetOpenDocumentByName(file); bool mine = d == null;       // never close a document that was open already
        int kind = (int)(file.EndsWith(".SLDPRT", StringComparison.OrdinalIgnoreCase) ? swDocumentTypes_e.swDocPART : swDocumentTypes_e.swDocASSEMBLY);
        sw.DocumentVisible(false, kind);      // a window only costs time
        try {
            if (mine) d = (IModelDoc2)sw.OpenDoc6(file, (int)(file.EndsWith(".SLDPRT", StringComparison.OrdinalIgnoreCase) ? swDocumentTypes_e.swDocPART : swDocumentTypes_e.swDocASSEMBLY), (int)swOpenDocOptions_e.swOpenDocOptions_Silent | (int)swOpenDocOptions_e.swOpenDocOptions_ReadOnly, "", ref e, ref w);
        } finally { sw.DocumentVisible(true, kind); }
        if (d == null) throw new Exception("open failed, error " + e);
        sw.CommandInProgress = true;
        try {
            if (d.GetType() == (int)swDocumentTypes_e.swDocPART) {                       // one part with many bodies, in roof axes already (the rails)
                Calibrate(sw); FeatureErrors(d, file); var a0 = new double[] { 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1 }; var list0 = Part(d, file).Select(x => Move(x, a0)).ToList();
                File.WriteAllText(to, "{\"assembly\":" + js.Serialize(file) + ",\"calibrated\":" + (calibrated ? "true" : "false") + ",\"probe\":" + js.Serialize(probe) + ",\"components\":[{\"name\":" + js.Serialize(Path.GetFileNameWithoutExtension(file)) + ",\"file\":" + js.Serialize(file)
                    + ",\"suppressed\":false,\"unresolved\":false,\"assembly\":false,\"bodies\":[" + string.Join(",\n", list0) + "]}],\"errors\":" + js.Serialize(errors) + "}\n", new UTF8Encoding(false));
                Console.WriteLine("{0}: one part, {1} bodies, {2} errors and warnings", Path.GetFileName(file), list0.Count, errors.Count); return;
            }
            var asm = (IAssemblyDoc)d; asm.ResolveAllLightWeightComponents(false); Calibrate(sw); FeatureErrors(d, file);
            var comps = asm.GetComponents(false) as object[] ?? new object[0]; int bodies = 0, n = 0;
            using (var o = new StreamWriter(to + ".part", false, new UTF8Encoding(false))) {
                o.Write("{\"assembly\":" + js.Serialize(file) + ",\"calibrated\":" + (calibrated ? "true" : "false") + ",\"probe\":" + js.Serialize(probe) + ",\"components\":[");
                foreach (IComponent2 k in comps) {
                    string path = k.GetPathName() ?? ""; bool gone = k.IsSuppressed(); var m = gone ? null : (IModelDoc2)k.GetModelDoc2(); int state = k.GetSuppression2();
                    bool unresolved = !gone && (m == null || (state != (int)swComponentSuppressionState_e.swComponentFullyResolved && state != (int)swComponentSuppressionState_e.swComponentResolved));
                    bool sub = m != null && m.GetType() == (int)swDocumentTypes_e.swDocASSEMBLY; var list = new List<string>();
                    if (m != null && !unresolved) {
                        FeatureErrors(m, path);
                        if (!sub) {
                            var mt = k.Transform2; var a = mt == null ? new double[] { 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1 } : (double[])mt.ArrayData;
                            var conf = (Configuration)m.GetActiveConfiguration();
                            if (conf != null && conf.Name != k.ReferencedConfiguration) errors.Add("error " + k.Name2 + ": uses configuration " + k.ReferencedConfiguration + ", read " + conf.Name);
                            foreach (var x in Part(m, path + "|" + k.ReferencedConfiguration)) list.Add(Move(x, a));
                        }
                    }
                    bodies += list.Count;
                    o.Write((n++ == 0 ? "" : ",") + "\n{\"name\":" + js.Serialize(k.Name2) + ",\"file\":" + js.Serialize(path) + ",\"suppressed\":" + (gone ? "true" : "false") + ",\"unresolved\":" + (unresolved ? "true" : "false") + ",\"assembly\":" + (sub || path.EndsWith(".SLDASM", StringComparison.OrdinalIgnoreCase) ? "true" : "false") + ",\"bodies\":[" + string.Join(",", list) + "]}");
                    if (n % 500 == 0) Console.WriteLine("{0} of {1} components, {2:0} s", n, comps.Length, t.Elapsed.TotalSeconds);
                }
                o.Write("\n],\"errors\":" + js.Serialize(errors) + "}\n");
            }
            if (File.Exists(to)) File.Delete(to);
            File.Move(to + ".part", to);                                                 // only a finished dump gets the name
            Console.WriteLine("{0}: {1} components, {2} bodies, {3} part files, {4} errors and warnings, products of inertia {5}, {6:0} s", Path.GetFileName(file), comps.Length, bodies, cache.Count, errors.Count, calibrated ? "calibrated" : "NOT calibrated", t.Elapsed.TotalSeconds);
        } finally { sw.CommandInProgress = false; if (mine) sw.CloseDoc(d.GetTitle()); }
    }
}
