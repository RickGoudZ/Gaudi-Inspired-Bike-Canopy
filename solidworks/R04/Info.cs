using SolidWorks.Interop.swconst;
using System;
using System.IO;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
public class Cad{
public static void Run(string dir){
ISldWorks sw;
try{sw=(ISldWorks)Marshal.GetActiveObject("SldWorks.Application");}catch{sw=(ISldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application"));sw.Visible=true;}

var model=(IModelDoc2)sw.ActiveDoc;
Console.WriteLine(model.GetTitle()+" "+model.FeatureManager.GetFeatureCount(true));
Console.WriteLine(((Feature)model.FeatureByPositionReverse(0)).Name);
}}
