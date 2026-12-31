// Builds "Barca Roof A Frame.SLDPRT" in SolidWorks combining the curved primary arches
// (arches.json, CHS114.3x5.0) and Roof_A's secondary framing (roof_a_frame.json,
// tiered CHS60.3x3.2 and CHS48.3x3.2). Compiled and run by build_roof_a.ps1.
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

public static class BuildRoofA
{
    static ISldWorks app;
    static IModelDoc2 model;
    static readonly List<Feature> construction = new List<Feature>();
    static readonly List<Feature> treeLog = new List<Feature>();

    class Member
    {
        public string Type, Name, Group, Size;
        public int Rank, Index;
        public bool Continuous;
        public List<double[]> Nodes = new List<double[]>();
        public List<double[]> Points = new List<double[]>();
        public double[] Foot, Far;
        public List<double[]> Samples = new List<double[]>();
        public SketchSegment[] Segments;
    }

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

    // ---------------- Primary arches (same pipeline as BuildFrame.cs) ----------------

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

    static Member DescribePrimary(Dictionary<string, object> arch, int index, string name, string size)
    {
        double radius = TubeRadius(size);
        var a = Point(arch["a"]);
        var b = Point(arch["b"]);
        var arcs = ((object[])arch["arcs"]).Cast<Dictionary<string, object>>().ToList();
        var m = new Member { Type = (string)arch["type"], Name = name, Group = "Primary Arches", Size = size, Index = index, Foot = a, Far = b };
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

    static Feature StructuralMember(IEnumerable<object> segments, bool mitre, string profile, string size, string name)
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
        if (feature == null || feature.GetErrorCode2(out warning) != 0)
            throw new Exception("structural member failed: " + name);
        feature.Name = name;
        return feature;
    }

    static Feature StructuralMemberGroups(IEnumerable<IEnumerable<object>> segmentGroups, bool mitre, string profile, string size, string name)
    {
        model.ClearSelection2(true);
        var groups = new List<DispatchWrapper>();
        foreach (var segs in segmentGroups)
        {
            var group = model.FeatureManager.CreateStructuralMemberGroup();
            group.Segments = segs.Select(s => new DispatchWrapper(s)).ToArray();
            group.MergeArcSegmentBodies = true;
            group.ApplyCornerTreatment = mitre;
            if (mitre) group.CornerTreatmentType = (int)swSolidworksWeldmentEndCondOptions_e.swEndConditionMiter;
            groups.Add(new DispatchWrapper(group));
        }
        var feature = model.FeatureManager.InsertStructuralWeldment5(profile,
            (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut, false,
            groups.ToArray(), size);
        bool warning;
        if (feature == null || feature.GetErrorCode2(out warning) != 0)
            throw new Exception("structural member failed: " + name);
        feature.Name = name;
        return feature;
    }

    // ---------------- Solid body helpers with BBox pre-filtering ----------------

    static List<IBody2> SolidBodies()
    {
        var bodies = (object[])((IPartDoc)model).GetBodies2((int)swBodyType_e.swSolidBody, false);
        if (bodies == null) return new List<IBody2>();
        return bodies.Cast<IBody2>().ToList();
    }

    static bool BoxContains(double[] box, double[] pt, double pad)
    {
        return pt[0] >= box[0] - pad && pt[0] <= box[3] + pad &&
               pt[1] >= box[1] - pad && pt[1] <= box[4] + pad &&
               pt[2] >= box[2] - pad && pt[2] <= box[5] + pad;
    }

    static bool BoxesOverlap(double[] a, double[] b, double pad)
    {
        return a[0] - pad <= b[3] && a[3] + pad >= b[0] &&
               a[1] - pad <= b[4] && a[4] + pad >= b[1] &&
               a[2] - pad <= b[5] && a[5] + pad >= b[2];
    }

    static bool Holds(IBody2 body, double[] box, Member m)
    {
        if (box == null || !m.Samples.Any(s => BoxContains(box, s, 0.015))) return false;
        var facesObj = (object[])body.GetFaces();
        if (facesObj == null) return false;
        var faces = facesObj.Cast<IFace2>().ToList();
        return m.Samples.Any(s => faces.Any(f =>
        {
            var p = (double[])f.GetClosestPointOn(s[0], s[1], s[2]);
            return p != null && Distance(p, s) < 0.001;
        }));
    }

    static double BodyVolume(IBody2 b)
    {
        if (b == null) return 0.0;
        var mp = (double[])b.GetMassProperties(1.0);
        return (mp != null && mp.Length > 3) ? mp[3] : 0.0;
    }

    static Dictionary<Member, List<IBody2>> MapMemberBodies(List<Member> members, List<IBody2> bodies, out List<IBody2> unowned)
    {
        var map = members.ToDictionary(m => m, _ => new List<IBody2>());
        unowned = new List<IBody2>();
        foreach (var b in bodies)
        {
            var box = (double[])b.GetBodyBox();
            bool matched = false;
            foreach (var m in members)
            {
                if (Holds(b, box, m))
                {
                    map[m].Add(b);
                    matched = true;
                }
            }
            if (!matched) unowned.Add(b);
        }
        return map;
    }

    static bool BodiesIntersect(IBody2 a, double[] boxA, IBody2 b, double[] boxB)
    {
        if (boxA == null || boxB == null || !BoxesOverlap(boxA, boxB, 0.002)) return false;
        var ca = (IBody2)a.Copy();
        var cb = (Body2)b.Copy();
        if (ca == null || cb == null) return false;
        int error;
        var shared = (object[])ca.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT, cb, out error);
        if (shared == null || shared.Length == 0) return false;
        double vol = shared.Cast<IBody2>().Sum(s => BodyVolume(s));
        return vol > 1e-9; // > 0.001 cm3
    }

    static DispatchWrapper[] Wrap(IEnumerable<IBody2> bodies)
    {
        return bodies.Select(b => new DispatchWrapper(b)).ToArray();
    }

    static Feature TryTrim(swSolidworksWeldmentEndCondOptions_e corner, swWeldmentTrimExtendOptionType_e options,
        List<IBody2> bodies, List<IBody2> tools, string name)
    {
        if (bodies.Count == 0 || tools.Count == 0) return null;
        model.ClearSelection2(true);
        var feature = model.FeatureManager.InsertWeldmentTrimFeature2((int)corner, (int)options, 0.0, Wrap(bodies), Wrap(tools));
        if (feature == null) return null;
        feature.Name = name;
        bool warning;
        if (feature.GetErrorCode2(out warning) != 0)
        {
            model.ClearSelection2(true);
            feature.Select2(false, 0);
            model.EditDelete();
            return null;
        }
        return feature;
    }

    static bool TrimPlane(List<IBody2> bodies, Feature plane, string name)
    {
        model.ClearSelection2(true);
        var feature = model.FeatureManager.InsertWeldmentTrimFeature2(
            (int)swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
            (int)swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_AllowTrimmedExtensionTrim,
            0.0, Wrap(bodies), new[] { new DispatchWrapper(plane) });
        if (feature == null) return false;
        feature.Name = name;
        bool warning;
        return feature.GetErrorCode2(out warning) == 0;
    }

    static void TrimFeet(List<string> log, string name)
    {
        Feature top = null;
        int planes = 0;
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            if (f.GetTypeName2() == "RefPlane" && ++planes == 2) top = f;
        if (!TrimPlane(SolidBodies(), top, name))
            log.Add("WARNING: " + name + " failed");

        var wedges = SolidBodies().Where(b =>
        {
            double x, y, z;
            ((Body2)b).GetExtremePoint(0, 1, 0, out x, out y, out z);
            return y < 0.001;
        }).ToList();
        if (wedges.Count == 0) return;
        model.ClearSelection2(true);
        foreach (var b in wedges) b.Select2(true, null);
        var removed = model.FeatureManager.InsertDeleteBody2(false);
        if (removed == null) log.Add("WARNING: could not remove the wedges below ground");
        else { removed.Name = "Delete-Keep Body - wedges below ground"; log.Add("wedges removed: " + wedges.Count); }
    }

    static bool MeetPrimary(Member a, Member b)
    {
        return a.Nodes.Any(p => b.Nodes.Any(q => Distance(p, q) < 0.01));
    }

    static void PrimaryJoints(List<Member> primaries, List<string> log)
    {
        var partners = new HashSet<string>();
        foreach (var pair in ThroughPairs(primaries))
        {
            partners.Add(pair[0].Index + " " + pair[1].Index);
            partners.Add(pair[1].Index + " " + pair[0].Index);
        }

        var order = primaries.OrderBy(m => m.Rank).ThenBy(m => m.Index).ToList();
        var above = order.ToDictionary(m => m, m => order.TakeWhile(k => k != m)
            .Where(k => MeetPrimary(k, m) && !partners.Contains(k.Index + " " + m.Index)).ToList());
        var step = new Dictionary<Member, int>();
        foreach (var m in order)
            step[m] = above[m].Where(k => k.Rank == m.Rank).Select(k => step[k] + 1).DefaultIfEmpty(0).Max();

        int number = 0;
        foreach (var level in order.Where(m => above[m].Count > 0).GroupBy(m => new { m.Rank, Step = step[m] }))
        {
            List<IBody2> unowned;
            var map = MapMemberBodies(primaries, SolidBodies(), out unowned);
            var bodies = level.SelectMany(m => map[m]).Distinct().ToList();
            var tools = level.SelectMany(m => above[m]).Distinct().SelectMany(k => map[k]).Distinct().ToList();
            var name = "Trim/Extend - Primary Cope " + (++number);
            if (TryTrim(swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
                    swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_CopedCut, bodies, tools, name) == null)
                log.Add("WARNING: " + name + " failed");
            else
                log.Add(name + ": " + level.Count() + " primary tubes");
        }
    }

    // ---------------- Secondary Roof_A creation & graph coloring ----------------

    static string NodeKey(double[] p)
    {
        return string.Format(CultureInfo.InvariantCulture, "{0:0.0000}_{1:0.0000}_{2:0.0000}", p[0], p[1], p[2]);
    }

    // Partition non-continuous bars in a group into disjoint sets (no two bars share an endpoint)
    static List<List<Member>> ColorDisjoint(List<Member> groupMembers)
    {
        var colors = new List<List<Member>>();
        var colorNodes = new List<HashSet<string>>();
        foreach (var m in groupMembers)
        {
            string k0 = NodeKey(m.Points[0]), k1 = NodeKey(m.Points[1]);
            int placed = -1;
            for (int c = 0; c < colors.Count; c++)
            {
                if (!colorNodes[c].Contains(k0) && !colorNodes[c].Contains(k1))
                {
                    placed = c;
                    break;
                }
            }
            if (placed < 0)
            {
                colors.Add(new List<Member>());
                colorNodes.Add(new HashSet<string>());
                placed = colors.Count - 1;
            }
            colors[placed].Add(m);
            colorNodes[placed].Add(k0);
            colorNodes[placed].Add(k1);
        }
        return colors;
    }

    static Feature CreateGroup3DSketch(string groupName, List<Member> groupMembers)
    {
        var sm = model.SketchManager;
        model.ClearSelection2(true);
        sm.Insert3DSketch(true);
        sm.AddToDB = true;
        foreach (var m in groupMembers)
        {
            var segs = new List<SketchSegment>();
            for (int i = 0; i < m.Points.Count - 1; i++)
            {
                var a = m.Points[i];
                var b = m.Points[i + 1];
                var seg = sm.CreateLine(a[0], a[1], a[2], b[0], b[1], b[2]);
                if (seg == null) throw new Exception("3D sketch line failed in " + m.Name);
                segs.Add(seg);
            }
            m.Segments = segs.ToArray();
        }
        sm.AddToDB = false;
        model.ClearSelection2(true);
        sm.Insert3DSketch(true);
        var skFeat = LastFeature();
        skFeat.Name = "3DSketch - " + groupName;
        construction.Add(skFeat);
        return skFeat;
    }

    static void BuildSecondaryGroup(string groupName, List<Member> groupMembers, string profile, List<string> log)
    {
        CreateGroup3DSketch(groupName, groupMembers);
        string size = groupMembers[0].Size;
        if (groupMembers.All(m => m.Continuous))
        {
            var chains = groupMembers.Select(m => m.Segments.Cast<object>()).ToList();
            StructuralMemberGroups(chains, true, profile, size, groupName);
            log.Add(string.Format("structural group: {0} ({1}, {2} continuous chains)", groupName, size, chains.Count));
            return;
        }
        var colored = ColorDisjoint(groupMembers);
        for (int c = 0; c < colored.Count; c++)
        {
            var segGroups = colored[c].Select(m => m.Segments.Cast<object>()).ToList();
            string featName = colored.Count == 1 ? groupName : string.Format("{0} ({1}/{2})", groupName, c + 1, colored.Count);
            StructuralMemberGroups(segGroups, false, profile, size, featName);
        }
        log.Add(string.Format("structural group: {0} ({1}, {2} bars in {3} feature(s))", groupName, size, groupMembers.Count, colored.Count));
    }

    // ---------------- Secondary Trim/Extend with intersection filtering ----------------

    static void SecondaryJoints(List<Member> allMembers, List<Member> secondaries, List<string> log)
    {
        // Trim any Wall Post extension below y=0 just in case
        int copeNum = 0;
        var ranks = secondaries.Select(m => m.Rank).Distinct().OrderBy(r => r).ToList();

        foreach (int rank in ranks)
        {
            var rankMembers = secondaries.Where(m => m.Rank == rank).OrderBy(m => m.Index).ToList();

            // 1. Cope all rankMembers against lower-rank intersecting bodies
            var bodies = SolidBodies();
            var boxes = bodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
            List<IBody2> unowned;
            var map = MapMemberBodies(allMembers, bodies, out unowned);
            var lowerBodies = allMembers.Where(m => m.Rank < rank).SelectMany(m => map[m]).Distinct().ToList();

            var toTrim = new List<IBody2>();
            var usedTools = new HashSet<IBody2>();
            var perBodyTools = new Dictionary<IBody2, List<IBody2>>();

            foreach (var m in rankMembers)
            {
                foreach (var b in map[m])
                {
                    var boxB = boxes[b];
                    var hits = new List<IBody2>();
                    foreach (var t in lowerBodies)
                    {
                        if (BodiesIntersect(b, boxB, t, boxes[t]))
                        {
                            hits.Add(t);
                            usedTools.Add(t);
                        }
                    }
                    if (hits.Count > 0)
                    {
                        toTrim.Add(b);
                        perBodyTools[b] = hits;
                    }
                }
            }

            if (toTrim.Count > 0)
            {
                string batchName = string.Format("Trim/Extend - Rank {0} vs lower ({1})", rank, ++copeNum);
                var feat = TryTrim(swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
                    swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_CopedCut,
                    toTrim, usedTools.ToList(), batchName);
                if (feat != null)
                {
                    log.Add(string.Format("{0}: {1} bodies against {2} tools", batchName, toTrim.Count, usedTools.Count));
                }
                else
                {
                    log.Add("INFO: batch " + batchName + " failed, falling back to per-member copes");
                    int ok = 0, fail = 0;
                    foreach (var m in rankMembers)
                    {
                        // Re-query bodies for m because earlier fallback trims may change body pointers
                        var curBodies = SolidBodies();
                        var curBoxes = curBodies.ToDictionary(x => x, x => (double[])x.GetBodyBox());
                        List<IBody2> curUnowned;
                        var curMap = MapMemberBodies(allMembers, curBodies, out curUnowned);
                        var mBodies = curMap[m];
                        var mLower = allMembers.Where(k => k.Rank < rank).SelectMany(k => curMap[k]).Distinct().ToList();
                        var mHits = new HashSet<IBody2>();
                        var mTrim = new List<IBody2>();
                        foreach (var b in mBodies)
                        {
                            bool any = false;
                            foreach (var t in mLower)
                            {
                                if (BodiesIntersect(b, curBoxes[b], t, curBoxes[t]))
                                {
                                    mHits.Add(t);
                                    any = true;
                                }
                            }
                            if (any) mTrim.Add(b);
                        }
                        if (mTrim.Count == 0) continue;
                        string mName = string.Format("Trim/Extend - Cope {0} ({1})", ++copeNum, m.Name);
                        if (TryTrim(swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
                                swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_CopedCut,
                                mTrim, mHits.ToList(), mName) != null)
                            ok++;
                        else
                        {
                            fail++;
                            log.Add("WARNING: cope failed for " + m.Name);
                        }
                    }
                    log.Add(string.Format("  Rank {0} fallback: {1} succeeded, {2} failed", rank, ok, fail));
                }
            }

            // 2. Check within the SAME rank for any remaining intersecting pairs (lower index runs through)
            bool anySameRank = true;
            int safety = 0;
            while (anySameRank && safety++ < 12)
            {
                anySameRank = false;
                var curBodies = SolidBodies();
                var curBoxes = curBodies.ToDictionary(x => x, x => (double[])x.GetBodyBox());
                List<IBody2> curUnowned;
                var curMap = MapMemberBodies(rankMembers, curBodies, out curUnowned);

                // Find members in this rank that intersect an earlier member in this rank
                var blockedBy = new Dictionary<Member, List<IBody2>>();
                var activeTools = new HashSet<IBody2>();
                var trimSet = new List<IBody2>();

                for (int i = 0; i < rankMembers.Count; i++)
                {
                    var mi = rankMembers[i];
                    foreach (var bi in curMap[mi])
                    {
                        var hits = new List<IBody2>();
                        for (int j = 0; j < i; j++)
                        {
                            var mj = rankMembers[j];
                            foreach (var bj in curMap[mj])
                            {
                                if (BodiesIntersect(bi, curBoxes[bi], bj, curBoxes[bj]))
                                    hits.Add(bj);
                            }
                        }
                        if (hits.Count > 0)
                        {
                            // Only cope if bi wasn't already tried as a tool in this batch (independent layer)
                            if (!activeTools.Contains(bi))
                            {
                                blockedBy[mi] = hits;
                                trimSet.Add(bi);
                                foreach (var h in hits) activeTools.Add(h);
                            }
                        }
                    }
                }

                if (trimSet.Count > 0)
                {
                    // Ensure no body is in both trimSet and activeTools
                    var cleanTools = activeTools.Except(trimSet).ToList();
                    var cleanTrim = trimSet.Where(b => blockedBy.Values.Any(hs => hs.Any(h => cleanTools.Contains(h)))).ToList();
                    if (cleanTrim.Count > 0 && cleanTools.Count > 0)
                    {
                        anySameRank = true;
                        string sName = string.Format("Trim/Extend - Rank {0} same-rank ({1})", rank, ++copeNum);
                        var feat = TryTrim(swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
                            swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_CopedCut,
                            cleanTrim, cleanTools, sName);
                        if (feat != null)
                        {
                            log.Add(string.Format("{0}: {1} bodies", sName, cleanTrim.Count));
                        }
                        else
                        {
                            log.Add("INFO: same-rank batch " + sName + " failed, trying individual");
                            foreach (var kv in blockedBy)
                            {
                                var cur2 = SolidBodies();
                                var bx2 = cur2.ToDictionary(x => x, x => (double[])x.GetBodyBox());
                                List<IBody2> u2;
                                var mp2 = MapMemberBodies(rankMembers, cur2, out u2);
                                int idxM = rankMembers.IndexOf(kv.Key);
                                var earlier = rankMembers.Take(idxM).SelectMany(k => mp2[k]).ToList();
                                var mTrim = new List<IBody2>();
                                var mTools = new HashSet<IBody2>();
                                foreach (var bi in mp2[kv.Key])
                                {
                                    foreach (var bj in earlier)
                                    {
                                        if (BodiesIntersect(bi, bx2[bi], bj, bx2[bj]))
                                        {
                                            mTrim.Add(bi);
                                            mTools.Add(bj);
                                        }
                                    }
                                }
                                if (mTrim.Count > 0)
                                {
                                    string indName = string.Format("Trim/Extend - Cope {0} ({1})", ++copeNum, kv.Key.Name);
                                    if (TryTrim(swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
                                            swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_CopedCut,
                                            mTrim.Distinct().ToList(), mTools.ToList(), indName) == null)
                                        log.Add("WARNING: same-rank cope failed for " + kv.Key.Name);
                                }
                            }
                            anySameRank = false;
                        }
                    }
                }
            }
        }

        // Clean up any stray offcut slivers created by copes
        List<IBody2> stray;
        MapMemberBodies(allMembers, SolidBodies(), out stray);
        if (stray.Count > 0)
        {
            model.ClearSelection2(true);
            foreach (var b in stray) b.Select2(true, null);
            var del = model.FeatureManager.InsertDeleteBody2(false);
            if (del != null)
            {
                del.Name = "Delete-Keep Body - cope offcuts";
                log.Add("offcuts removed: " + stray.Count);
            }
            else
            {
                log.Add("WARNING: could not remove " + stray.Count + " stray offcuts");
            }
        }
    }

    // ---------------- FeatureManager Folders ----------------

    static List<Feature> SnapshotFeatures()
    {
        var list = new List<Feature>();
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            list.Add(f);
        return list;
    }

    static void FolderNewFeatures(string folderName, HashSet<string> beforeNames, List<string> log)
    {
        var added = SnapshotFeatures()
            .Where(f => !beforeNames.Contains(f.Name))
            .Where(f =>
            {
                string t = f.GetTypeName2();
                return t != "RefPlane" && t != "ProfileFeature" && t != "3DProfileFeature" && t != "FtrFolder";
            })
            .ToList();
        if (added.Count == 0) return;

        // Wait: SolidWorks InsertFeatureTreeFolder2 works best on contiguous blocks.
        // We select all added features from the end of the tree since they were created sequentially.
        var allAdded = SnapshotFeatures().Where(f => !beforeNames.Contains(f.Name)).ToList();
        model.ClearSelection2(true);
        bool anySel = false;
        foreach (var f in allAdded)
        {
            if (f.Select2(true, 0)) anySel = true;
        }
        if (!anySel) return;
        var folder = model.FeatureManager.InsertFeatureTreeFolder2(
            (int)swFeatureTreeFolderType_e.swFeatureTreeFolder_Containing);
        if (folder != null)
        {
            folder.Name = folderName;
            log.Add(string.Format("folder '{0}': {1} features", folderName, allAdded.Count));
        }
        else
        {
            log.Add(string.Format("INFO: folder '{0}' skipped by SolidWorks ({1} features)", folderName, allAdded.Count));
        }
        model.ClearSelection2(true);
    }

    // ---------------- Verification ----------------

    static void Check(List<Member> allMembers, List<string> log)
    {
        var bodies = SolidBodies();
        var boxes = bodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
        List<IBody2> unowned;
        var map = MapMemberBodies(allMembers, bodies, out unowned);

        foreach (var b in unowned)
        {
            double vol = BodyVolume(b) * 1e6;
            log.Add(string.Format("WARNING: offcut {0} ({1:0.00} cm3)", b.Name, vol));
        }

        int bodyCountIssues = 0;
        foreach (var m in allMembers)
        {
            int count = map[m].Count;
            int expected = m.Continuous ? (m.Points.Count - 1) : ((m.Rank == 2 || m.Rank == 3) ? 2 : 1);
            if (count != expected)
            {
                bodyCountIssues++;
                log.Add(string.Format("WARNING: {0} has {1} bodies, expected {2}", m.Name, count, expected));
            }
        }
        log.Add("member body-count warnings: " + bodyCountIssues);

        int featErrors = 0;
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
        {
            bool warn;
            int err = f.GetErrorCode2(out warn);
            if (err != 0)
            {
                featErrors++;
                log.Add(string.Format("WARNING: feature '{0}' ({1}) error={2}", f.Name, f.GetTypeName2(), err));
            }
        }
        log.Add("feature error count: " + featErrors);

        double worst = 0;
        int overlapping = 0;
        var bodyOwner = new Dictionary<IBody2, Member>();
        foreach (var kv in map)
            foreach (var b in kv.Value)
                if (!bodyOwner.ContainsKey(b)) bodyOwner[b] = kv.Key;

        for (int i = 0; i < bodies.Count; i++)
        {
            var bi = bodies[i];
            var boxI = boxes[bi];
            if (boxI == null) continue;
            for (int j = i + 1; j < bodies.Count; j++)
            {
                var bj = bodies[j];
                if (boxes[bj] == null || !BoxesOverlap(boxI, boxes[bj], 0.001)) continue;
                var ca = (IBody2)bi.Copy();
                var cb = (Body2)bj.Copy();
                if (ca == null || cb == null) continue;
                int error;
                var shared = (object[])ca.Operations2(
                    (int)swBodyOperationType_e.SWBODYINTERSECT, cb, out error);
                if (shared == null || shared.Length == 0) continue;
                double vol = shared.Cast<IBody2>().Sum(s => BodyVolume(s)) * 1e6;
                if (vol > worst) worst = vol;
                if (vol > 1.0)
                {
                    overlapping++;
                    Member ma, mb;
                    bodyOwner.TryGetValue(bi, out ma);
                    bodyOwner.TryGetValue(bj, out mb);
                    log.Add(string.Format("  overlap {0:0.0} cm3: {1} / {2}",
                        vol, ma != null ? ma.Name : bi.Name, mb != null ? mb.Name : bj.Name));
                }
            }
        }

        var lowest = bodies.Min(b =>
        {
            double x, y, z;
            ((Body2)b).GetExtremePoint(0, -1, 0, out x, out y, out z);
            return y;
        });
        var totalVol = bodies.Sum(b => BodyVolume(b));
        log.Add(string.Format("solid bodies: {0}, volume {1:0.000000} m3, lowest point {2:0.0} mm", bodies.Count, totalVol, lowest * 1000.0));
        log.Add(string.Format("overlapping pairs (>1 cm3): {0}, largest overlap {1:0.00} cm3", overlapping, worst));
    }

    // ---------------- Main Build Entry ----------------

    static void Log(List<string> log, string msg)
    {
        log.Add(msg);
        Console.WriteLine(msg);
        Console.Out.Flush();
    }

    public static string Build(string archesJson, string roofAJson, string profile, string outPart, string outIsoBmp, string outZoomBmp)
    {
        var log = new List<string>();
        try
        {
            Log(log, "Connecting to SolidWorks...");
            Connect();
            if (app.GetOpenDocumentByName(outPart) != null)
                throw new Exception("close " + outPart + " in SolidWorks first");

            var serializer = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
            var arches = ((object[])serializer.DeserializeObject(File.ReadAllText(archesJson)))
                .Cast<Dictionary<string, object>>().ToList();
            var roofA = (Dictionary<string, object>)serializer.DeserializeObject(File.ReadAllText(roofAJson));
            string primarySize = (string)roofA["primary_size"];
            var secRaw = ((object[])roofA["secondary_members"]).Cast<Dictionary<string, object>>().ToList();

            var template = app.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplatePart);
            model = (IModelDoc2)app.NewDocument(template, 0, 0, 0);
            if (model == null) throw new Exception("no new part from template " + template);
            model.FeatureManager.InsertWeldmentFeature();

            // ---- 01: Primary Arches ----
            Log(log, "Stage 01: Building primary arches...");
            var before01 = new HashSet<string>(SnapshotFeatures().Select(f => f.Name));
            var planes = new Dictionary<string, Feature>();
            var drawn = new List<object[]>();
            var counts = new Dictionary<string, int>();
            var primaries = new List<Member>();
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
                primaries.Add(DescribePrimary(arch, number, type + " - " + counts[type], primarySize));
                drawn.Add(ArchSketch(planes[key], (object[])arch["arcs"], "Arch " + number.ToString("00")));
            }

            var pairs = ThroughPairs(primaries);
            foreach (var pair in pairs)
            {
                var path = drawn[pair[0].Index - 1].Concat(drawn[pair[1].Index - 1].Reverse());
                StructuralMember(path, true, profile, primarySize,
                    "Through pair - " + (pair[0].Far[2] < 0 ? "north" : "south") + " node");
            }
            foreach (var m in primaries.Where(m => !pairs.Any(p => p.Contains(m))))
                StructuralMember(drawn[m.Index - 1], false, profile, primarySize, m.Name);
            Log(log, string.Format("primary arches: {0} ({1}), mitred pairs: {2}", primaries.Count, primarySize, pairs.Count));
            TrimFeet(log, "Trim/Extend - primary feet to ground");
            PrimaryJoints(primaries, log);
            FolderNewFeatures("01 - Primary Arches", before01, log);

            // Parse secondary members
            var secondaries = new List<Member>();
            foreach (var d in secRaw)
            {
                var m = new Member
                {
                    Index = 100 + Convert.ToInt32(d["index"]),
                    Name = (string)d["name"],
                    Group = (string)d["group"],
                    Type = (string)d["group"],
                    Rank = Convert.ToInt32(d["rank"]),
                    Size = (string)d["size"],
                    Continuous = Convert.ToBoolean(d["continuous"]),
                    Points = ((object[])d["points"]).Select(Point).ToList(),
                    Nodes = ((object[])d["nodes"]).Select(Point).ToList(),
                    Samples = ((object[])d["samples"]).Select(Point).ToList()
                };
                secondaries.Add(m);
            }

            // ---- 02: Secondary Posts & Spine Rails ----
            Log(log, "Stage 02: Building secondary posts & spine rails...");
            var before02 = new HashSet<string>(SnapshotFeatures().Select(f => f.Name));
            foreach (var grp in new[] { "Wall Posts", "Step Posts", "Spine Slit Rails" })
            {
                var ms = secondaries.Where(m => m.Group == grp).ToList();
                if (ms.Count > 0) BuildSecondaryGroup(grp, ms, profile, log);
            }
            FolderNewFeatures("02 - Secondary Posts & Spine Rails", before02, log);

            // ---- 03: Horizontal Purlins & Crown ----
            Log(log, "Stage 03: Building horizontal purlins & crown...");
            var before03 = new HashSet<string>(SnapshotFeatures().Select(f => f.Name));
            foreach (var grp in new[] { "Crown Ridge Ties", "Wall Top Rails", "Crown Hip Beams", "Purlins z2.8", "Purlins z3.0", "Purlins z3.6", "Purlins z4.6" })
            {
                var ms = secondaries.Where(m => m.Group == grp).ToList();
                if (ms.Count > 0) BuildSecondaryGroup(grp, ms, profile, log);
            }
            FolderNewFeatures("03 - Horizontal Purlins & Crown", before03, log);

            // ---- 04: Cap Braces & Diagonal Infill ----
            Log(log, "Stage 04: Building cap braces & diagonal infill...");
            var before04 = new HashSet<string>(SnapshotFeatures().Select(f => f.Name));
            foreach (var grp in new[] { "Cap Braces", "Diag Infill - Bay Center", "Diag Infill - Bay Side", "Diag Infill - Bay Sliver", "Diag Infill - Bay End" })
            {
                var ms = secondaries.Where(m => m.Group == grp).ToList();
                if (ms.Count > 0) BuildSecondaryGroup(grp, ms, profile, log);
            }
            FolderNewFeatures("04 - Cap Braces & Diagonal Infill", before04, log);

            // ---- 05: Weldment Trims & Copes ----
            Log(log, "Stage 05: Trimming and coping secondary joints...");
            var before05 = new HashSet<string>(SnapshotFeatures().Select(f => f.Name));
            var allMembers = primaries.Concat(secondaries).ToList();
            SecondaryJoints(allMembers, secondaries, log);
            FolderNewFeatures("05 - Weldment Trims & Copes", before05, log);

            Log(log, "Rebuilding & updating cut list...");
            model.ForceRebuild3(false);

            // ---- Cut List Update & Labeling ----
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                if (f.GetTypeName2() != "SolidBodyFolder") continue;
                var folder = (IBodyFolder)f.GetSpecificFeature2();
                if (folder == null) continue;
                folder.SetAutomaticCutList(true);
                folder.UpdateCutList();
            }
            model.ForceRebuild3(false);

            var usedLabels = new Dictionary<string, int>();
            var cutCheckBodies = SolidBodies();
            var cutBoxes = cutCheckBodies.ToDictionary(b => b, b => (double[])b.GetBodyBox());
            for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            {
                for (var sub = (Feature)f.GetFirstSubFeature(); sub != null; sub = (Feature)sub.GetNextSubFeature())
                {
                    if (sub.GetTypeName2() != "CutListFolder") continue;
                    var folder = (IBodyFolder)sub.GetSpecificFeature2();
                    if (folder == null) continue;
                    int qty = folder.GetBodyCount();
                    if (qty == 0) continue;
                    string raw = "", length = "";
                    bool resolved = false;
                    var cpm = sub.CustomPropertyManager;
                    if (cpm != null) cpm.Get5("LENGTH", false, out raw, out length, out resolved);
                    var bodiesArr = (object[])folder.GetBodies();
                    if (bodiesArr != null && bodiesArr.Length > 0)
                    {
                        var body = (IBody2)bodiesArr[0];
                        var box = cutBoxes.ContainsKey(body) ? cutBoxes[body] : (double[])body.GetBodyBox();
                        var member = allMembers.FirstOrDefault(m => Holds(body, box, m));
                        if (member != null)
                        {
                            string lbl = member.Rank <= 7
                                ? (member.Type + (member.Rank == 2 || member.Rank == 3 ? ", half" : ""))
                                : (member.Group + " (" + member.Size + ")");
                            usedLabels[lbl] = usedLabels.ContainsKey(lbl) ? usedLabels[lbl] + 1 : 1;
                            sub.Name = usedLabels[lbl] == 1 ? lbl : lbl + " (" + usedLabels[lbl] + ")";
                        }
                    }
                    log.Add(string.Format("cut list: {0} | qty {1} | LENGTH {2}", sub.Name, qty, length));
                }
            }

            // ---- Verification ----
            Log(log, "Running geometric verification...");
            Check(allMembers, log);

            // Hide construction geometry
            foreach (var item in construction)
            {
                model.ClearSelection2(true);
                item.Select2(false, 0);
                if (item.GetTypeName2() == "RefPlane") model.BlankRefGeom();
                else model.BlankSketch();
            }
            construction.Clear();
            model.ClearSelection2(true);

            // Render isometric and zoomed joint preview, and save
            model.ShowNamedView2("", (int)swStandardViews_e.swIsometricView);
            model.ViewZoomtofit2();
            int errors = 0, warnings = 0;
            bool saved = model.Extension.SaveAs(outPart, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, ref errors, ref warnings);
            log.Add("saved " + saved + " errors " + errors + " warnings " + warnings);
            model.SaveBMP(outIsoBmp, 1600, 1000);

            // Zoom in near crown / spine slit / step-post joint cluster for inspection
            model.ViewZoomTo2(-2.2, 4.2, -3.8, 2.2, 6.7, 0.5);
            model.SaveBMP(outZoomBmp, 1600, 1000);

            return string.Join("\n", log);
        }
        catch (Exception ex)
        {
            Log(log, "EXCEPTION: " + ex.ToString());
            File.WriteAllText(outPart + ".error.log", string.Join("\n", log));
            throw;
        }
    }
}
