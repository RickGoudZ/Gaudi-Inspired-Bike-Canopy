// Joints: at every junction one tube runs through and the others are coped onto it.
//
// The order of precedence (Rank) decides who runs through:
//   1 long diagonal SW-NE   2 long diagonal NW-SE   3 cross arch
//   4 side arches           5 end arches
//   6 the half-arch pair that carries on through a side node (mitred to each other)
//   7 the other half arches
// A tube is coped against every tube above it that it meets. The side-node mitres are the
// structural member's own corner treatment; every other cut is the weldment Trim/Extend
// tool: feet against the Top Plane, then copes.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

public static partial class BuildFrame
{
    class Member
    {
        public string Type, Name;
        public int Rank, Index;
        public List<double[]> Nodes = new List<double[]>();
        public double[] Foot, Far;                       // end points; Far is the side node of a half arch
        public List<double[]> Samples = new List<double[]>();   // points on the tube surface, away from joints
    }

    static double Distance(double[] p, double[] q)
    {
        return Math.Sqrt(Math.Pow(p[0] - q[0], 2) + Math.Pow(p[1] - q[1], 2) + Math.Pow(p[2] - q[2], 2));
    }

    static bool Meet(Member a, Member b)
    {
        return a.Nodes.Any(p => b.Nodes.Any(q => Distance(p, q) < 0.01));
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
            if (Math.Abs(top[0]) < 0.01 && Math.Abs(top[2]) < 0.01) m.Nodes.Add(top);   // centre apex
        }

        if (b[1] > 0.01)                                 // half arch: foot a, side node b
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

    // the two half arches that carry on through each side node
    static List<Member[]> ThroughPairs(List<Member> members)
    {
        var through = members.Where(m => m.Rank == 6).ToList();
        return (from a in through
                from b in through
                where b.Index > a.Index && Distance(a.Far, b.Far) < 0.01
                select new[] { a, b }).ToList();
    }

    static List<IBody2> SolidBodies()
    {
        var bodies = (object[])((IPartDoc)model).GetBodies2((int)swBodyType_e.swSolidBody, false);
        return bodies.Cast<IBody2>().ToList();
    }

    // bodies are renamed by every trim and cut, so a member is found by where it is
    static bool Holds(IBody2 body, Member m)
    {
        var faces = ((object[])body.GetFaces()).Cast<IFace2>().ToList();
        return m.Samples.Any(s => faces.Any(f =>
        {
            var p = (double[])f.GetClosestPointOn(s[0], s[1], s[2]);
            return Distance(p, s) < 0.0005;
        }));
    }

    static List<IBody2> BodiesOf(Member m)
    {
        return SolidBodies().Where(b => Holds(b, m)).ToList();
    }

    static DispatchWrapper[] Wrap(IEnumerable<IBody2> bodies)
    {
        return bodies.Select(b => new DispatchWrapper(b)).ToArray();
    }

    static bool Trim(swSolidworksWeldmentEndCondOptions_e corner, swWeldmentTrimExtendOptionType_e options,
        List<IBody2> bodies, DispatchWrapper[] boundary, string name)
    {
        model.ClearSelection2(true);
        var feature = model.FeatureManager.InsertWeldmentTrimFeature2((int)corner, (int)options, 0.0, Wrap(bodies), boundary);
        if (feature == null) return false;
        feature.Name = name;
        bool warning;
        return feature.GetErrorCode2(out warning) == 0;
    }

    // one Trim/Extend of every tube against the Top Plane gives all feet a flat end
    static void TrimFeet(List<string> log)
    {
        Feature top = null;
        int planes = 0;
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            if (f.GetTypeName2() == "RefPlane" && ++planes == 2) top = f;    // Front, Top, Right
        if (!Trim(swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
                swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_AllowTrimmedExtensionTrim,
                SolidBodies(), new[] { new DispatchWrapper(top) }, "Trim/Extend - feet to ground"))
            log.Add("WARNING: ground trim failed");

        // Trim/Extend keeps the wedge below ground on tubes made of merged arcs, and the API
        // cannot tick its "discard" for them, so they go with Delete/Keep Body.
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

    static void Joints(List<Member> members, List<string> log)
    {
        // the two halves of a through pair are already mitred, so they are not coped on each other
        var partners = new HashSet<string>();
        foreach (var pair in ThroughPairs(members))
        {
            partners.Add(pair[0].Index + " " + pair[1].Index);
            partners.Add(pair[1].Index + " " + pair[0].Index);
        }

        // One Trim/Extend per level. Tubes of equal rank that meet each other go in successive levels.
        var order = members.OrderBy(m => m.Rank).ThenBy(m => m.Index).ToList();
        var above = order.ToDictionary(m => m, m => order.TakeWhile(k => k != m)
            .Where(k => Meet(k, m) && !partners.Contains(k.Index + " " + m.Index)).ToList());
        var step = new Dictionary<Member, int>();
        foreach (var m in order)
            step[m] = above[m].Where(k => k.Rank == m.Rank).Select(k => step[k] + 1).DefaultIfEmpty(0).Max();

        int number = 0;
        foreach (var level in order.Where(m => above[m].Count > 0).GroupBy(m => new { m.Rank, Step = step[m] }))
        {
            var bodies = level.SelectMany(BodiesOf).ToList();
            var tools = level.SelectMany(m => above[m]).Distinct().SelectMany(BodiesOf).ToList();
            var name = "Trim/Extend - cope " + (++number);
            if (!Trim(swSolidworksWeldmentEndCondOptions_e.swEndConditionTrim,
                    swWeldmentTrimExtendOptionType_e.swWeldmentTrimExtendOption_CopedCut, bodies, Wrap(tools), name))
                log.Add("WARNING: " + name + " failed: " + string.Join("; ", level.Select(m => m.Name)));
            else log.Add(name + ": " + level.Count() + " tubes");
        }
    }

    static void Check(List<Member> members, List<string> log)
    {
        var bodies = SolidBodies();
        foreach (var b in bodies.Where(b => !members.Any(m => Holds(b, m))))
            log.Add("WARNING: offcut " + b.Name + " " + (((double[])b.GetMassProperties(1.0))[3] * 1e6).ToString("0.0") + " cm3");
        foreach (var m in members)
        {
            int count = bodies.Count(b => Holds(b, m));
            int expected = m.Rank == 2 || m.Rank == 3 ? 2 : 1;   // split in two at the apex
            if (count != expected) log.Add("WARNING: " + m.Name + " is " + count + " bodies, expected " + expected);
        }
        double worst = 0;
        int overlapping = 0;
        for (int i = 0; i < bodies.Count; i++)
            for (int j = i + 1; j < bodies.Count; j++)
            {
                int error;
                var shared = (object[])((IBody2)bodies[i].Copy()).Operations2(
                    (int)swBodyOperationType_e.SWBODYINTERSECT, (Body2)bodies[j].Copy(), out error);
                if (shared == null) continue;
                var volume = shared.Cast<IBody2>().Sum(b => ((double[])b.GetMassProperties(1.0))[3]) * 1e6;
                worst = Math.Max(worst, volume);
                if (volume > 1)
                {
                    overlapping++;
                    var a = members.FirstOrDefault(m => Holds(bodies[i], m));
                    var b = members.FirstOrDefault(m => Holds(bodies[j], m));
                    log.Add(string.Format("  overlap {0:0.0} cm3: {1} / {2}", volume, a == null ? bodies[i].Name : a.Name, b == null ? bodies[j].Name : b.Name));
                }
            }
        var lowest = bodies.Min(b =>
        {
            double x, y, z;                              // GetBodyBox is loose on bent tubes
            ((Body2)b).GetExtremePoint(0, -1, 0, out x, out y, out z);
            return y;
        });
        var total = bodies.Sum(b => ((double[])b.GetMassProperties(1.0))[3]);
        log.Add(string.Format("solid bodies: {0}, volume {1:0.000000} m3, lowest point {2:0.0} mm", bodies.Count, total, lowest * 1000));
        var empty = 0;
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            if (f.GetTypeName2() == "CutListFolder" && ((IBodyFolder)f.GetSpecificFeature2()).GetBodyCount() == 0) empty++;
        log.Add("empty cut list folders: " + empty);
        var cuts = new List<string>();
        for (var f = (Feature)model.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            if (f.GetTypeName2() == "ICE") cuts.Add(f.Name);
        log.Add("extruded cuts: " + cuts.Count);
        log.Add(string.Format("overlapping pairs: {0}, largest overlap {1:0.0} cm3", overlapping, worst));
    }
}
