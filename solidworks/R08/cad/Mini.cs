// Makes the SolidWorks window small for a moment and puts it back as it was.
using System; using System.Threading; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
public static class Cad { public static void Run(string[] a) { var sw = Sw.Connect(); int was = sw.FrameState; Console.WriteLine("state " + was + " visible " + sw.Visible + " background " + sw.EnableBackgroundProcessing); sw.FrameState = (int)swWindowState_e.swWindowMinimized; Thread.Sleep(15000); if (a.Length == 0) sw.FrameState = was; Console.WriteLine("state " + sw.FrameState); } }
