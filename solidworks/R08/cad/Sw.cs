// Shared by all port scripts: connect to SolidWorks. Never closes a document it did not open.
// cad/sw.pid holds the process id of a SolidWorks that these scripts started themselves (own.ps1). Without it the open one is used.
using System; using System.Collections.Generic; using System.IO; using System.Linq; using System.Runtime.InteropServices; using System.Runtime.InteropServices.ComTypes;
using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst; using System.Web.Script.Serialization;
public static class Sw
{
    [DllImport("ole32.dll")] static extern int GetRunningObjectTable(int r, out IRunningObjectTable t);
    [DllImport("ole32.dll")] static extern int CreateBindCtx(int r, out IBindCtx c);
    public static ISldWorks app;
    public static string Pid = null;
    public static ISldWorks ByPid(string pid)
    {
        IRunningObjectTable t; IBindCtx c; GetRunningObjectTable(0, out t); CreateBindCtx(0, out c); IEnumMoniker e; t.EnumRunning(out e); var m = new IMoniker[1];
        while (e.Next(1, m, IntPtr.Zero) == 0) { string n; m[0].GetDisplayName(c, null, out n); if (n.EndsWith("SolidWorks_PID_" + pid)) { object o; t.GetObject(m[0], out o); return (ISldWorks)o; } }
        return null;
    }
    public static ISldWorks Connect()
    {
        if (Pid != null) { app = ByPid(Pid); if (app == null) throw new Exception("own SolidWorks " + Pid + " is not there");
            // CAM stops every opening of an assembly with a message box. Only in the SolidWorks that own.ps1 started, and only until it stops.
            if (System.Environment.GetEnvironmentVariable("SW_OWN") != null) app.UnloadAddIn(@"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS CAM\cwaddinu.dll");
            return app; }
        app = (ISldWorks)Marshal.GetActiveObject("SldWorks.Application"); return app;
    }
    public static object Json(string f) { return new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 100 }.DeserializeObject(File.ReadAllText(f)); }
    public static double[] D(object o) { return ((object[])o).Select(Convert.ToDouble).ToArray(); }
    public const string STEEL = "1.0577 (S355J2G4)";
    public static string Material(string name, string m) {
        if (m == null) {                                     // collars carry no material: the kind is the second word of "Collars <kind> 01"
            var k = name.Split(' ').Length > 2 ? name.Split(' ')[1] : ""; return k == "M5" ? "AISI 304" : k == "Clamp" || k == "Ear" || k == "Back" || k == "Split" ? STEEL : "Rubber"; }
        if (m == "stainless") return "AISI 304"; if (m == "EPDM") return "Rubber"; if (m == "steel" || m == "galvanised steel") return STEEL;
        return m.StartsWith("alu") ? "6063-T6" : m.StartsWith("poly") ? "PC High Viscosity" : m.StartsWith("concrete") ? "Concrete" : "";
    }
    // SolidWorks says nothing when the name is not in the library, so read it back.
    public static bool SetMaterial(IModelDoc2 d, string m)
    {
        if (m == "Concrete")                                 // in no library that a part can use: give the part its weight and write the name in its properties
        { d.Extension.CustomPropertyManager[""].Add3("Material", 30, m, 2); return d.SetUserPreferenceDoubleValue((int)swUserPreferenceDoubleValue_e.swMaterialPropertyDensity, 2400) && Named(d) == m; }
        ((IPartDoc)d).SetMaterialPropertyName2("", m == STEEL ? "SolidWorks DIN Materials.sldmat" : "SOLIDWORKS Materials.sldmat", m); return Named(d) == m;
    }
    public static string Named(IModelDoc2 d)
    {
        string db, m = ((IPartDoc)d).GetMaterialPropertyName2("", out db); return string.IsNullOrEmpty(m) ? d.GetCustomInfoValue("", "Material") ?? "" : m;
    }
    // Each body its own material. SolidWorks says yes and does nothing when the body is not selected, so select, set, rebuild and read back. Gives how many were set, -1 when it fails.
    public static int BodyMaterials(IModelDoc2 d, Func<string, string> of)
    {
        string cf = ((Configuration)d.GetActiveConfiguration()).Name, db; int set = 0;
        Func<List<IBody2>> left = () => (((IPartDoc)d).GetBodies2(0, false) as object[]).Cast<IBody2>().Where(b => b.GetMaterialPropertyName(cf, out db) != of(b.Name)).ToList();
        for (int i = 0; i < 2; i++) { var todo = left(); if (todo.Count == 0) return set; foreach (var b in todo) { b.Select2(false, null); b.SetMaterialProperty(cf, "SOLIDWORKS Materials.sldmat", of(b.Name)); set++; } d.EditRebuild3(); }
        return left().Count == 0 ? set : -1;
    }
    // the bodies of a panel each have their own material, by name (as Panel.cs names them). A body wants the name of the configuration.
    public static string PanelMaterial(string n) { return n.StartsWith("Spring pin") ? "AISI 304" : n.StartsWith("Sheet") ? "PC High Viscosity" : n.StartsWith("Gasket") ? "Rubber" : "6063-T6"; }
}
