// The parts of one assembly: STEP solids -> SolidWorks part files with their material, each volume checked.
//   run.ps1 Import.cs <cad folder> <assembly> [most]      reads place/<assembly>.json and step/, writes lib/<file>.SLDPRT and import.log
// Skips parts newer than their STEP file, so it goes on where it stopped. Stops after `most` parts and says "left N" (a fresh SolidWorks can go on).
// A part that fails is not saved and goes on import.bad (port.sh empties it); the script fails once nothing else is left.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst; using J = System.Collections.Generic.Dictionary<string, object>;
public static class Cad {
    public static void Run(string[] a) {
        var sw = Sw.Connect(); string dir = Path.GetFullPath(a[0]); var files = (J)((J)Sw.Json(dir + "\\place\\" + a[1] + ".json"))["files"]; Directory.CreateDirectory(dir + "\\lib");
        int most = a.Length > 2 ? int.Parse(a[2]) : int.MaxValue, ok = 0, bad = 0, had = 0, left = 0; var t = DateTime.Now; string list = dir + "\\import.bad"; var failed = new HashSet<string>(File.Exists(list) ? File.ReadAllLines(list) : new string[0]);
        sw.CommandInProgress = true; sw.DocumentVisible(false, 1);      // hidden: a window per import keeps 15 MB of graphics memory for ever
        int tried = 0;
        try { foreach (var kv in files) {
            string to = dir + "\\lib\\" + kv.Key + ".SLDPRT", from = dir + "\\step\\" + kv.Key + ".step";
            if (failed.Contains(kv.Key)) { bad++; continue; }
            if (File.Exists(from) && File.Exists(to) && File.GetLastWriteTime(to) > File.GetLastWriteTime(from)) { had++; continue; }
            if (tried >= most) { left++; continue; }
            tried++; var q = (J)kv.Value; string s; bool good = false; IModelDoc2 d = null;
            try {
                if (!File.Exists(from)) throw new Exception("no STEP file");
                int e = 0, w = 0; d = (IModelDoc2)sw.LoadFile4(from, "r", sw.GetImportFileData(from), ref e); if (d == null || d.GetType() != 1) throw new Exception("does not load as a part, error " + e);
                int solid = 0, open = 0; double v = 0; var bs = ((IPartDoc)d).GetBodies2((int)swBodyType_e.swAllBodies, false) as object[];
                if (bs != null) foreach (IBody2 b in bs) { if (b.GetType() == 0) { solid++; double one = ((double[])b.GetMassProperties(1))[3] * 1e9; v += one; if (one < 1) open++; } else open++; }      // a crumb without volume counts as open; no ImportDiagnosis here: it crashes a hidden SolidWorks; cad_step.py writes such a part cleaner
                string m = q["material"] as string, sm = Sw.Material(kv.Key, m); if (sm != "" && !Sw.SetMaterial(d, sm)) throw new Exception("no material " + sm);
                double want = Convert.ToDouble(q["volume"]); good = open == 0 && solid >= 1 && Math.Abs(v - want) < Math.Max(2, .0005 * want);
                if (good) good = d.Extension.SaveAs(to, 0, 1, null, ref e, ref w);
                s = string.Format("{0}{1} solids={2} open={3} volume={4:0.0} of {5:0.0} material={6}", good ? "" : "BAD ", kv.Key, solid, open, v, want, sm);
            } catch (Exception x) { good = false; s = "BAD " + kv.Key + " " + x.Message; }
            finally { if (d != null) sw.CloseDoc(d.GetTitle()); }
            if (good) ok++; else { bad++; Console.WriteLine(s); File.AppendAllText(list, kv.Key + "\r\n"); } File.AppendAllText(dir + "\\import.log", s + "\r\n");
        } } finally { sw.CommandInProgress = false; sw.DocumentVisible(true, 1); }
        Console.WriteLine("{0}: {1} good, {2} bad, {3} were there, left {4}, {5:0} s", a[1], ok, bad, had, left, (DateTime.Now - t).TotalSeconds);
        if (left == 0 && bad > 0) throw new Exception(a[1] + ": " + bad + " parts failed, see " + list);
    }
}
