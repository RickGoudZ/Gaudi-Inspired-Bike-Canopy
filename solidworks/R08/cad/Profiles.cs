// Lists the sizes in a weldment profile file. Changes nothing.
using System; using System.Linq; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
public static class Cad {
    public static void Run(string[] a) {
        var sw = Sw.Connect(); object names = sw.GetConfigurationNames(a[0]); if (names == null) { Console.WriteLine("none"); return; }
        Console.WriteLine(string.Join(" | ", ((object[])names).Cast<string>()));
    }
}
