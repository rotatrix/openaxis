using System;
using System.Collections.Generic;
using OpenAxis.Client;

namespace OpenAxis.Navigation
{
    public readonly record struct ViewportRect
    {
        public double X { get; }
        public double Y { get; }
        public double Width { get; }
        public double Height { get; }

        public ViewportRect(double x, double y, double width, double height)
        {
            X = x; Y = y; Width = width; Height = height;
        }
    }

    public readonly record struct ViewportWindow
    {
        public string Kind { get; }
        public string Id { get; }
        public ViewportWindow(string kind, string id) { Kind = kind; Id = id; }
    }

    public readonly record struct ViewportSample
    {
        public string? CoordinateSpace { get; }
        public ViewportRect? Rect { get; }
        public ViewportWindow? Window { get; }

        internal ViewportSample(string space, ViewportRect rect, ViewportWindow? window)
        {
            CoordinateSpace = space; Rect = rect; Window = window;
            ViewportBounds.NormalizeValue(Fact());
        }

        public Dictionary<string, object> Fact()
        {
            if (Rect is not ViewportRect r)
                return new Dictionary<string, object> { ["bounds"] = null! };
            var bounds = new Dictionary<string, object> {
                ["coordinate_space"] = CoordinateSpace!,
                ["rect"] = new Dictionary<string, object> {
                    ["x"] = r.X, ["y"] = r.Y, ["width"] = r.Width, ["height"] = r.Height }
            };
            if (Window is ViewportWindow w)
                bounds["window"] = new Dictionary<string, object> { ["kind"] = w.Kind, ["id"] = w.Id };
            return new Dictionary<string, object> { ["bounds"] = bounds };
        }
    }

    public static partial class Viewport
    {
        public static ViewportSample Clear() => default;
        public static ViewportSample ClientRelative(ViewportRect rect, ViewportWindow? window = null)
            => new ViewportSample("client-relative", rect, window);
        public static ViewportSample DesktopRelative(ViewportRect rect, ViewportWindow? window = null)
            => new ViewportSample("desktop-relative", rect, window);

        private static ViewportRect Region(ViewportRect? region)
        {
            var r = region ?? new ViewportRect(0, 0, 1, 1);
            if (!(r.X >= 0 && r.Y >= 0 && r.Width > 0 && r.Height > 0 &&
                  r.X + r.Width <= 1 && r.Y + r.Height <= 1))
                throw new ArgumentOutOfRangeException(nameof(region), "Region must be inside the unit square");
            return r;
        }
    }
}
