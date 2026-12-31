// Closes hidden documents of cad\asm that a broken-off script left open, and makes new documents visible again.
using System; using System.Collections.Generic; using SolidWorks.Interop.sldworks;
public static class Cad { public static void Run(string[] a) { var sw = Sw.Connect(); var l = new List<IModelDoc2>(); for (var d = (IModelDoc2)sw.GetFirstDocument(); d != null; d = (IModelDoc2)d.GetNext()) l.Add(d);
  foreach (var d in l) { bool ours = d.GetPathName().Contains("\\R08\\cad\\"); Console.WriteLine(d.GetTitle() + " | " + d.GetPathName() + (ours ? " closed" : " left alone")); if (ours) sw.CloseDoc(d.GetTitle()); } sw.DocumentVisible(true, 1); sw.CommandInProgress = false; Console.WriteLine("open now " + sw.GetDocumentCount()); } }
