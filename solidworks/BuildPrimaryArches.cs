// Builds ONLY the primary arches in SolidWorks ("Barca Roof A Frame.SLDPRT")
// as ONE single Structural Member weldment feature (no manual Trim/Extend or cuts).
// Compiled and run by build_primary_arches.ps1.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

public static class BuildPrimaryArches
{
    static ISldWorks app;
    static IModelDoc2 model;
    static readonly List<Feature> construction = new List<Feature>();

    class Member
    {
        public string Type, Name;
        public int Rank, Index;
        public double[] Foot, Far;
        public List<double[]> Nodes = new List<double[]>();
        public List<double[]> Samples = new List<double[]>();
    }

    public static ISldWorks Connect()
    {
        app = (ISldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application"));
        app.Visible = true;
        for (int i = 0; i < 30 && !app.StartupProcessCompleted; i++)
        {
            if (app.GetDocumentCount() > 0) break;
            try
            {
                var tpl = app.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart);
                if (!string.IsNullOrEmpty(tpl)) break;
            }
            catch { }
            Thread.Sleep(1000);
        }
        return app;
    }

    static double[] Point(object o)
    {
        return ((object[])o).Select(Convert.ToDouble).ToArray();
    }

    static double Distance(double[] p, double[] q)
    {
        double dx = p[0] - q[0], dy = p[1] - q[1], dz = p[2] - q[2];
        return Math.Sqrt(dx * dx + dy * dy + dz * dz);
    }

    static Feature LastFeature()
    {
        return (Feature)model.FeatureByPositionReverse(0);
    }

    static double TubeRadius(string size)
    {
        return double.Parse(Regex.Match(size, @"[\d.]+").Value, CultureInfo.InvariantCulture) / 2000.0;
    }

    static Feature VerticalPlane(double[] a, double[] b, string name)
    {
        var sm = model.SketchManager;
        model.ClearSelection2(true);
        sm.Insert3DSketch(true);
        sm.AddToDB = true;
        var pts = new[] {
            sm.CreatePoint(a[0], a[1], a[2]),
            sm.CreatePoint(b[0], b[1], b[2]),
            sm.CreatePoint(a[0], a[1] + 3.0, a[2])
        };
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
        construction.Add(points);
        construction.Add(plane);
        return plane;
    }

    static double[] ArcMidpoint2D(double[] s, double[] m, double[] e, double[] p1, double[] p2)
    {
        double ax = s[0], ay = s[1], mx = m[0], my = m[1], bx = e[0], by = e[1];
        double d = 2.0 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my));
        double cx = ((ax * ax + ay * ay) * (my - by) + (mx * mx + my * my) * (by - ay) + (bx * bx + by * by) * (ay - my)) / d;
        double cy = ((ax * ax + ay * ay) * (bx - mx) + (mx * mx + my * my) * (ax - bx) + (bx * bx + by * by) * (mx - ax)) / d;
        double r = Math.Sqrt((ax - cx) * (ax - cx) + (ay - cy) * (ay - cy));
        double vx = (p1[0] + p2[0]) * 0.5 - cx;
        double vy = (p1[1] + p2[1]) * 0.5 - cy;
        double vn = Math.Sqrt(vx * vx + vy * vy);
        return new[] { cx + r * vx / vn, cy + r * vy / vn };
    }

    static object[] ArchSketch(Feature plane, IList arcs, bool splitMiddleArc, string name)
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
        int idx = 0;
        foreach (Dictionary<string, object> arc in arcs)
        {
            var s = local(Point(arc["start"]));
            var m = local(Point(arc["mid"]));
            var e = local(Point(arc["end"]));
            if (Math.Abs(s[2]) > 1e-4 || Math.Abs(e[2]) > 1e-4) throw new Exception(name + " is off its plane");

            if (splitMiddleArc && idx == 1 && arcs.Count == 3)
            {
                var q1 = ArcMidpoint2D(s, m, e, s, m);
                var q2 = ArcMidpoint2D(s, m, e, m, e);
                var segA = sm.Create3PointArc(s[0], s[1], 0, m[0], m[1], 0, q1[0], q1[1], 0);
                var segB = sm.Create3PointArc(m[0], m[1], 0, e[0], e[1], 0, q2[0], q2[1], 0);
                if (segA == null || segB == null) throw new Exception("split arc failed in " + name);
                segments.Add(segA);
                segments.Add(segB);
            }
            else
            {
                var seg = sm.Create3PointArc(s[0], s[1], 0, e[0], e[1], 0, m[0], m[1], 0);
                if (seg == null) throw new Exception("arc failed in " + name);
                segments.Add(seg);
            }
            idx++;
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

    static Member Describe(Dictionary<string, object> arch, int index, string name, double radius)
    {
        var a = Point(arch["a"]);
        var b = Point(arch["b"]);
        var arcs = ((object[])arch["arcs"]).Cast<Dictionary<string, object>>().ToList();
        var m = new Member { Type = (string)arch["type"], Name = name, Index = index, Foot = a, Far = b };
        m.Nodes.Add(a);
        m.Nodes.Add(b);

        double ux = b[0] - a[0], uz = b[2] - a[2], len = Math.Sqrt(ux * ux + uz * uz);
        foreach (var arc in new[] { arcs.First(), arcs.Last() })
        {
            var mid = Point(arc["mid"]);
            m.Samples.Add(new[] { mid[0] - uz / len * radius, mid[1], mid[2] + ux / len * radius });
        }
        if (arcs.Count == 3)
        {
            var top = Point(arcs[1]["mid"]);
            if (Math.Abs(top[0]) < 0.01 && Math.Abs(top[2]) < 0.01) m.Nodes.Add(top);
        }

        if (b[1] > 0.01)
        {
            bool corner = Math.Abs(a[0]) > 1 && Math.Abs(a[2]) > 1;
            bool sameSide = Math.Sign(a[0]) == Math.Sign(b[2]);
            m.Rank = (corner ? !sameSide : sameSide) ? 6 : 7;
        }
        else if (m.Type.StartsWith("Arch 22.36")) m.Rank = a[0] * a[2] < 0 ? 1 : 2;
        else if (m.Type.Contains("6.50 m high")) m.Rank = 3;
        else m.Rank = Math.Abs(a[0] - b[0]) < 0.001 ? 4 : 5;
        return m;
    }

    static List<Member[]> ThroughPairs(List<Member> members)
    {
        var through = members.Where(m => m.Rank == 6).ToList();
        return (from a in through
                from b in through
                where b.Index > a.Index && Distance(a.Far, b.Far) < 0.01
                select new[] { a, b }).ToList();
    }

    static DispatchWrapper MakeGroup(IEnumerable<object> segments, bool mitre)
    {
        var group = model.FeatureManager.CreateStructuralMemberGroup();
        group.Segments = segments.Select(s => new DispatchWrapper(s)).ToArray();
        group.MergeArcSegmentBodies = true;
        group.ApplyCornerTreatment = mitre;
        if (mitre) group.CornerTreatmentType = (int)swSolidworksWeldmentEndCondOptions_e.swEndConditionMiter;
        return new DispatchWrapper(group);
    }

    static List<IBody2> SolidBodies()
    {
        var bodies = (object[])((IPartDoc)model).GetBodies2((int)swBodyType_e.swSolidBody, false);
        return bodies == null ? new List<IBody2>() : bodies.Cast<IBody2>().ToList();
    }

    static double BodyVolume(IBody2 b)
    {
        if (b == null) return 0.0;
        var mp = (double[])b.GetMassProperties(1.0);
        return (mp != null && mp.Length > 3) ? mp[3] : 0.0;
    }

    static bool BoxContains(double[] box, double[] pt, double pad)
    {
        return box != null &&
               pt[0] >= box[0] - pad && pt[0] <= box[3] + pad &&
               pt[1] >= box[1] - pad && pt[1] <= box[4] + pad &&
               pt[2] >= box[2] - pad && pt[2] <= box[5] + pad;
    }

    static bool BoxesOverlap(double[] a, double[] b, double pad)
    {
        return a != null && b != null &&
               a[0] - pad <= b[3] && a[3] + pad >= b[0] &&
               a[1] - pad <= b[4] && a[4] + pad >= b[1] &&
               a[2] - pad <= b[5] && a[5] + pad >= b[2];
    }

    static bool Holds(IBody2 body, double[] box, Member m)
    {
        if (!m.Samples.Any(s => BoxContains(box, s, 0.015))) return false;
        var facesObj = (object[])body.GetFaces();
        if (facesObj == null) return false;
        var faces = facesObj.Cast<IFace2>().ToList();
        return m.Samples.Any(s => faces.Any(f =>
        {
            var p = (double[])f.GetClosestPointOn(s[0], s[1], s[2]);
            return p != null && Distance(p, s) < 0.001;
        }));
    }

    static void Log(List<string> log, string msg)
    {
        log.Add(msg);
        Console.WriteLine(msg);
        Console.Out.Flush();
    }

    public static string Build(string archesJson, string profile, string size, string outPart, string outIsoBmp, string outZoomBmp)
    {
        var log = new List<string>();
        try
        {
            Log(log, "Connecting to SolidWorks...");
            Connect();
            if (app.GetOpenDocumentByName(outPart) != null)
                app.CloseDoc(outPart);

            var serializer = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
            var arches = ((object[])serializer.DeserializeObject(File.ReadAllText(archesJson)))
                .Cast<Dictionary<string, object>>().ToList();

            // Unify center apex O across Rank 1, Rank 2, and Rank 3 to exact 0.000000 m
            object[] apexO = null;
            foreach (var arch in arches)
            {
                var t = (string)arch["type"];
                var a = Point(arch["a"]);
                if (t.StartsWith("Arch 22.36") && a[0] * a[2] < 0)
                {
                    var rank1Arc1 = (Dictionary<string, object>)((object[])arch["arcs"])[1];
                    apexO = (object[])rank1Arc1["mid"];
                    break;
                }
            }
            if (apexO != null)
            {
                foreach (var arch in arches)
                {
                    var t = (string)arch["type"];
                    var a = Point(arch["a"]);
                    bool isRank2 = t.StartsWith("Arch 22.36") && a[0] * a[2] > 0;
                    bool isRank3 = t.Contains("6.50 m high") && !t.StartsWith("Arch 22.36");
                    if (isRank2 || isRank3)
                    {
                        var arc1 = (Dictionary<string, object>)((object[])arch["arcs"])[1];
                        arc1["mid"] = apexO;
                    }
                }
            }

            var template = app.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart);
            model = (IModelDoc2)app.NewDocument(template, 0, 0, 0);
            if (model == null) throw new Exception("no new part from template " + template);
            model.FeatureManager.InsertWeldmentFeature();

            double radius = TubeRadius(size);
            var planes = new Dictionary<string, Feature>();
            var drawn = new List<object[]>();
            var counts = new Dictionary<string, int>();
            var members = new List<Member>();

            int number = 0;
            foreach (var arch in arches)
            {
                number++;
                var a = Point(arch["a"]);
                var b = Point(arch["b"]);
                double ux = b[0] - a[0], uz = b[2] - a[2], len = Math.Sqrt(ux * ux + uz * uz);
                double nx = -uz / len, nz = ux / len;
                if (nx < -1e-6 || (Math.Abs(nx) <= 1e-6 && nz < 0)) { nx = -nx; nz = -nz; }
                var key = string.Format(CultureInfo.InvariantCulture, "{0:0.000} {1:0.000} {2:0.000}", nx + 0.0, nz + 0.0, nx * a[0] + nz * a[2] + 0.0);
                if (!planes.ContainsKey(key)) planes[key] = VerticalPlane(a, b, "Arch plane " + (planes.Count + 1));

                var type = (string)arch["type"];
                counts[type] = counts.ContainsKey(type) ? counts[type] + 1 : 1;
                var m = Describe(arch, number, type + " - " + counts[type], radius);
                members.Add(m);

                bool splitApex = (m.Rank == 2 || m.Rank == 3);
                drawn.Add(ArchSketch(planes[key], (object[])arch["arcs"], splitApex, "Arch " + number.ToString("00")));
            }

            // Build ordered StructuralMemberGroups for ONE single Structural Member feature
            var groups = new List<DispatchWrapper>();
            var groupDesc = new List<string>();

            // Rank 1..5 in precedence order
            foreach (var m in members.Where(x => x.Rank <= 5).OrderBy(x => x.Rank).ThenBy(x => x.Index))
            {
                var segs = drawn[m.Index - 1];
                if (m.Rank == 2 || m.Rank == 3)
                {
                    // Split at center apex O into two independent groups so both cope onto Rank 1
                    groups.Add(MakeGroup(segs.Take(2), false));
                    groupDesc.Add(string.Format("G{0}: {1} (half A)", groups.Count, m.Name));
                    groups.Add(MakeGroup(segs.Skip(2).Take(2), false));
                    groupDesc.Add(string.Format("G{0}: {1} (half B)", groups.Count, m.Name));
                }
                else
                {
                    groups.Add(MakeGroup(segs, false));
                    groupDesc.Add(string.Format("G{0}: {1}", groups.Count, m.Name));
                }
            }

            // Rank 6: Through pairs across north and south side nodes (mitred)
            var pairs = ThroughPairs(members);
            foreach (var pair in pairs)
            {
                var path = drawn[pair[0].Index - 1].Concat(drawn[pair[1].Index - 1].Reverse());
                groups.Add(MakeGroup(path, true));
                groupDesc.Add(string.Format("G{0}: Through pair ({1} node, mitred)",
                    groups.Count, pair[0].Far[2] < 0 ? "north" : "south"));
            }

            // Rank 7: Remaining half arches
            foreach (var m in members.Where(x => x.Rank == 7).OrderBy(x => x.Index))
            {
                groups.Add(MakeGroup(drawn[m.Index - 1], false));
                groupDesc.Add(string.Format("G{0}: {1}", groups.Count, m.Name));
            }

            Log(log, string.Format("Inserting single Structural Member feature ({0} groups, {1})...", groups.Count, size));
            foreach (var d in groupDesc) Log(log, "  " + d);

            model.ClearSelection2(true);
            var weldFeat = model.FeatureManager.InsertStructuralWeldment5(
                profile,
                (int)swConnectedSegmentsOption_e.swConnectedSegments_CopedCut,
                false,
                groups.ToArray(),
                size);
            if (weldFeat == null) throw new Exception("InsertStructuralWeldment5 returned null");
            weldFeat.Name = "Primary Arches (" + size + ")";
            bool warn;
            int weldErr = weldFeat.GetErrorCode2(out warn);
            Log(log, string.Format("Feature '{0}' created: err={1}, warn={2}", weldFeat.Name, weldErr, warn));

            // Organize construction geometry into a folder and hide it
            model.ClearSelection2(true);
            bool anySel = false;
            foreach (var item in construction)
            {
                if (item.Select2(true, 0)) anySel = true;
            }
            if (anySel)
            {
                var folder = model.FeatureManager.InsertFeatureTreeFolder2(
                    (int)swFeatureTreeFolderType_e.swFeatureTreeFolder_Containing);
                if (folder != null)
                {
                    folder.Name = "Construction Geometry";
                    Log(log, "folder 'Construction Geometry': " + construction.Count + " items");
                }
            }
            foreach (var item in construction)
            {
                model.ClearSelection2(true);
                item.Select2(false, 0);
                if (item.GetTypeName2() == "RefPlane") model.BlankRefGeom();
                else model.BlankSketch();
            }
            construction.Clear();
            model.ClearSelection2(true);

            model.ForceRebuild3(false);

            // Cut list
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                if (f.GetTypeName2() != "SolidBodyFolder") continue;
                var bf = (IBodyFolder)f.GetSpecificFeature2();
                if (bf == null) continue;
                bf.SetAutomaticCutList(true);
                bf.UpdateCutList();
            }
            model.ForceRebuild3(false);

            var bodies = SolidBodies();
            var boxes = bodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
            var used = new Dictionary<string, int>();
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                for (var sub = (Feature)f.GetFirstSubFeature(); sub != null; sub = (Feature)sub.GetNextSubFeature())
                {
                    if (sub.GetTypeName2() != "CutListFolder") continue;
                    var bf = (IBodyFolder)sub.GetSpecificFeature2();
                    if (bf == null) continue;
                    int qty = bf.GetBodyCount();
                    if (qty == 0) continue;
                    string raw = "", length = "";
                    bool resolved = false;
                    var cpm = sub.CustomPropertyManager;
                    if (cpm != null) cpm.Get5("LENGTH", false, out raw, out length, out resolved);
                    var barr = (object[])bf.GetBodies();
                    if (barr != null && barr.Length > 0)
                    {
                        var body = (IBody2)barr[0];
                        var box = boxes.ContainsKey(body) ? boxes[body] : (double[])body.GetBodyBox();
                        var member = members.FirstOrDefault(m => Holds(body, box, m));
                        if (member != null)
                        {
                            var label = member.Type + (member.Rank == 2 || member.Rank == 3 ? ", half" : "");
                            used[label] = used.ContainsKey(label) ? used[label] + 1 : 1;
                            sub.Name = used[label] == 1 ? label : label + " (" + used[label] + ")";
                        }
                    }
                    Log(log, string.Format("cut list: {0} | qty {1} | LENGTH {2}", sub.Name, qty, length));
                }
            }

            // Verification assertions & diagnostics
            int weldFeats = 0, trimFeats = 0, delFeats = 0, iceFeats = 0, featErrs = 0;
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                string t = f.GetTypeName2();
                if (t == "WeldMemberFeat") weldFeats++;
                else if (t == "WeldmentTrimExtend") trimFeats++;
                else if (t == "DeleteBody") delFeats++;
                else if (t == "ICE") iceFeats++;
                bool w;
                int e = f.GetErrorCode2(out w);
                if (e != 0)
                {
                    featErrs++;
                    Log(log, string.Format("WARNING: feature '{0}' ({1}) err={2}", f.Name, t, e));
                }
            }
            Log(log, string.Format("features: WeldMemberFeat={0}, WeldmentTrimExtend={1}, DeleteBody={2}, ICE={3}, errors={4}",
                weldFeats, trimFeats, delFeats, iceFeats, featErrs));

            var bodyOwner = new Dictionary<IBody2, Member>();
            foreach (var b in bodies)
            {
                var owner = members.FirstOrDefault(m => Holds(b, boxes[b], m));
                if (owner != null) bodyOwner[b] = owner;
                else Log(log, string.Format("WARNING: unowned body {0} ({1:0.0} cm3)", b.Name, BodyVolume(b) * 1e6));
            }
            foreach (var m in members)
            {
                int cnt = bodies.Count(b => Holds(b, boxes[b], m));
                int expected = (m.Rank == 2 || m.Rank == 3) ? 2 : 1;
                if (cnt != expected)
                    Log(log, string.Format("WARNING: {0} has {1} bodies, expected {2}", m.Name, cnt, expected));
            }

            double worst = 0;
            int overlapping = 0;
            for (int i = 0; i < bodies.Count; i++)
            {
                var bi = bodies[i];
                for (int j = i + 1; j < bodies.Count; j++)
                {
                    var bj = bodies[j];
                    if (!BoxesOverlap(boxes[bi], boxes[bj], 0.001)) continue;
                    var ca = (IBody2)bi.Copy();
                    var cb = (Body2)bj.Copy();
                    if (ca == null || cb == null) continue;
                    int error;
                    var shared = (object[])ca.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT, cb, out error);
                    if (shared == null || shared.Length == 0) continue;
                    double vol = shared.Cast<IBody2>().Sum(s => BodyVolume(s)) * 1e6;
                    if (vol > worst) worst = vol;
                    if (vol > 1.0)
                    {
                        overlapping++;
                        Member ma, mb;
                        bodyOwner.TryGetValue(bi, out ma);
                        bodyOwner.TryGetValue(bj, out mb);
                        Log(log, string.Format("  overlap {0:0.0} cm3: {1} / {2}",
                            vol, ma != null ? ma.Name : bi.Name, mb != null ? mb.Name : bj.Name));
                    }
                }
            }

            var totalVol = bodies.Sum(b => BodyVolume(b));
            Log(log, string.Format("solid bodies: {0}, volume {1:0.000000} m3", bodies.Count, totalVol));
            Log(log, string.Format("overlapping pairs (>1 cm3): {0}, largest overlap {1:0.00} cm3", overlapping, worst));

            model.ShowNamedView2("", (int)swStandardViews_e.swIsometricView);
            model.ViewZoomtofit2();

            // Tighten shaded & wireframe tessellation to SolidWorks' minimum allowed deviation for a 20x10 m part
            int noOpt = (int)swUserPreferenceOption_e.swDetailingNoOptionSpecified;
            model.Extension.SetUserPreferenceInteger(
                (int)swUserPreferenceIntegerValue_e.swImageQualityShaded,
                noOpt,
                (int)swImageQualityShaded_e.swShadedImageQualityCustom);
            double iqLo = 0.0001, iqHi = 0.025;
            for (int k = 0; k < 20; k++)
            {
                double iqMid = (iqLo + iqHi) * 0.5;
                if (model.Extension.SetUserPreferenceDouble((int)swUserPreferenceDoubleValue_e.swImageQualityShadedDeviation, noOpt, iqMid))
                    iqHi = iqMid;
                else
                    iqLo = iqMid;
            }
            model.Extension.SetUserPreferenceDouble((int)swUserPreferenceDoubleValue_e.swImageQualityShadedDeviation, noOpt, iqHi);
            model.Extension.SetUserPreferenceToggle((int)swUserPreferenceToggle_e.swImageQualityWireframeHighCurveQuality, noOpt, true);
            model.Extension.SetUserPreferenceToggle((int)swUserPreferenceToggle_e.swImageQualityUseHighQualityEdgeSize, noOpt, true);
            model.Extension.SetUserPreferenceInteger((int)swUserPreferenceIntegerValue_e.swImageQualityWireframeValue, noOpt, 100);
            model.ForceRebuild3(false);
            model.GraphicsRedraw2();

            int iqMode = model.Extension.GetUserPreferenceInteger((int)swUserPreferenceIntegerValue_e.swImageQualityShaded, noOpt);
            double iqDev = model.Extension.GetUserPreferenceDouble((int)swUserPreferenceDoubleValue_e.swImageQualityShadedDeviation, noOpt);
            int iqWire = model.Extension.GetUserPreferenceInteger((int)swUserPreferenceIntegerValue_e.swImageQualityWireframeValue, noOpt);
            Log(log, string.Format("image quality: mode={0}, shaded_dev={1:0.000} mm, wireframe={2}", iqMode, iqDev * 1000.0, iqWire));

            int errors = 0, warnings = 0;
            bool saved = model.Extension.SaveAs(outPart, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, ref errors, ref warnings);
            Log(log, "saved " + saved + " errors " + errors + " warnings " + warnings);
            model.SaveBMP(outIsoBmp, 1600, 1000);

            // Zoom in on center apex O = (0, 6.5, 0) & side node H = (0, 5.5, ±5.16)
            model.ViewZoomTo2(-2.2, 4.5, -5.5, 2.2, 6.8, 1.5);
            model.SaveBMP(outZoomBmp, 1600, 1000);

            return string.Join("\n", log);
        }
        catch (Exception ex)
        {
            Log(log, "EXCEPTION: " + ex.ToString());
            throw;
        }
    }
}
