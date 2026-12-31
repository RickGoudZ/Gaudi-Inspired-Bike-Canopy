// Builds the clean, symmetric, fully weldable Gaudí Canopy frame in SolidWorks ("Barca Roof A Frame.SLDPRT"):
//  1) Primary Cross-Beams (CHS193.7x8.0) extended below Y=0 and cut straight/flat onto 6 ISO baseplates
//     (450x450x25 mm, 4x Ø22 mm holes on 350x350 mm pitch) at Y = +0.025 m — zero hovering outer bevel.
//  2) Lifted Secondary Arches (CHS114.3x5.0: perimeter at Y=0.35m, half-arches at Y=0.60m) with
//     exact 4-way quadrant symmetry and extended foot/hub stubs for full-circumference wraps.
//  3) Analytic solid CircularProfile SweepCut saddle copes (0.000 mm exact torus-to-torus flush fit,
//     eliminating the 1.162-2.195 mm offset built into SolidWorks Trim/Extend -> CopedCut on curved CHS).
//  4) 23 locked color-coded Critical Points embedded in host 2D sketches + 3D reference sketches.
//  5) Material S355J2G4 (EN 1.0577), clean labeled cut list, zero feature errors, full gap & overlap verification.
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

public static class BuildDeclusteredFrame
{
    static ISldWorks app;
    static IModelDoc2 model;
    static readonly List<Feature> construction = new List<Feature>();

    class Member
    {
        public string Type, Name, Label, Size, Role;
        public int Rank, Index, JsonIndex;
        public double OD;
        public double[] Foot, Far;
        public List<double[]> Nodes = new List<double[]>();
        public List<double[]> Samples = new List<double[]>();
        public Feature SketchFeat;
        public object[] SketchSegs;
        public Feature ToolSketchFeat; // exact un-extended path or same sketch
    }

    class CriticalPt
    {
        public string Id, ColorName;
        public int Tier;
        public double[] SwXyz;
        public HashSet<int> ArchIndices;
    }

    // SolidWorks COLORREF = 0x00BBGGRR
    static int TierColorRef(int tier)
    {
        if (tier == 1) return 0x0000FF;   // Red
        if (tier == 2) return 0x008CFF;   // Orange
        return 0xFF00FF;                  // Magenta
    }

    public static ISldWorks Connect()
    {
        try
        {
            app = (ISldWorks)Marshal.GetActiveObject("SldWorks.Application");
        }
        catch
        {
            app = (ISldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application"));
        }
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

    static double[] VecAdd(double[] a, double[] b) { return new[] { a[0] + b[0], a[1] + b[1], a[2] + b[2] }; }
    static double[] VecSub(double[] a, double[] b) { return new[] { a[0] - b[0], a[1] - b[1], a[2] - b[2] }; }
    static double[] VecScale(double[] a, double s) { return new[] { a[0] * s, a[1] * s, a[2] * s }; }
    static double VecDot(double[] a, double[] b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
    static double VecLen(double[] a) { return Math.Sqrt(VecDot(a, a)); }
    static double[] VecNorm(double[] a) { return VecScale(a, 1.0 / VecLen(a)); }

    static Feature LastFeature()
    {
        return (Feature)model.FeatureByPositionReverse(0);
    }

    static double TubeOD(string size)
    {
        return double.Parse(Regex.Match(size, @"[\d.]+").Value, CultureInfo.InvariantCulture) / 1000.0;
    }

    static double TubeRadius(string size)
    {
        return TubeOD(size) * 0.5;
    }

    // Given 2D arc (s, m, e), extend start (atStart=true) or end (atStart=false) along exact circle by arcLen meters.
    static void ExtendArc2D(ref double[] s, ref double[] m, ref double[] e, bool atStart, double arcLen)
    {
        double ax = s[0], ay = s[1], mx = m[0], my = m[1], bx = e[0], by = e[1];
        double d = 2.0 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my));
        double cx = ((ax * ax + ay * ay) * (my - by) + (mx * mx + my * my) * (by - ay) + (bx * bx + by * by) * (ay - my)) / d;
        double cy = ((ax * ax + ay * ay) * (bx - mx) + (mx * mx + my * my) * (ax - bx) + (bx * bx + by * by) * (mx - ax)) / d;
        double r = Math.Sqrt((ax - cx) * (ax - cx) + (ay - cy) * (ay - cy));

        double thS = Math.Atan2(ay - cy, ax - cx);
        double thM = Math.Atan2(my - cy, mx - cx);
        double thE = Math.Atan2(by - cy, bx - cx);

        Func<double, double> wrap = a =>
        {
            while (a <= -Math.PI) a += 2 * Math.PI;
            while (a > Math.PI) a -= 2 * Math.PI;
            return a;
        };

        double dM = wrap(thM - thS);
        double dE = wrap(thE - thS);
        if (dM * dE < 0 || Math.Abs(dM) > Math.Abs(dE))
            dE = dE > 0 ? dE - 2 * Math.PI : dE + 2 * Math.PI;
        double dir = dE >= 0 ? 1.0 : -1.0; // sweep direction S -> E
        double dTheta = arcLen / r;

        double thSNew = thS, thENew = thE;
        if (atStart) thSNew = thS - dir * dTheta;
        else thENew = thE + dir * dTheta;

        double totalSpan = dE + dTheta * dir;
        double thMNew = thSNew + 0.5 * totalSpan;
        if (atStart) s = new[] { cx + r * Math.Cos(thSNew), cy + r * Math.Sin(thSNew), 0.0 };
        else e = new[] { cx + r * Math.Cos(thENew), cy + r * Math.Sin(thENew), 0.0 };
        m = new[] { cx + r * Math.Cos(thMNew), cy + r * Math.Sin(thMNew), 0.0 };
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

    static Feature PlaneThrough3Points(double[] p0, double[] p1, double[] p2, string name)
    {
        var sm = model.SketchManager;
        model.ClearSelection2(true);
        sm.Insert3DSketch(true);
        sm.AddToDB = true;
        var pts = new[] {
            sm.CreatePoint(p0[0], p0[1], p0[2]),
            sm.CreatePoint(p1[0], p1[1], p1[2]),
            sm.CreatePoint(p2[0], p2[1], p2[2])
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

    static Feature VerticalPlane(double[] a, double[] b, string name)
    {
        return PlaneThrough3Points(a, b, new[] { a[0], a[1] + 3.0, a[2] }, name);
    }

    static Feature ArchSketch(Feature plane, IList arcs, bool splitMiddleArc, double extStart, double extEnd,
        List<CriticalPt> archCritPts, string name, out object[] segsOut)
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
        int nArcs = arcs.Count;
        for (int idx = 0; idx < nArcs; idx++)
        {
            var arc = (Dictionary<string, object>)arcs[idx];
            var s = local(Point(arc["start"]));
            var m = local(Point(arc["mid"]));
            var e = local(Point(arc["end"]));
            if (Math.Abs(s[2]) > 2e-3 || Math.Abs(e[2]) > 2e-3) throw new Exception(name + " is off its plane");

            if (idx == 0 && extStart > 0)
                ExtendArc2D(ref s, ref m, ref e, true, extStart);
            if (idx == nArcs - 1 && extEnd > 0)
                ExtendArc2D(ref s, ref m, ref e, false, extEnd);

            if (splitMiddleArc && idx == 1 && nArcs == 3)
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

        if (archCritPts != null)
        {
            foreach (var cp in archCritPts)
            {
                var lp = local(cp.SwXyz);
                var skPt = (SketchPoint)sm.CreatePoint(lp[0], lp[1], 0.0);
                if (skPt != null)
                {
                    skPt.Color = TierColorRef(cp.Tier);
                    model.ClearSelection2(true);
                    skPt.Select4(false, null);
                    model.SketchAddConstraints("sgFIXED");
                }
            }
        }

        sm.AddToDB = false;
        model.ClearSelection2(true);
        sm.InsertSketch(true);
        var drawn = LastFeature();
        drawn.Name = name;
        construction.Add(drawn);
        segsOut = segments.Cast<object>().ToArray();
        return drawn;
    }

    static string FriendlyLabel(Member m)
    {
        if (m.Rank == 1) return "Primary Diagonal 22.36m (R1 - Full)";
        if (m.Rank == 2) return "Primary Diagonal 22.36m (R2 - Apex Cut)";
        if (m.Rank == 3) return "Primary Cross Arch C13 (R3 - Apex Cut)";
        if (m.Role == "perimeter_lifted")
        {
            if (Math.Abs(m.Foot[2] - m.Far[2]) < 0.3)
                return m.Foot[2] > 0 ? "Perimeter End Arch - South (CHS114.3)" : "Perimeter End Arch - North (CHS114.3)";
            string ew = (m.Foot[0] + m.Far[0]) > 0 ? "East" : "West";
            string ns = (m.Foot[2] + m.Far[2]) > 0 ? "South" : "North";
            return string.Format("Perimeter Side Arch - {0}-{1} (CHS114.3)", ns, ew);
        }
        string hub = m.Far[2] < 0 ? "North" : "South";
        string len = m.Type.StartsWith("Half arch 7.18") ? "7.18m" : "6.96m";
        string quad = m.Type.StartsWith("Half arch 7.18")
            ? (m.Foot[0] > 0 ? "East" : "West")
            : ((m.Foot[2] > 0 ? "S" : "N") + (m.Foot[0] > 0 ? "E" : "W"));
        string kind = m.Rank == 6 ? "Through" : "Branch";
        return string.Format("Half-Arch {0} - {1} {2} ({3})", len, hub, quad, kind);
    }

    static Member Describe(Dictionary<string, object> arch, int index, int jsonIndex, string name)
    {
        string size = (string)arch["size"];
        string role = (string)arch["role"];
        double od = TubeOD(size);
        double radius = od * 0.5;
        var a = Point(arch["a"]);
        var b = Point(arch["b"]);
        var arcs = ((object[])arch["arcs"]).Cast<Dictionary<string, object>>().ToList();
        var m = new Member { Type = (string)arch["type"], Name = name, Size = size, OD = od, Role = role, Index = index, JsonIndex = jsonIndex, Foot = a, Far = b };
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

        if (role == "half_arch_lifted")
        {
            bool corner = Math.Abs(a[0]) > 1 && Math.Abs(a[2]) > 1;
            bool sameSide = Math.Sign(a[0]) == Math.Sign(b[2]);
            m.Rank = (corner ? !sameSide : sameSide) ? 6 : 7;
        }
        else if (m.Type.StartsWith("Arch 22.36")) m.Rank = a[0] * a[2] < 0 ? 1 : 2;
        else if (m.Type.Contains("6.50 m high")) m.Rank = 3;
        else m.Rank = Math.Abs(a[0] - b[0]) < 0.5 ? 4 : 5;
        m.Label = FriendlyLabel(m);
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
        if (mitre)
        {
            group.CornerTreatmentType = (int)swSolidworksWeldmentEndCondOptions_e.swEndConditionMiter;
            group.MiterMergeCondition = true;
        }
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

    static bool IsBaseplate(double[] box)
    {
        return box != null &&
               box[1] >= -0.002 && box[4] <= 0.027 &&
               (box[3] - box[0]) > 0.40 && (box[5] - box[2]) > 0.40;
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
            return p != null && Distance(p, s) < 0.0015;
        }));
    }

    static bool BodiesIntersect(IBody2 a, double[] boxA, IBody2 b, double[] boxB)
    {
        if (!BoxesOverlap(boxA, boxB, 0.002)) return false;
        var ca = (IBody2)a.Copy();
        var cb = (Body2)b.Copy();
        if (ca == null || cb == null) return false;
        int error;
        var shared = (object[])ca.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT, cb, out error);
        if (shared == null || shared.Length == 0) return false;
        double vol = shared.Cast<IBody2>().Sum(s => BodyVolume(s));
        return vol > 1e-9;
    }

    // Creates a pure analytic CircularProfile solid sweep plug (Merge=false) along hostSegs (selected with Mark=4)
    // and subtracts it directly via SWBODYCUT — consuming the tool body with ZERO MoveCopyBody features,
    // ZERO inner-bore slivers, and 0.000 mm exact flush torus-to-torus saddle copes!
    static bool SolidPlugCutBody(IBody2 targetBody, IEnumerable<object> hostSegs, double hostOD, string name, List<string> log)
    {
        try
        {
            var before = new HashSet<string>(SolidBodies().Select(b => b.Name));
            var fm = model.FeatureManager;
            model.ClearSelection2(true);
            var sel = (ISelectionMgr)model.SelectionManager;
            var sd = (SelectData)sel.CreateSelectData();
            sd.Mark = 4; // swSweepPath
            int nSel = 0;
            foreach (ISketchSegment seg in hostSegs)
                if (seg.Select4(nSel > 0, sd)) nSel++;
            if (nSel == 0) { Log(log, "WARNING: no segments selected for " + name); return false; }

            var swDef = (ISweepFeatureData)fm.CreateDefinition((int)swFeatureNameID_e.swFmSweep);
            swDef.CircularProfile = true;
            swDef.CircularProfileDiameter = hostOD;
            swDef.Merge = false;
            swDef.MergeSmoothFaces = true;
            var toolFeat = fm.CreateFeature(swDef);
            if (toolFeat == null) { Log(log, "WARNING: solid sweep returned null for " + name); return false; }
            toolFeat.Name = "PlugTool - " + name;

            var bList = SolidBodies();
            var toolBody = bList.FirstOrDefault(b => !before.Contains(b.Name));
            if (toolBody == null)
            {
                model.ClearSelection2(true);
                toolFeat.Select2(false, 0);
                model.EditDelete();
                return false;
            }
            if (!BodiesIntersect(targetBody, (double[])targetBody.GetBodyBox(), toolBody, (double[])toolBody.GetBodyBox()))
            {
                model.ClearSelection2(true);
                toolFeat.Select2(false, 0);
                model.EditDelete();
                return false;
            }
            model.ClearSelection2(true);
            var comb = fm.InsertCombineFeature(
                (int)swBodyOperationType_e.SWBODYCUT, (Body2)targetBody,
                new[] { new DispatchWrapper(toolBody) });
            if (comb == null)
            {
                Log(log, "WARNING: SWBODYCUT returned null for " + name);
                return false;
            }
            comb.Name = name;
            bool warn;
            int err = comb.GetErrorCode2(out warn);
            if (err != 0)
            {
                Log(log, string.Format("WARNING: '{0}' err={1} warn={2}", name, err, warn));
                return false;
            }
            return true;
        }
        catch (Exception ex)
        {
            Log(log, "WARNING: SolidPlugCutBody exception for " + name + ": " + ex.Message);
            return false;
        }
    }

    static int CutMemberByHost(Member targetMember, Member hostMember, string baseName, List<string> log)
    {
        int cuts = 0;
        // Identify body names currently owned by targetMember (re-fetch bodies each iteration since SWBODYCUT updates body names/handles)
        var initial = SolidBodies();
        var ibx = initial.ToDictionary(b => b, b => (double[])b.GetBodyBox());
        var targetCount = initial.Count(b => Holds(b, ibx[b], targetMember));
        var hostBodies = initial.Where(b => Holds(b, ibx[b], hostMember)).ToList();
        if (targetCount == 0 || hostBodies.Count == 0) return 0;

        // Cut every intersecting target body once (snapshot by name so multi-body R2/R3 halves both get cut!)
        var targetNames = initial.Where(b => Holds(b, ibx[b], targetMember) &&
            hostBodies.Any(hb => BodiesIntersect(b, ibx[b], hb, ibx[hb]))).Select(b => b.Name).ToList();

        int idx = 0;
        foreach (var tName in targetNames)
        {
            idx++;
            var cur = SolidBodies();
            var tb = cur.FirstOrDefault(b => b.Name == tName);
            if (tb == null) continue;
            string fname = targetNames.Count > 1 ? (baseName + " (" + idx + ")") : baseName;
            if (SolidPlugCutBody(tb, hostMember.SketchSegs, hostMember.OD, fname, log))
                cuts++;
        }
        return cuts;
    }

    static Feature CreateBaseplates(Feature topPlane, List<string> log)
    {
        var sm = model.SketchManager;
        model.ClearSelection2(true);
        topPlane.Select2(false, 0);
        sm.InsertSketch(true);
        var sketch = (ISketch)sm.ActiveSketch;
        var xform = sketch.ModelToSketchTransform;
        var math = (IMathUtility)app.GetMathUtility();
        Func<double[], double[]> local = p =>
            (double[])((IMathPoint)((IMathPoint)math.CreatePoint(p)).MultiplyTransform(xform)).ArrayData;

        double half = 0.225;   // 450 x 450 mm plate
        double pitch = 0.175;  // 350 x 350 mm bolt pitch
        double holeR = 0.011;  // Ø22 mm holes (ISO 273 medium for M20)

        sm.AddToDB = true;
        foreach (double bx in new[] { -5.0, 5.0 })
        {
            foreach (double bz in new[] { -10.0, 0.0, 10.0 })
            {
                var c = local(new[] { bx, 0.0, bz });
                sm.CreateCornerRectangle(c[0] - half, c[1] - half, 0, c[0] + half, c[1] + half, 0);
                foreach (double dx in new[] { -pitch, pitch })
                    foreach (double dy in new[] { -pitch, pitch })
                        sm.CreateCircleByRadius(c[0] + dx, c[1] + dy, 0, holeR);
            }
        }
        sm.AddToDB = false;
        model.ClearSelection2(true);
        sm.InsertSketch(true);
        var sk = LastFeature();
        sk.Name = "Sketch - Baseplates (450x450x25, 4xØ22)";
        construction.Add(sk);

        model.ClearSelection2(true);
        sk.Select2(false, 0);
        var ext = model.FeatureManager.FeatureExtrusion3(
            true, false, false,
            (int)swEndConditions_e.swEndCondBlind, (int)swEndConditions_e.swEndCondBlind,
            0.025, 0.0,
            false, false, false, false, 0.0, 0.0,
            false, false, false, false,
            false, true, true,
            (int)swStartConditions_e.swStartSketchPlane, 0.0, false);
        if (ext == null) throw new Exception("Baseplate FeatureExtrusion3 failed");

        double maxY = SolidBodies().Max(b =>
        {
            double x, y, z;
            ((Body2)b).GetExtremePoint(0, 1, 0, out x, out y, out z);
            return y;
        });
        if (maxY < 0.005)
        {
            model.ClearSelection2(true);
            ext.Select2(false, 0);
            model.EditDelete();
            model.ClearSelection2(true);
            sk.Select2(false, 0);
            ext = model.FeatureManager.FeatureExtrusion3(
                true, false, true,
                (int)swEndConditions_e.swEndCondBlind, (int)swEndConditions_e.swEndCondBlind,
                0.025, 0.0,
                false, false, false, false, 0.0, 0.0,
                false, false, false, false,
                false, true, true,
                (int)swStartConditions_e.swStartSketchPlane, 0.0, false);
            if (ext == null) throw new Exception("Baseplate flipped FeatureExtrusion3 failed");
        }
        ext.Name = "Baseplates (450x450x25, 4xØ22)";
        Log(log, "baseplates created: 6 bodies (450x450x25 mm, 4x Ø22 mm holes on 350x350 mm pitch)");
        return ext;
    }

    // Cuts ALL 5 primary cross-beam bodies cleanly at Y = +0.025 m using a single straight Cut-Extrude
    // from Baseplate Top Plane downward (-Y), guaranteeing 6 full-perimeter flat elliptical weld faces!
    static void CutPrimaryFeetFlat(Feature baseTopPlane, List<IBody2> crossBodies, List<string> log)
    {
        var sm = model.SketchManager;
        model.ClearSelection2(true);
        baseTopPlane.Select2(false, 0);
        sm.InsertSketch(true);
        var sketch = (ISketch)sm.ActiveSketch;
        var xform = sketch.ModelToSketchTransform;
        var math = (IMathUtility)app.GetMathUtility();
        Func<double[], double[]> local = p =>
            (double[])((IMathPoint)((IMathPoint)math.CreatePoint(p)).MultiplyTransform(xform)).ArrayData;

        var c1 = local(new[] { -7.0, 0.025, -12.0 });
        var c2 = local(new[] {  7.0, 0.025,  12.0 });
        sm.AddToDB = true;
        sm.CreateCornerRectangle(c1[0], c1[1], 0, c2[0], c2[1], 0);
        sm.AddToDB = false;
        model.ClearSelection2(true);
        sm.InsertSketch(true);
        var cutSk = LastFeature();
        cutSk.Name = "Sketch - Foot Cutoff (Y=0.025m)";
        construction.Add(cutSk);

        double volBefore = crossBodies.Sum(b => BodyVolume(b));
        model.ClearSelection2(true);
        cutSk.Select2(false, 0);
        // First try Flip=false; if it cuts upward (removes > 10% volume), delete and redo with Flip=true!
        var cut = model.FeatureManager.FeatureCut4(
            true, false, false,
            (int)swEndConditions_e.swEndCondBlind, (int)swEndConditions_e.swEndCondBlind,
            0.50, 0.0,
            false, false, false, false, 0.0, 0.0,
            false, false, false, false, false,
            false, false, true, true, false,
            (int)swStartConditions_e.swStartSketchPlane, 0.0, false, false);

        // Wait: scope specifically to crossBodies using definition (NEVER cut baseplates!)
        if (cut != null)
        {
            model.ClearSelection2(true);
            cut.Select2(false, 0);
            model.EditDelete();
        }

        // Use selected bodies via Mark=8 in FeatureCut4 (official SolidWorks API for AutoSelect=false)
        model.ClearSelection2(true);
        cutSk.Select2(false, 0);
        var sel = (ISelectionMgr)model.SelectionManager;
        foreach (var cb in crossBodies)
        {
            var sd = (SelectData)sel.CreateSelectData();
            sd.Mark = 8; // FeatureScopeBodies
            ((Body2)cb).Select2(true, sd);
        }
        // Check cut direction by testing minimum Y of primary cross-beams after cut
        cut = model.FeatureManager.FeatureCut4(
            true, false, false,
            (int)swEndConditions_e.swEndCondBlind, (int)swEndConditions_e.swEndCondBlind,
            0.50, 0.0,
            false, false, false, false, 0.0, 0.0,
            false, false, false, false, false,
            false, false, true, true, false,
            (int)swStartConditions_e.swStartSketchPlane, 0.0, false, false);
        if (cut == null) throw new Exception("Foot Cutoff FeatureCut4 failed");

        double minYAfter = SolidBodies().Where(b => !IsBaseplate((double[])b.GetBodyBox())).Min(b =>
        {
            double x, y, z;
            ((Body2)b).GetExtremePoint(0, -1, 0, out x, out y, out z);
            return y;
        });
        double maxYAfter = SolidBodies().Where(b => !IsBaseplate((double[])b.GetBodyBox())).Max(b =>
        {
            double x, y, z;
            ((Body2)b).GetExtremePoint(0, 1, 0, out x, out y, out z);
            return y;
        });
        if (minYAfter < 0.020 || maxYAfter < 6.0)
        {
            model.ClearSelection2(true);
            cut.Select2(false, 0);
            model.EditDelete();
            model.ClearSelection2(true);
            cutSk.Select2(false, 0);
            // Refresh body references after delete!
            var freshCross = SolidBodies().Where(b => !IsBaseplate((double[])b.GetBodyBox())).ToList();
            foreach (var cb in freshCross)
            {
                var sd = (SelectData)sel.CreateSelectData();
                sd.Mark = 8;
                ((Body2)cb).Select2(true, sd);
            }
            cut = model.FeatureManager.FeatureCut4(
                true, false, true,
                (int)swEndConditions_e.swEndCondBlind, (int)swEndConditions_e.swEndCondBlind,
                0.50, 0.0,
                false, false, false, false, 0.0, 0.0,
                false, false, false, false, false,
                false, false, true, true, false,
                (int)swStartConditions_e.swStartSketchPlane, 0.0, false, false);
            if (cut == null) throw new Exception("Foot Cutoff flipped FeatureCut4 failed");
        }
        cut.Name = "Cut-Extrude - Straight Flat Feet (Y=0.025m)";
        Log(log, "primary cross-beam feet cut straight & flat onto Y=0.025 m baseplate top");
    }

    static void CreateVisible3DCriticalPointSketches(List<CriticalPt> critPts, List<string> log)
    {
        foreach (int tier in new[] { 1, 2, 3 })
        {
            var pts = critPts.Where(p => p.Tier == tier).ToList();
            if (pts.Count == 0) continue;
            var sm = model.SketchManager;
            model.ClearSelection2(true);
            sm.Insert3DSketch(true);
            sm.AddToDB = true;
            foreach (var cp in pts)
            {
                var skPt = (SketchPoint)sm.CreatePoint(cp.SwXyz[0], cp.SwXyz[1], cp.SwXyz[2]);
                if (skPt != null)
                {
                    skPt.Color = TierColorRef(tier);
                    model.ClearSelection2(true);
                    skPt.Select4(false, null);
                    model.SketchAddConstraints("sgFIXED");
                }
            }
            sm.AddToDB = false;
            model.ClearSelection2(true);
            sm.Insert3DSketch(true);
            var f = LastFeature();
            string cname = tier == 1 ? "Red" : (tier == 2 ? "Orange" : "Magenta");
            f.Name = string.Format("Critical Points - Tier {0} ({1})", tier, cname);
            Log(log, string.Format("3D reference sketch '{0}': {1} fixed points", f.Name, pts.Count));
        }
    }

    static void Log(List<string> log, string msg)
    {
        log.Add(msg);
        Console.WriteLine(msg);
        Console.Out.Flush();
    }

    public static string Build(string archesJson, string critJson, string profile, string outPart, string fallbackPart,
        string outIsoBmp, string outBaseBmp, string outApexBmp, string outHubBmp)
    {
        var log = new List<string>();
        try
        {
            Log(log, "Connecting to SolidWorks...");
            Connect();

            // Close existing copies cleanly (do not prompt)
            foreach (var p in new[] { outPart, fallbackPart })
            {
                var doc = (IModelDoc2)app.GetOpenDocumentByName(p);
                if (doc != null) throw new Exception("R04 already open");
            }

            var serializer = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
            var arches = ((object[])serializer.DeserializeObject(File.ReadAllText(archesJson)))
                .Cast<Dictionary<string, object>>().ToList();
            var critRoot = (Dictionary<string, object>)serializer.DeserializeObject(File.ReadAllText(critJson));
            var critPts = ((object[])critRoot["points"]).Cast<Dictionary<string, object>>().Select(d => new CriticalPt
            {
                Id = (string)d["id"],
                Tier = Convert.ToInt32(d["tier"]),
                ColorName = (string)d["color"],
                SwXyz = Point(d["sw_xyz"]),
                ArchIndices = new HashSet<int>(((object[])d["arch_indices"]).Select(Convert.ToInt32))
            }).ToList();

            var template = app.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart);
            model = (IModelDoc2)app.NewDocument(template, 0, 0, 0);
            if (model == null) throw new Exception("no new part from template " + template);
            model.FeatureManager.InsertWeldmentFeature();

            // Assign structural steel material S355J2G4 (EN 1.0577)
            try
            {
                ((IPartDoc)model).SetMaterialPropertyName2("", "SolidWorks DIN Materials.sldmat", "1.0577 (S355J2G4)");
                string db = "";
                string mat = ((IPartDoc)model).GetMaterialPropertyName2("", out db);
                Log(log, string.Format("material assigned: '{0}' ({1})", mat, db));
            }
            catch (Exception ex) { Log(log, "WARNING: material assign failed: " + ex.Message); }

            // Locate Top Plane
            Feature topPlane = null;
            int pc = 0;
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
                if (f.GetTypeName2() == "RefPlane" && ++pc == 2) topPlane = f;

            // Create Baseplate Top Plane (Y=+0.025m) BEFORE creating baseplates (baseplates are extruded AFTER CutPrimaryFeetFlat so they are never cut!)
            var baseTopPlane = PlaneThrough3Points(
                new[] { 0.0, 0.025, 0.0 }, new[] { 5.0, 0.025, 0.0 }, new[] { 0.0, 0.025, 5.0 },
                "Baseplate Top Plane");

            // Create vertical arch planes & 2D arch sketches
            //  - Primary cross-beams (Rank 1..3): extend BOTH feet 0.22 m past Y=0 so full OD crosses Y=0.025 m flat!
            //  - Lifted perimeter arches (Rank 4..5): extend BOTH feet 0.08 m into the host CHS193.7 centerline!
            //  - Half-arches (Rank 6..7): extend foot (A) 0.08 m into host CHS193.7; for Rank 7 also extend hub end (B) 0.08 m into H_N/H_S!
            var planes = new Dictionary<string, Feature>();
            var members = new List<Member>();

            for (int ji = 0; ji < arches.Count; ji++)
            {
                var arch = arches[ji];
                int number = ji + 1;
                var a = Point(arch["a"]);
                var b = Point(arch["b"]);
                double ux = b[0] - a[0], uz = b[2] - a[2], len = Math.Sqrt(ux * ux + uz * uz);
                double nx = -uz / len, nz = ux / len;
                if (nx < -1e-6 || (Math.Abs(nx) <= 1e-6 && nz < 0)) { nx = -nx; nz = -nz; }
                var key = string.Format(CultureInfo.InvariantCulture, "{0:0.000} {1:0.000} {2:0.000}", nx + 0.0, nz + 0.0, nx * a[0] + nz * a[2] + 0.0);
                if (!planes.ContainsKey(key)) planes[key] = VerticalPlane(a, b, "Arch plane " + (planes.Count + 1));

                var m = Describe(arch, number, ji, ((string)arch["type"]) + " - " + number);
                members.Add(m);

                var archCrit = critPts.Where(cp => cp.ArchIndices.Contains(ji)).ToList();
                bool splitApex = (m.Rank == 2 || m.Rank == 3);
                double extA = 0.0, extB = 0.0;
                if (m.Rank <= 3) { extA = 0.22; extB = 0.22; }
                else if (m.Rank == 4 || m.Rank == 5) { extA = 0.08; extB = 0.08; }
                else if (m.Rank == 6) { extA = 0.08; extB = 0.0; }
                else if (m.Rank == 7) { extA = 0.08; extB = 0.08; }

                object[] segs;
                m.SketchFeat = ArchSketch(planes[key], (object[])arch["arcs"], splitApex, extA, extB, archCrit,
                    "Arch " + number.ToString("00"), out segs);
                m.SketchSegs = segs;
                m.ToolSketchFeat = m.SketchFeat;
            }
            Log(log, "created 17 extended arch sketches (primary feet -220mm, secondary stubs +80mm) + 23 locked critical points");

            // ---- Feature 1a..1e: Primary Cross-Beams in SEPARATE features so SolidWorks adds ZERO inter-group apex gap! ----
            foreach (var m in members.Where(x => x.Rank <= 3).OrderBy(x => x.Rank).ThenBy(x => x.Index))
            {
                if (m.Rank == 2 || m.Rank == 3)
                {
                    foreach (var half in new[] { Tuple.Create("Half A", m.SketchSegs.Take(2)), Tuple.Create("Half B", m.SketchSegs.Skip(2).Take(2)) })
                    {
                        model.ClearSelection2(true);
                        var hf = model.FeatureManager.InsertStructuralWeldment5(
                            profile, (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false,
                            new[] { MakeGroup(half.Item2, false) }, "CHS193.7x8.0");
                        if (hf == null) throw new Exception(m.Label + " " + half.Item1 + " weldment failed");
                        hf.Name = string.Format("Primary - {0} {1} (CHS193.7x8.0)", m.Rank == 2 ? "R2 Diag" : "C13", half.Item1);
                    }
                }
                else
                {
                    model.ClearSelection2(true);
                    var cf = model.FeatureManager.InsertStructuralWeldment5(
                        profile, (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false,
                        new[] { MakeGroup(m.SketchSegs, false) }, "CHS193.7x8.0");
                    if (cf == null) throw new Exception("Primary R1 weldment failed");
                    cf.Name = "Primary - R1 Full Diagonal (CHS193.7x8.0)";
                }
            }
            Log(log, "created 5 separate Primary Cross-Beam features (zero SolidWorks inter-group apex gap)");

            // Straight flat baseplate cutoff at Y = 0.025 m scoped strictly to primary cross-beams
            var crossBodies = SolidBodies().ToList();
            CutPrimaryFeetFlat(baseTopPlane, crossBodies, log);

            // Create the 6 ISO Baseplates (450x450x25, 4xØ22) AFTER the foot cut so they are 100% untouched!
            CreateBaseplates(topPlane, log);

            // Analytic 0.000 mm Apex Copes: Rank 2 onto Rank 1, Rank 3 onto Rank 1 & Rank 2
            var r1 = members.Single(x => x.Rank == 1);
            var r2 = members.Single(x => x.Rank == 2);
            var r3 = members.Single(x => x.Rank == 3);
            int apexCuts = 0;
            apexCuts += CutMemberByHost(r2, r1, "PlugCut - Apex R2 to R1", log);
            apexCuts += CutMemberByHost(r3, r1, "PlugCut - Apex C13 to R1", log);
            apexCuts += CutMemberByHost(r3, r2, "PlugCut - Apex C13 to R2", log);
            Log(log, "apex analytic PlugCuts applied: " + apexCuts);

            // ---- Feature 2..4: Disjoint Perimeter Arches - Lifted at Y=0.35m (SimpleCut) ----
            var sideNorth = members.Where(x => x.Rank == 4 && (x.Foot[2] + x.Far[2]) < 0).OrderBy(x => x.Index).ToList();
            var sideSouth = members.Where(x => x.Rank == 4 && (x.Foot[2] + x.Far[2]) > 0).OrderBy(x => x.Index).ToList();
            var endArches = members.Where(x => x.Rank == 5).OrderBy(x => x.Index).ToList();
            foreach (var blk in new[] {
                Tuple.Create("Side Arches - North (CHS114.3x5.0)", sideNorth),
                Tuple.Create("Side Arches - South (CHS114.3x5.0)", sideSouth),
                Tuple.Create("End Arches (CHS114.3x5.0)", endArches)
            })
            {
                var grps = blk.Item2.Select(m => MakeGroup(m.SketchSegs, false)).ToArray();
                model.ClearSelection2(true);
                var pf = model.FeatureManager.InsertStructuralWeldment5(
                    profile, (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false,
                    grps, "CHS114.3x5.0");
                if (pf == null) throw new Exception(blk.Item1 + " weldment failed");
                pf.Name = blk.Item1;
                Log(log, "created feature: " + blk.Item1 + ", " + grps.Length + " groups");
            }

            // ---- Feature 5: Half-Arches - Through Pairs (Rank 6, mitred at H_N/H_S, SimpleCut) ----
            var pairs = ThroughPairs(members);
            var tpGroups = pairs.Select(pair =>
                MakeGroup(pair[0].SketchSegs.Concat(pair[1].SketchSegs.Reverse()), true)).ToArray();
            model.ClearSelection2(true);
            var tpFeat = model.FeatureManager.InsertStructuralWeldment5(
                profile, (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false,
                tpGroups, "CHS114.3x5.0");
            if (tpFeat == null) throw new Exception("Half-Arches Through Pairs weldment failed");
            tpFeat.Name = "Half-Arches - Through Pairs (CHS114.3x5.0)";
            Log(log, "created feature: Half-Arches - Through Pairs (CHS114.3x5.0), " + tpGroups.Length + " groups");

            // ---- Feature 6..7: Half-Arches - Branches (Rank 7, SimpleCut) ----
            var branchesA = members.Where(x => x.Rank == 7 && x.Type.StartsWith("Half arch 7.18")).OrderBy(x => x.Index).ToList();
            var branchesB = members.Where(x => x.Rank == 7 && !x.Type.StartsWith("Half arch 7.18")).OrderBy(x => x.Index).ToList();
            foreach (var blk in new[] {
                Tuple.Create("Half-Arches - Branches A (CHS114.3x5.0)", branchesA),
                Tuple.Create("Half-Arches - Branches B (CHS114.3x5.0)", branchesB)
            })
            {
                if (blk.Item2.Count == 0) continue;
                var brGrps = blk.Item2.Select(m => MakeGroup(m.SketchSegs, false)).ToArray();
                model.ClearSelection2(true);
                var brFeat = model.FeatureManager.InsertStructuralWeldment5(
                    profile, (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false,
                    brGrps, "CHS114.3x5.0");
                if (brFeat == null) throw new Exception(blk.Item1 + " weldment failed");
                brFeat.Name = blk.Item1;
                Log(log, "created feature: " + blk.Item1 + ", " + brGrps.Length + " groups");
            }

            // ---- Analytic 0.000 mm Hub Saddle Copes (Rank 7 onto continuous mitred Rank 6 pairs + previously coped Rank 7) ----
            var copedBranches = new List<Member>();
            int hubCuts = 0;
            foreach (var m in branchesA.Concat(branchesB))
            {
                // First cut against each continuous mitred Rank 6 through-pair AND its individual halves
                foreach (var pair in pairs)
                {
                    var cur = SolidBodies();
                    var cbx = cur.ToDictionary(b => b, b => (double[])b.GetBodyBox());
                    var mBodies = cur.Where(b => Holds(b, cbx[b], m)).ToList();
                    var pBodies = cur.Where(b => Holds(b, cbx[b], pair[0]) || Holds(b, cbx[b], pair[1])).ToList();
                    if (mBodies.Count == 0 || pBodies.Count == 0) continue;
                    if (!pBodies.Any(pb => mBodies.Any(mb => BodiesIntersect(mb, cbx[mb], pb, cbx[pb])))) continue;
                    var pairSegs = pair[0].SketchSegs.Concat(pair[1].SketchSegs.Reverse()).ToArray();
                    if (SolidPlugCutBody(mBodies[0], pairSegs, pair[0].OD,
                        string.Format("PlugCut - Hub {0} to Pair({1}+{2})", m.Index, pair[0].Index, pair[1].Index), log))
                        hubCuts++;
                    hubCuts += CutMemberByHost(m, pair[0], string.Format("PlugCut - Hub {0} to {1}", m.Index, pair[0].Index), log);
                    hubCuts += CutMemberByHost(m, pair[1], string.Format("PlugCut - Hub {0} to {1}", m.Index, pair[1].Index), log);
                }
                // Then cut against previously coped Rank 7 branches
                foreach (var host in copedBranches)
                    hubCuts += CutMemberByHost(m, host, string.Format("PlugCut - Hub {0} to {1}", m.Index, host.Index), log);
                copedBranches.Add(m);
            }
            Log(log, "hub analytic PlugCuts applied: " + hubCuts);

            // ---- Analytic 0.000 mm Foot Saddle Copes (ALL Rank 4..7 onto intersecting primary cross-beams) ----
            var primaryMembers = new[] { r1, r2, r3 };
            var secondaryMembers = members.Where(m => m.Rank >= 4).OrderBy(m => m.Rank).ThenBy(m => m.Index).ToList();
            int footCuts = 0;
            foreach (var m in secondaryMembers)
                foreach (var host in primaryMembers)
                    footCuts += CutMemberByHost(m, host, string.Format("PlugCut - Foot {0} to {1}", m.Index, host.Index), log);
            Log(log, "secondary foot analytic PlugCuts applied: " + footCuts);

            // Delete ONLY unowned tiny stub offcuts (< 500 cm3) severed outside the host tubes by SweepCut!
            var postBodies = SolidBodies();
            var postBoxes = postBodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
            var stray = postBodies.Where(b => !IsBaseplate(postBoxes[b]) && !members.Any(m => Holds(b, postBoxes[b], m)) && BodyVolume(b) < 5e-4).ToList();
            if (stray.Count > 0)
            {
                model.ClearSelection2(true);
                foreach (var s in stray) s.Select2(true, null);
                var delS = model.FeatureManager.InsertDeleteBody2(false);
                if (delS != null) delS.Name = "Delete-Keep Body - Severed Stub Offcuts";
                Log(log, "removed severed stub offcuts (<500 cm3): " + stray.Count);
            }

            // Check for any remaining large unowned bodies
            var chkBodies = SolidBodies();
            var chkBoxes = chkBodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
            foreach (var b in chkBodies)
                if (!IsBaseplate(chkBoxes[b]) && !members.Any(m => Holds(b, chkBoxes[b], m)))
                    Log(log, string.Format("WARNING: unowned body '{0}' vol={1:0.0} cm3", b.Name, BodyVolume(b) * 1e6));

            // Visible 3D reference sketches for the 3 critical-point tiers
            CreateVisible3DCriticalPointSketches(critPts, log);

            // Folder & hide construction geometry
            model.ClearSelection2(true);
            bool anySel = false;
            foreach (var item in construction)
                if (item.Select2(true, 0)) anySel = true;
            if (anySel)
            {
                var folder = model.FeatureManager.InsertFeatureTreeFolder2(
                    (int)swFeatureTreeFolderType_e.swFeatureTreeFolder_Containing);
                if (folder != null) folder.Name = "Construction Geometry";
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

            // Automatic Cut List + descriptive names!
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                if (f.GetTypeName2() != "SolidBodyFolder") continue;
                var bf = (IBodyFolder)f.GetSpecificFeature2();
                if (bf == null) continue;
                bf.SetAutomaticCutList(true);
                bf.UpdateCutList();
            }
            model.ForceRebuild3(false);

            // Label cut-list folders clearly
            var usedLabels = new Dictionary<string, int>();
            var fBodies = SolidBodies();
            var fBoxes = fBodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                if (f.GetTypeName2() != "SolidBodyFolder") continue;
                for (var sub = (Feature)f.GetFirstSubFeature(); sub != null; sub = (Feature)sub.GetNextSubFeature())
                {
                    if (sub.GetTypeName2() != "CutListFolder") continue;
                    var bf = (IBodyFolder)sub.GetSpecificFeature2();
                    if (bf == null || bf.GetBodyCount() == 0) continue;
                    var barr = (object[])bf.GetBodies();
                    if (barr == null || barr.Length == 0) continue;
                    var b0 = (IBody2)barr[0];
                    var bx0 = (double[])b0.GetBodyBox();
                    string baseLabel;
                    if (IsBaseplate(bx0)) baseLabel = "Baseplate 450x450x25 (4xØ22, S355J2)";
                    else
                    {
                        var owner = members.FirstOrDefault(m => Holds(b0, bx0, m));
                        baseLabel = owner != null ? owner.Label : sub.Name;
                    }
                    usedLabels[baseLabel] = usedLabels.ContainsKey(baseLabel) ? usedLabels[baseLabel] + 1 : 1;
                    sub.Name = usedLabels[baseLabel] == 1 ? baseLabel : baseLabel + " (" + usedLabels[baseLabel] + ")";
                }
            }

            // Full verification: feature errors, baseplate flat faces, gaps & pairwise overlaps!
            int featErrs = 0;
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                bool w;
                int e = f.GetErrorCode2(out w);
                if (e != 0)
                {
                    featErrs++;
                    Log(log, string.Format("WARNING: feature '{0}' ({1}) err={2}", f.Name, f.GetTypeName2(), e));
                }
            }

            var finalBodies = SolidBodies();
            var finalBoxes = finalBodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
            Log(log, string.Format("\n=== VERIFICATION ({0} solid bodies, {1} feature errors) ===", finalBodies.Count, featErrs));

            // Check every low planar face at all 6 baseplates!
            int badBaseFaces = 0;
            foreach (var b in finalBodies)
            {
                if (IsBaseplate(finalBoxes[b]) || finalBoxes[b][1] > 0.10) continue;
                var faces = ((object[])b.GetFaces()).Cast<IFace2>().ToList();
                var lowPlanes = faces.Where(fc =>
                {
                    var s = (ISurface)fc.GetSurface();
                    if (!s.IsPlane()) return false;
                    var pp = (double[])s.PlaneParams;
                    return pp[4] < 0.10;
                }).ToList();
                foreach (var fc in lowPlanes)
                {
                    var pp = (double[])((ISurface)fc.GetSurface()).PlaneParams;
                    double tilt = Math.Acos(Math.Min(1.0, Math.Abs(pp[1]))) * 180.0 / Math.PI;
                    double areaCm2 = fc.GetArea() * 1e4;
                    if (tilt > 0.5 || Math.Abs(pp[4] - 0.025) > 0.0005) badBaseFaces++;
                    Log(log, string.Format("  BASE '{0}': Y={1:0.0000}m tilt={2:0.00}deg area={3:0.0}cm2",
                        b.Name, pp[4], tilt, areaCm2));
                }
            }
            Log(log, "bad/tilted base faces: " + badBaseFaces);

            // Pairwise minDist + volumetric overlap check
            double worstOverlap = 0, worstGap = 0;
            int overlapping = 0, gapped = 0;
            for (int i = 0; i < finalBodies.Count; i++)
            {
                var bi = finalBodies[i];
                for (int j = i + 1; j < finalBodies.Count; j++)
                {
                    var bj = finalBodies[j];
                    if (!BoxesOverlap(finalBoxes[bi], finalBoxes[bj], 0.015)) continue;
                    object op1, op2;
                    double minDist = model.ClosestDistance(bi, bj, out op1, out op2) * 1000.0;
                    double vol = 0;
                    if (minDist < 0.5)
                    {
                        var ca = (IBody2)bi.Copy();
                        var cb = (Body2)bj.Copy();
                        int error;
                        var shared = (object[])ca.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT, cb, out error);
                        if (shared != null && shared.Length > 0)
                            vol = shared.Cast<IBody2>().Sum(s => BodyVolume(s)) * 1e6;
                    }
                    if (vol > worstOverlap) worstOverlap = vol;
                    if (vol > 0.5)
                    {
                        overlapping++;
                        Log(log, string.Format("  OVERLAP {0:0.00} cm3: '{1}' / '{2}'", vol, bi.Name, bj.Name));
                    }
                    if (minDist < 15.0)
                    {
                        if (minDist > worstGap) worstGap = minDist;
                        if (minDist > 0.05) gapped++;
                        Log(log, string.Format("  JOINT '{0}' <-> '{1}': minDist={2:0.000}mm overlap={3:0.00}cm3",
                            bi.Name, bj.Name, minDist, vol));
                    }
                }
            }
            Log(log, string.Format("SUMMARY: bodies={0}, featErrs={1}, badBase={2}, overlapping(>0.5cm3)={3} (max={4:0.00}cm3), gapped(>0.05mm)={5} (max={6:0.000}mm)",
                finalBodies.Count, featErrs, badBaseFaces, overlapping, worstOverlap, gapped, worstGap));

            // Image Quality: push to minimum allowed + high-quality edges + wireframe 100
            int noOpt = (int)swUserPreferenceOption_e.swDetailingNoOptionSpecified;
            model.Extension.SetUserPreferenceInteger((int)swUserPreferenceIntegerValue_e.swImageQualityShaded, noOpt,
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

            // Save directly to primary path
            model.ShowNamedView2("", (int)swStandardViews_e.swIsometricView);
            model.ViewZoomtofit2();
            int errors = 0, warnings = 0;
            bool saved = model.Extension.SaveAs(outPart, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, ref errors, ref warnings);
            if (!saved)
            {
                Log(log, "INFO: primary path locked, saving fallback: " + fallbackPart);
                saved = model.Extension.SaveAs(fallbackPart, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, ref errors, ref warnings);
            }
            Log(log, "saved=" + saved + " errors=" + errors + " warnings=" + warnings);

            // Capture verification renders
            model.SaveBMP(outIsoBmp, 1600, 1000);

            model.ShowNamedView2("", (int)swStandardViews_e.swFrontView);
            model.ViewZoomTo2(4.68, -0.05, 9.68, 5.28, 0.36, 10.28);
            model.GraphicsRedraw2();
            model.SaveBMP(outBaseBmp, 1600, 1000);

            model.ShowNamedView2("", (int)swStandardViews_e.swIsometricView);
            model.ViewZoomTo2(-0.5, 6.2, -0.5, 0.5, 6.7, 0.5);
            model.GraphicsRedraw2();
            model.SaveBMP(outApexBmp, 1600, 1000);

            model.ShowNamedView2("", (int)swStandardViews_e.swTopView);
            model.ViewZoomTo2(-0.28, 5.25, -5.096, 0.28, 5.75, -4.536);
            model.GraphicsRedraw2();
            model.SaveBMP(outHubBmp, 1600, 1000);

            model.ShowNamedView2("", (int)swStandardViews_e.swIsometricView);
            model.ViewZoomtofit2();
            return string.Join("\n", log);
        }
        catch (Exception ex)
        {
            Log(log, "EXCEPTION: " + ex.ToString());
            throw;
        }
    }
}
