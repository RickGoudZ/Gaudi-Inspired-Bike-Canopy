using System; using SolidWorks.Interop.sldworks; using SolidWorks.Interop.swconst;
public class Cad { public static void Run(string[] a) {
    var sw = Sw.Connect(); Console.WriteLine("SolidWorks " + sw.RevisionNumber() + ", documents open: " + sw.GetDocumentCount());
    var docs = sw.GetDocuments() as object[]; if (docs != null) foreach (IModelDoc2 d in docs) Console.WriteLine("  type " + d.GetType() + " | " + d.GetTitle() + " | " + d.GetPathName() + " | unsaved changes: " + d.GetSaveFlag() + " | visible " + d.Visible);
    foreach (var t in new[]{ swUserPreferenceStringValue_e.swDefaultTemplatePart, swUserPreferenceStringValue_e.swDefaultTemplateAssembly, swUserPreferenceStringValue_e.swFileLocationsWeldmentProfiles }) Console.WriteLine("  " + t + ": " + sw.GetUserPreferenceStringValue((int)t));
} }
