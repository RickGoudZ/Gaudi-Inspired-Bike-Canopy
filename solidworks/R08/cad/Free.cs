// Tries to make SolidWorks give graphics memory back. Opens and closes one empty part of its own.
using System; using System.Diagnostics; using System.Linq; using System.Threading; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
public static class Cad {
    [System.Runtime.InteropServices.DllImport("psapi.dll")] static extern bool EmptyWorkingSet(IntPtr h);
    public static void Run(string[] a) {
        var sw = Sw.Connect(); if (sw.GetDocumentCount() > 0) { Console.WriteLine("documents are open, nothing done"); return; }
        for (int i = 0; i < 2; i++) { var d = (IModelDoc2)sw.NewDocument(sw.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart), 0, 0, 0); d.GraphicsRedraw2(); d.ClearUndoList(); sw.CloseDoc(d.GetTitle()); Thread.Sleep(1500); }
        GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect(); Console.WriteLine("done, documents " + sw.GetDocumentCount());
    }
}
