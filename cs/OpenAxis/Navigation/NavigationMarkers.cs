using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using OpenAxis.Client;
using OpenAxis.Geometry;

namespace OpenAxis.Navigation
{
    public enum NavigationTarget { Camera, Object }
    public enum MarkerRole { Pivot, Anchor, RailTarget }
    public enum MarkerShape { Radial, Crosshair }

    public sealed class MarkerBitmap
    {
        public int Width { get; }
        public int Height => Width;
        public double LogicalWidth { get; }
        public double LogicalHeight => LogicalWidth;
        /// <summary>Owned, top-to-bottom, straight-alpha RGBA8 pixels.</summary>
        public byte[] Pixels { get; }
        internal MarkerBitmap(int side, double logical)
        { Width = side; LogicalWidth = logical; Pixels = new byte[side * side * 4]; }
    }

    public readonly struct TickRectangle
    {
        public double Left { get; }
        public double Bottom { get; }
        public double Right { get; }
        public double Top { get; }
        internal TickRectangle(double left, double bottom, double right, double top)
        { Left = left; Bottom = bottom; Right = right; Top = top; }
        internal TickRectangle Expand(double w) => new(Left-w, Bottom-w, Right+w, Top+w);
        internal bool Contains(TickRectangle r) =>
            Left <= r.Left && Bottom <= r.Bottom && Right >= r.Right && Top >= r.Top;
    }

    public sealed class MarkerStyle
    {
        public (byte R, byte G, byte B) Color { get; }
        public (byte R, byte G, byte B) OutlineColor { get; }
        public double InnerRadiusPx { get; }
        public double OuterRadiusPx { get; }
        public double OutlineWidthPx { get; }
        public MarkerShape Shape { get; }
        public MarkerStyle((byte, byte, byte) color, double innerRadiusPx, double outerRadiusPx,
            (byte, byte, byte) outlineColor, double outlineWidthPx, MarkerShape shape = MarkerShape.Radial)
        {
            if (shape != MarkerShape.Radial && shape != MarkerShape.Crosshair) throw new ArgumentOutOfRangeException(nameof(shape));
            if (!(innerRadiusPx >= 0 && innerRadiusPx < outerRadiusPx && outerRadiusPx < double.PositiveInfinity))
                throw new ArgumentOutOfRangeException(nameof(outerRadiusPx));
            if (!(outlineWidthPx >= 0 && outlineWidthPx < double.PositiveInfinity))
                throw new ArgumentOutOfRangeException(nameof(outlineWidthPx));
            Color = color; InnerRadiusPx = innerRadiusPx; OuterRadiusPx = outerRadiusPx;
            OutlineColor = outlineColor; OutlineWidthPx = outlineWidthPx; Shape = shape;
        }
        public static MarkerStyle DefaultPivot { get; } = new((0,255,0), 0, 4, (0,0,0), 1.5);
        public static MarkerStyle DefaultAnchor { get; } = new((0,255,255), 2.5, 4.5, (0,0,0), 1, MarkerShape.Crosshair);
        public static MarkerStyle DefaultRailTarget { get; } = new((255,255,255), 0, 4, (0,0,0), 1.5);

        public IReadOnlyList<TickRectangle> TickRectangles() => new TickRectangle[] {
            new(InnerRadiusPx,-.5,OuterRadiusPx,.5), new(-OuterRadiusPx,-.5,-InnerRadiusPx,.5),
            new(-.5,InnerRadiusPx,.5,OuterRadiusPx), new(-.5,-OuterRadiusPx,.5,-InnerRadiusPx)
        };
        /// <summary>Partitions fill and outline into nonoverlapping logical-pixel rectangles.</summary>
        public IEnumerable<(TickRectangle Rectangle, (byte R,byte G,byte B) Color)> TickLayers()
        {
            var fill = TickRectangles();
            var outline = fill.Select(r => r.Expand(OutlineWidthPx)).ToArray();
            var edges = fill.Concat(outline).ToArray();
            var xs = edges.SelectMany(r => new[] { r.Left,r.Right }).Distinct().OrderBy(x=>x).ToArray();
            var ys = edges.SelectMany(r => new[] { r.Bottom,r.Top }).Distinct().OrderBy(y=>y).ToArray();
            for (int i = 1; i < xs.Length; i++)
                for (int j = 1; j < ys.Length; j++)
                {
                    var cell = new TickRectangle(xs[i-1],ys[j-1],xs[i],ys[j]);
                    if (fill.Any(r => r.Contains(cell))) yield return (cell,Color);
                    else if (outline.Any(r => r.Contains(cell))) yield return (cell,OutlineColor);
                }
        }

        /// <summary>Screen-facing triangle fill and outline in logical pixels, centered at the origin.</summary>
        public IEnumerable<((double X,double Y) A,(double X,double Y) B,(double X,double Y) C,(byte R,byte G,byte B) Color)> Triangles()
        {
            if (Shape == MarkerShape.Crosshair)
            {
                foreach (var (r,color) in TickLayers())
                {
                    yield return ((r.Left,r.Bottom),(r.Right,r.Bottom),(r.Right,r.Top),color);
                    yield return ((r.Left,r.Bottom),(r.Right,r.Top),(r.Left,r.Top),color);
                }
                yield break;
            }
            var bands = new[] { (Math.Max(0,InnerRadiusPx-OutlineWidthPx),InnerRadiusPx,OutlineColor),
                (InnerRadiusPx,OuterRadiusPx,Color),(OuterRadiusPx,OuterRadiusPx+OutlineWidthPx,OutlineColor) };
            foreach (var (inner,outer,color) in bands)
            {
                if (outer <= inner) continue;
                for (int i=0;i<64;i++)
                {
                    (double,double) Edge(double radius,int n) =>
                        (radius*Math.Cos(n*Math.PI/32),radius*Math.Sin(n*Math.PI/32));
                    yield return (Edge(inner,i),Edge(outer,i),Edge(outer,i+1),color);
                    if (inner > 0) yield return (Edge(inner,i),Edge(outer,i+1),Edge(inner,i+1),color);
                }
            }
        }

        public MarkerBitmap Rasterize(double pixelRatio)
        {
            if (!(pixelRatio > 0 && pixelRatio < double.PositiveInfinity)) throw new ArgumentOutOfRangeException(nameof(pixelRatio));
            bool cross = Shape == MarkerShape.Crosshair;
            double logical = 2 * ((cross ? Math.Max(.5, OuterRadiusPx) : OuterRadiusPx) + OutlineWidthPx);
            double side = Math.Ceiling(logical * pixelRatio);
            if (!(side > 0 && side <= 256)) throw new ArgumentOutOfRangeException(nameof(pixelRatio), "Marker exceeds bitmap limits.");
            var bitmap = new MarkerBitmap((int)side, logical);
            double inner = InnerRadiusPx * pixelRatio, outer = OuterRadiusPx * pixelRatio;
            double width = OutlineWidthPx * pixelRatio, half = .5 * pixelRatio;
            double hole = Math.Max(0, inner-width), edge = outer+width;
            var samples = Enumerable.Range(0, bitmap.Width*4).Select(i => Math.Abs((i+.5)/4-side/2)).ToArray();
            for (int y = 0; y < bitmap.Height; y++)
                for (int x = 0; x < bitmap.Width; x++)
                {
                    int fill = 0, covered = 0;
                    for (int j = 0; j < 4; j++)
                        for (int i = 0; i < 4; i++)
                        {
                            double dx = samples[4*x+i], dy = samples[4*y+j];
                            if (cross)
                            {
                                if ((inner <= dx && dx < outer && dy < half) || (inner <= dy && dy < outer && dx < half)) fill++;
                                if ((hole <= dx && dx < edge && dy < half+width) || (hole <= dy && dy < edge && dx < half+width)) covered++;
                            }
                            else
                            {
                                double squared = dx*dx+dy*dy;
                                if (inner*inner <= squared && squared < outer*outer) fill++;
                                if (hole*hole <= squared && squared < edge*edge) covered++;
                            }
                        }
                    if (covered == 0) continue;
                    byte Blend(byte color, byte outline) => (byte)((fill*color + (covered-fill)*outline + covered/2)/covered);
                    int offset = 4*(y*bitmap.Width+x);
                    bitmap.Pixels[offset] = Blend(Color.R, OutlineColor.R);
                    bitmap.Pixels[offset+1] = Blend(Color.G, OutlineColor.G);
                    bitmap.Pixels[offset+2] = Blend(Color.B, OutlineColor.B);
                    bitmap.Pixels[offset+3] = (byte)((255*covered+8)/16);
                }
            return bitmap;
        }

        internal static MarkerStyle Resolve(Dictionary<string,object> roles, string key, MarkerStyle fallback)
        {
            if (!roles.TryGetValue(key,out var raw)) return fallback;
            try
            {
                var map = MsgUtil.ToMap(raw,key);
                object Field(string name) => MsgUtil.Req(map,name,key);
                double Number(string name) => MsgUtil.Finite(Field(name),name);
                (byte,byte,byte) Rgb(string name)
                {
                    if (!(Field(name) is IList list) || list is byte[] || list.Count != 3) throw new ArgumentException(name);
                    byte Component(int index)
                    {
                        var n = MsgUtil.Integer(list[index]!,name);
                        if (n > 255) throw new ArgumentException(name);
                        return (byte)n;
                    }
                    return (Component(0),Component(1),Component(2));
                }
                var shape = map.TryGetValue("shape",out var value) ? value : "radial";
                return new MarkerStyle(Rgb("color"),Number("inner_radius_px"),Number("outer_radius_px"),
                    Rgb("outline_color"),Number("outline_width_px"),shape switch {
                        "radial" => MarkerShape.Radial, "crosshair" => MarkerShape.Crosshair, _ => throw new ArgumentException("shape") });
            }
            catch (ArgumentException) { return fallback; }
        }
        internal bool SameAs(MarkerStyle other) => Shape == other.Shape && Color == other.Color &&
            OutlineColor == other.OutlineColor && InnerRadiusPx == other.InnerRadiusPx &&
            OuterRadiusPx == other.OuterRadiusPx && OutlineWidthPx == other.OutlineWidthPx;
    }

    public sealed class NavigationMarker
    {
        public MarkerRole Role { get; }
        public Vec3 Point { get; }
        public MarkerStyle Style { get; }
        public NavigationMarker(MarkerRole role, Vec3 point, MarkerStyle style)
        { Role = role; Point = point; Style = style; }
    }
    public interface INavigationMarkerRenderer
    {
        void ShowNavigationMarkers(object context, NavigationTarget target, IReadOnlyList<NavigationMarker> markers);
    }
}
