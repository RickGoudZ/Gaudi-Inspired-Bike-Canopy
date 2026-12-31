using System; using SolidWorks.Interop.sldworks;
public static class Cad { public static void Run(string[] a) { var sw = Sw.Connect(); Console.WriteLine("process " + sw.GetProcessID() + " rev " + sw.RevisionNumber() + " ready " + sw.StartupProcessCompleted + " documents " + sw.GetDocumentCount()); } }
