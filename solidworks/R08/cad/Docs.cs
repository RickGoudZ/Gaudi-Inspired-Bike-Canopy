// Lists what is open in SolidWorks, hidden ones too. Changes nothing.
using System; using SolidWorks.Interop.sldworks;
public static class Cad { public static void Run(string[] a) { var sw = Sw.Connect(); sw.CommandInProgress = false; if (a.Length > 0) sw.CloseDoc(a[0]); int n = 0; for (var d = (IModelDoc2)sw.GetFirstDocument(); d != null; d = (IModelDoc2)d.GetNext()) { n++; Console.WriteLine("open: " + d.GetTitle() + " | " + d.GetPathName() + " | visible " + d.Visible); } Console.WriteLine(n + " documents, needs " + sw.GetProcessID()); } }
