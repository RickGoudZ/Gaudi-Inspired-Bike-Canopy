// Gives the bodies of the copied frame part clear names (cad/frame.json: list of {old, name}), in cad/asm/Frame.SLDPRT only.
//   run.ps1 FrameNames.cs <cad folder> [write]
using System; using System.Collections.Generic; using System.IO; using System.Linq; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst; using J = System.Collections.Generic.Dictionary<string, object>;
public static class Cad { static bool Same(string a, string b) { return a.Length == b.Length && a.Zip(b, (x, y) => x == y || x == (char)0xFFFD || x > 127 || y > 127).All(z => z); }
 public static void Run(string[] a) {
    var sw = Sw.Connect(); int e = 0, w = 0; string dir = Path.GetFullPath(a[0]); sw.DocumentVisible(false, 1); bool write = a.Length > 1;
    var d = (IModelDoc2)sw.OpenDoc6(dir + "\\asm\\Frame.SLDPRT", 1, write ? 1 : 3, "", ref e, ref w); if (d == null) { Console.WriteLine("open failed " + e); return; }
    try {
        var want = ((object[])Sw.Json(dir + "\\frame.json")).Cast<J>().ToList(); int n = 0;
        foreach (IBody2 b in (object[])((IPartDoc)d).GetBodies2(0, false)) {
            var best = want.FirstOrDefault(q => Same((string)q["old"], b.Name)); if (best == null) { Console.WriteLine("no name for " + b.Name); continue; }
            Console.WriteLine(b.Name + " -> " + best["name"]); if (write) { b.Name = (string)best["name"]; n++; }
        }
        if (write) { d.SetSaveFlag(); bool ok = d.Save3(1, ref e, ref w); Console.WriteLine("named " + n + " saved " + ok); }
    } finally { sw.CloseDoc(d.GetTitle()); sw.DocumentVisible(true, 1); }
} }
