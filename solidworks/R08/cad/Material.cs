// Gives every part of a set its material and reads it back:   run.ps1 Material.cs <cad folder> <set | Rails | Panels>     (parts that have it already stay untouched)
using System; using System.Collections.Generic; using System.IO; using System.Linq; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst; using J = System.Collections.Generic.Dictionary<string, object>;
public static class Cad { public static void Run(string[] a) {
    var sw = Sw.Connect(); string dir = Path.GetFullPath(a[0]); int e = 0, w = 0, set = 0, had = 0, bad = 0; var todo = new List<string[]>();
    if (a[1] == "Panels") { Panels(sw, dir + "\\parts"); return; }
    if (a[1] == "Rails") todo.Add(new[] { dir + "\\asm\\Rails.SLDPRT", Sw.STEEL });
    else foreach (var kv in (J)((J)Sw.Json(dir + "\\place\\" + a[1] + ".json"))["files"]) todo.Add(new[] { dir + "\\lib\\" + kv.Key + ".SLDPRT", Sw.Material(kv.Key, ((J)kv.Value)["material"] as string) });
    sw.CommandInProgress = true; sw.DocumentVisible(false, 1);
    try { foreach (var q in todo) {
        var d = (IModelDoc2)sw.OpenDoc6(q[0], 1, 1, "", ref e, ref w); if (d == null) { bad++; Console.WriteLine("not opened " + q[0]); continue; }
        bool ok = Sw.Named(d) == q[1];
        if (ok) had++; else { ok = Sw.SetMaterial(d, q[1]) && d.Save3(1, ref e, ref w); if (ok) set++; else { bad++; Console.WriteLine("BAD " + q[0] + " " + q[1]); } }
        sw.CloseDoc(d.GetTitle()); } } finally { sw.DocumentVisible(true, 1); sw.CommandInProgress = false; }
    Console.WriteLine("{0}: material set {1}, had it {2}, bad {3}", a[1], set, had, bad); if (bad > 0) throw new Exception("materials missing");
}     static void Panels(ISldWorks sw, string dir) {
        int e = 0, w = 0, set = 0, bad = 0, had = 0; sw.CommandInProgress = true; sw.DocumentVisible(false, 1);
        try { foreach (var f in Directory.GetFiles(dir, "Panel *.SLDPRT").Where(x => !Path.GetFileName(x).StartsWith("~"))) {
            var d = (IModelDoc2)sw.OpenDoc6(f, 1, 1, "", ref e, ref w); if (d == null) { bad++; Console.WriteLine("not opened " + f); continue; }
            int n = Sw.BodyMaterials(d, Sw.PanelMaterial); bool ok = n >= 0; if (n > 0) ok = d.Save3(1, ref e, ref w);
            if (!ok) { bad++; Console.WriteLine("BAD " + f); } else if (n > 0) set++; else had++;
            sw.CloseDoc(d.GetTitle()); } } finally { sw.DocumentVisible(true, 1); sw.CommandInProgress = false; }
        Console.WriteLine("Panels: material set {0}, had it {1}, bad {2}", set, had, bad); if (bad > 0) throw new Exception("materials missing");
    }
}
