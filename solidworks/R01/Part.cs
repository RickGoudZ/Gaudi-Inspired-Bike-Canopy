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
string file=dir+@"\F045.SLDPRT";
IModelDoc2 p=sw.GetOpenDocumentByName(file) as IModelDoc2;
if(p==null){
p=(IModelDoc2)sw.NewDocument(sw.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart),0,0,0);
Feature f=(Feature)p.FirstFeature();
while(f.GetTypeName2()!="RefPlane")f=(Feature)f.GetNextFeature();
f.Select2(false,0);
var sk=p.SketchManager;sk.InsertSketch(true);sk.AddToDB=true;
var pts=Array.ConvertAll(File.ReadAllLines(dir+"/blank.txt"),l=>Array.ConvertAll(l.Split(' '),Double.Parse));
for(int i=0;i<pts.Length;i++){
var a=pts[i];var b=pts[(i+1)%pts.Length];sk.CreateLine(a[0],a[1],0,b[0],b[1],0);}
sk.AddToDB=false;sk.InsertSketch(true);
var boss=p.FeatureManager.FeatureExtrusion2(true,false,true,0,0,.025,0,false,false,false,false,0,0,false,false,false,false,true,true,true,0,0,false);
boss.Name="F045 RH 25 mm trial";
var prop=p.Extension.get_CustomPropertyManager("");
foreach(string l in new[]{"PanelID=F045","Hand=RH face up","Qty=2","Instances=F045 F043","Thickness_mm=25","Material=TBC","Status=Trial only"})prop.Add3(l.Split('=')[0],30,l.Split('=')[1],2);
p.ViewZoomtofit2();
Console.WriteLine("save "+p.Extension.SaveAs(file,0,1,null,ref e,ref w)+" "+e);
}
IBody2 solid=(IBody2)((object[])((IPartDoc)p).GetBodies2(0,false))[0];
Console.WriteLine(string.Join(" ",(double[])solid.GetBodyBox()));
double[] mat=new double[16];int n=0;
foreach(string line in File.ReadAllLines(dir+"/pose.txt"))foreach(string x in line.Split(' '))mat[n++]=Double.Parse(x);
mat[12]=1;
IBody2 test=(IBody2)solid.Copy();
Console.WriteLine("transform "+test.ApplyTransform((MathTransform)((MathUtility)sw.GetMathUtility()).CreateTransform(mat)));
foreach(IBody2 frame in bodies){
int err=0;
object[] hits=(object[])((IBody2)test.Copy()).Operations2((int)swBodyOperationType_e.SWBODYINTERSECT,frame.Copy(),out err);
Console.WriteLine(frame.Name+" error "+err+" solids "+(hits==null?0:hits.Length));}
p.ClearSelection2(true);
foreach(Face2 face in (object[])solid.GetFaces())if(((double[])face.Normal)[2]>.99){
((Entity)face).Select4(false,null);
Console.WriteLine("DXF "+((IPartDoc)p).ExportToDWG2(dir+@"\F045.dxf",file,2,true,null,false,false,0,null));break;}
}}
