// Builds the canopy arch frame as a SolidWorks weldment part from arches.json.
// Compiled and run by build_frame.ps1.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

public static partial class BuildFrame
{
    static ISldWorks app;
    static IModelDoc2 model;
    static readonly List<Feature> construction = new List<Feature>();

    public static ISldWorks Connect()
    {
        app = (ISldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application"));
        app.Visible = true;
        for (int i = 0; i < 100 && !app.StartupProcessCompleted; i++) Thread.Sleep(3000);
        return app;
    }

    public static void Close(string part)
    {
        Connect();
        app.CloseDoc(part);
    }

    public static string[] Sizes(string profile)
    {
        Connect();
        return ((object[])app.GetConfigurationNames(profile)).Cast<string>().ToArray();
    }

    static double[] Point(object o)
    {
        return ((object[])o).Select(Convert.ToDouble).ToArray();
    }

    static Feature LastFeature()
    {
        return (Feature)model.FeatureByPositionReverse(0);
    }

    // vertical reference plane through the arch end points
    static Feature VerticalPlane(double[] a, double[] b, string name)
    {
        var sm = model.SketchManager;
        model.ClearSelection2(true);
        sm.Insert3DSketch(true);
        sm.AddToDB = true;
        var pts = new[] {
            sm.CreatePoint(a[0], a[1], a[2]),
            sm.CreatePoint(b[0], b[1], b[2]),
            sm.CreatePoint(a[0], a[1] + 3.0, a[2]) };
        sm.AddToDB = false;
        sm.Insert3DSketch(true);
        var points = LastFeature();
        points.Name = name + " points";

        model.ClearSelection2(true);
        var sel = (ISelectionMgr)model.SelectionManager;
        for (int i = 0; i < 3; i++)
        {
            var data = (SelectData)sel.CreateSelectData();
            data.Mark = i;
            if (!pts[i].Select4(i > 0, data)) throw new Exception("could not select plane point " + i);
        }
        int coincident = (int)swRefPlaneReferenceConstraints_e.swRefPlaneReferenceConstraint_Coincident;
        if (model.FeatureManager.InsertRefPlane(coincident, 0, coincident, 0, coincident, 0) == null)
            throw new Exception("could not create " + name);
        var plane = LastFeature();
        plane.Name = name;
        model.ClearSelection2(true);
        points.Select2(false, 0);
        model.BlankSketch();
        construction.Add(plane);
        return plane;
    }

    // one sketch holding the tangent arcs of one arch; returns its segments in order
    static object[] ArchSketch(Feature plane, IList arcs, string name)
    {
        var sm = model.SketchManager;
        model.ClearSelection2(true);
        plane.Select2(false, 0);
        sm.InsertSketch(true);
        var sketch = (ISketch)sm.ActiveSketch;
        var xform = sketch.ModelToSketchTransform;
        var math = (IMathUtility)app.GetMathUtility();
        Func<double[], double[]> local = p =>
            (double[])((IMathPoint)((IMathPoint)math.CreatePoint(p)).MultiplyTransform(xform)).ArrayData;

        var segments = new List<SketchSegment>();
        sm.AddToDB = true;
        foreach (Dictionary<string, object> arc in arcs)
        {
            var s = local(Point(arc["start"]));
            var m = local(Point(arc["mid"]));
            var e = local(Point(arc["end"]));
            if (Math.Abs(s[2]) > 1e-4 || Math.Abs(e[2]) > 1e-4) throw new Exception(name + " is off its plane");
            var seg = sm.Create3PointArc(s[0], s[1], 0, e[0], e[1], 0, m[0], m[1], 0);
            if (seg == null) throw new Exception("arc failed in " + name);
            segments.Add(seg);
        }
        for (int i = 1; i < segments.Count; i++)
        {
            var prev = (ISketchArc)segments[i - 1];
            var next = (ISketchArc)segments[i];
            var pairs = from p in new[] { (SketchPoint)prev.GetStartPoint2(), (SketchPoint)prev.GetEndPoint2() }
                        from q in new[] { (SketchPoint)next.GetStartPoint2(), (SketchPoint)next.GetEndPoint2() }
                        orderby Math.Pow(p.X - q.X, 2) + Math.Pow(p.Y - q.Y, 2)
                        select new { p, q };
            var joint = pairs.First();
            model.ClearSelection2(true);
            joint.p.Select4(false, null);
            joint.q.Select4(true, null);
            model.SketchAddConstraints("sgMERGEPOINTS");
        }
        sm.AddToDB = false;
        model.ClearSelection2(true);
        sm.InsertSketch(true);
        var drawn = LastFeature();
        drawn.Name = name;
        construction.Add(drawn);
        return segments.Cast<object>().ToArray();
    }

    static void StructuralMember(IEnumerable<object> segments, bool mitre, string profile, string size, string name)
    {
        model.ClearSelection2(true);
        var group = model.FeatureManager.CreateStructuralMemberGroup();
        group.Segments = segments.Select(s => new DispatchWrapper(s)).ToArray();
        group.MergeArcSegmentBodies = true;
        group.ApplyCornerTreatment = mitre;
        if (mitre) group.CornerTreatmentType = (int)swSolidworksWeldmentEndCondOptions_e.swEndConditionMiter;
        var feature = model.FeatureManager.InsertStructuralWeldment5(profile,
            (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false,
            new[] { new DispatchWrapper(group) }, size);
        bool warning;
        if (feature == null || feature.GetErrorCode2(out warning) != 0) throw new Exception("structural member failed: " + name);
        feature.Name = name;
    }

    public static string Build(string json, string profile, string size, string outPart, string outImage)
    {
        Connect();
        if (app.GetOpenDocumentByName(outPart) != null)
            throw new Exception("close " + outPart + " in SolidWorks first");
        var log = new List<string>();
        var serializer = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        var arches = ((object[])serializer.DeserializeObject(File.ReadAllText(json)))
            .Cast<Dictionary<string, object>>().ToList();

        var template = app.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart);
        model = (IModelDoc2)app.NewDocument(template, 0, 0, 0);
        if (model == null) throw new Exception("no new part from template " + template);
        var fm = model.FeatureManager;
        fm.InsertWeldmentFeature();

        var planes = new Dictionary<string, Feature>();
        var drawn = new List<object[]>();
        var counts = new Dictionary<string, int>();
        var members = new List<Member>();
        var radius = double.Parse(System.Text.RegularExpressions.Regex.Match(size, @"[\d.]+").Value,
            System.Globalization.CultureInfo.InvariantCulture) / 2000;
        int number = 0;
        foreach (var arch in arches)
        {
            number++;
            var a = Point(arch["a"]);
            var b = Point(arch["b"]);
            double ux = b[0] - a[0], uz = b[2] - a[2], len = Math.Sqrt(ux * ux + uz * uz);
            double nx = -uz / len, nz = ux / len;
            if (nx < -1e-6 || (Math.Abs(nx) <= 1e-6 && nz < 0)) { nx = -nx; nz = -nz; }
            var key = string.Format("{0:0.000} {1:0.000} {2:0.000}", nx + 0.0, nz + 0.0, nx * a[0] + nz * a[2] + 0.0);
            if (!planes.ContainsKey(key)) planes[key] = VerticalPlane(a, b, "Arch plane " + (planes.Count + 1));
            var type = (string)arch["type"];
            counts[type] = counts.ContainsKey(type) ? counts[type] + 1 : 1;
            members.Add(Describe(arch, number, type + " - " + counts[type], radius));
            drawn.Add(ArchSketch(planes[key], (object[])arch["arcs"], "Arch " + number.ToString("00")));
        }

        // One structural member feature per arch: groups that share a feature get trimmed
        // against each other, which cuts arches apart where they cross or meet. The exception
        // is each through pair: one path across the side node, with a mitre corner treatment.
        var pairs = ThroughPairs(members);
        foreach (var pair in pairs)
        {
            var path = drawn[pair[0].Index - 1].Concat(drawn[pair[1].Index - 1].Reverse());
            StructuralMember(path, true, profile, size,
                "Through pair - " + (pair[0].Far[2] < 0 ? "north" : "south") + " node");
        }
        foreach (var m in members.Where(m => !pairs.Any(p => p.Contains(m))))
            StructuralMember(drawn[m.Index - 1], false, profile, size, m.Name);
        log.Add("structural members: " + (members.Count - pairs.Count) + ", mitred pairs: " + pairs.Count);

        TrimFeet(log);
        Joints(members, log);
        model.ForceRebuild3(false);

        // cut list
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
        {
            if (f.GetTypeName2() != "SolidBodyFolder") continue;
            var folder = (IBodyFolder)f.GetSpecificFeature2();
            folder.SetAutomaticCutList(true);
            folder.UpdateCutList();
        }
        model.ForceRebuild3(false);
        var used = new Dictionary<string, int>();
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
        {
            for (var sub = (Feature)f.GetFirstSubFeature(); sub != null; sub = (Feature)sub.GetNextSubFeature())
            {
                if (sub.GetTypeName2() != "CutListFolder") continue;
                var folder = (IBodyFolder)sub.GetSpecificFeature2();
                if (folder.GetBodyCount() == 0) continue;
                string raw, length;
                bool resolved;
                sub.CustomPropertyManager.Get5("LENGTH", false, out raw, out length, out resolved);
                var body = (IBody2)((object[])folder.GetBodies())[0];
                var member = members.FirstOrDefault(m => Holds(body, m));
                if (member != null)
                {
                    var label = member.Type + (member.Rank == 2 || member.Rank == 3 ? ", half" : "");
                    used[label] = used.ContainsKey(label) ? used[label] + 1 : 1;
                    sub.Name = used[label] == 1 ? label : label + " (" + used[label] + ")";
                }
                log.Add(string.Format("cut list: {0} | qty {1} | LENGTH {2}", sub.Name, folder.GetBodyCount(), length));
            }
        }
        Check(members, log);

        foreach (var item in construction)
        {
            model.ClearSelection2(true);
            item.Select2(false, 0);
            if (item.GetTypeName2() == "RefPlane") model.BlankRefGeom();
            else model.BlankSketch();
        }
        construction.Clear();
        model.ClearSelection2(true);
        model.ShowNamedView2("", (int)swStandardViews_e.swIsometricView);
        model.ViewZoomtofit2();
        int errors = 0, warnings = 0;
        bool saved = model.Extension.SaveAs(outPart, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, ref errors, ref warnings);
        log.Add("saved " + saved + " errors " + errors + " warnings " + warnings);
        model.SaveBMP(outImage, 1600, 1000);
        return string.Join("\n", log);
    }
}
