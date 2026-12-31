using SolidWorks.Interop.swconst;
using System;
using System.IO;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
public class Cad{
public static void Run(string dir){
ISldWorks sw;
try{sw=(ISldWorks)Marshal.GetActiveObject("SldWorks.Application");}catch{sw=(ISldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application"));sw.Visible=true;}
int e=0,w=0;
string path=Path.GetFullPath(dir+@"\..\Barca Roof A Frame.SLDPRT");
IModelDoc2 doc=sw.GetOpenDocumentByName(path) as IModelDoc2;
if(doc==null)doc=sw.OpenDoc6(path,1,3,"",ref e,ref w);
Console.WriteLine(e+" "+w+" "+doc.GetPathName()+" "+doc.ConfigurationManager.ActiveConfiguration.Name+" "+doc.LengthUnit);
object[] bodies=(object[])((IPartDoc)doc).GetBodies2(0,false);
Console.WriteLine(bodies.Length+" "+sw.GetUserPreferenceStringValue((int)SolidWorks.Interop.swconst.swUserPreferenceStringValue_e.swDefaultTemplatePart));
foreach(IBody2 body in bodies)Console.WriteLine(body.Name+" "+string.Join(",",Array.ConvertAll((double[])body.GetBodyBox(),x=>Math.Round(x,3))));
int q=(int)swUserPreferenceIntegerValue_e.swSTLQuality,u=(int)swUserPreferenceIntegerValue_e.swExportStlUnits,d=(int)swUserPreferenceDoubleValue_e.swSTLDeviation;
int oq=sw.GetUserPreferenceIntegerValue(q),ou=sw.GetUserPreferenceIntegerValue(u);
double od=sw.GetUserPreferenceDoubleValue(d);
int[] a={(int)swUserPreferenceToggle_e.swSTLBinaryFormat,(int)swUserPreferenceToggle_e.swSTLShowInfoOnSave,(int)swUserPreferenceToggle_e.swSTLDontTranslateToPositive};
bool[] before=Array.ConvertAll(a,x=>sw.GetUserPreferenceToggle(x));
try{
sw.SetUserPreferenceIntegerValue(q,(int)swSTLQuality_e.swSTLQuality_Custom);
sw.SetUserPreferenceIntegerValue(u,0);
sw.SetUserPreferenceDoubleValue(d,0.0002);
for(int i=0;i<3;i++)sw.SetUserPreferenceToggle(a[i],i!=1);
Console.WriteLine(sw.GetUserPreferenceDoubleValue(d)+" "+sw.GetUserPreferenceIntegerValue(q));
Console.WriteLine(doc.Extension.SaveAs(dir+"/reference.STL",0,3,null,ref e,ref w)+" "+e+" "+w);
}finally{
for(int i=0;i<3;i++)sw.SetUserPreferenceToggle(a[i],before[i]);
sw.SetUserPreferenceDoubleValue(d,od);sw.SetUserPreferenceIntegerValue(q,oq);sw.SetUserPreferenceIntegerValue(u,ou);
}
}}
