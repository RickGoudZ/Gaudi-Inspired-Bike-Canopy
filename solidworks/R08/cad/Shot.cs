// Picture of a part or assembly: run.ps1 Shot.cs <file> <out.bmp> <view: front|back|top|bottom|iso|isobottom> [at=x,y,z,size (metres) to zoom on] [plain: no edges] [by=1.6: that much closer]
// The roof is Y up, so top is SolidWorks' *Top view. A panel part shows its face in front.
using System; using System.IO; using System.Linq; using System.Globalization; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
public class Cad { public static void Run(string[] a) {
    var sw = Sw.Connect(); int e = 0, w = 0; string f = Path.GetFullPath(a[0]), to = Path.GetFullPath(a[1]), name = a[2]; bool open = sw.GetOpenDocumentByName(f) != null, asm = f.ToUpper().EndsWith("ASM");
    int opt = (int)(swOpenDocOptions_e.swOpenDocOptions_Silent | swOpenDocOptions_e.swOpenDocOptions_ReadOnly); if (asm) opt |= (int)(swOpenDocOptions_e.swOpenDocOptions_OverrideDefaultLoadLightweight | swOpenDocOptions_e.swOpenDocOptions_LoadLightweight);
    var d = (IModelDoc2)sw.OpenDoc6(f, asm ? 2 : 1, opt, "", ref e, ref w); if (d == null) throw new Exception("not opened " + f + " error " + e);
    try {
        sw.ActivateDoc3(d.GetTitle(), false, 0, ref e); var v = (IModelView)d.ActiveView; v.FrameState = 1;
        if (name == "isobottom") {      // rows: where the model x, y and z axes point on the screen; seen from (1, -1, 1), y stays up
            var m = (MathUtility)sw.GetMathUtility(); double c = Math.Sqrt(.5), p = 1 / Math.Sqrt(6), q = 1 / Math.Sqrt(3);
            v.Orientation3 = (MathTransform)m.CreateTransform(new double[] { c, p, q, 0, 2 * p, -q, -c, p, q, 0, 0, 0, 1, 0, 0, 0 }); }
        else { int id = Array.IndexOf(new[] { "front", "back", "left", "right", "top", "bottom", "iso" }, name) + 1; if (id == 0) throw new Exception("no view " + name); d.ShowNamedView2("", id); }
        v.DisplayMode = (int)(a.Contains("plain") ? swViewDisplayMode_e.swViewDisplayMode_Shaded : swViewDisplayMode_e.swViewDisplayMode_ShadedWithEdges); d.ViewZoomtofit2();
        var at = a.Skip(3).FirstOrDefault(x => x.StartsWith("at="));
        if (at != null) {      // ViewZoomTo2 wants the box as the screen has it: turned with the view
            var p = at.Substring(3).Split(',').Select(x => double.Parse(x, CultureInfo.InvariantCulture)).ToArray(); var o = (double[])v.Orientation3.ArrayData;
            var s = Enumerable.Range(0, 3).Select(i => p[0] * o[i] + p[1] * o[3 + i] + p[2] * o[6 + i]).ToArray(); d.ViewZoomTo2(s[0] - p[3], s[1] - p[3], s[2] - p[3], s[0] + p[3], s[1] + p[3], s[2] + p[3]); }
        var by = a.Skip(3).FirstOrDefault(x => x.StartsWith("by=")); if (by != null) v.ZoomByFactor(double.Parse(by.Substring(3), CultureInfo.InvariantCulture));
        d.ClearSelection2(true); d.GraphicsRedraw2(); Directory.CreateDirectory(Path.GetDirectoryName(to)); if (!d.SaveBMP(to, 1500, 950)) throw new Exception("no picture " + to); Console.WriteLine("saved " + to);
    } finally { if (!open) sw.CloseDoc(d.GetTitle()); }
} }
