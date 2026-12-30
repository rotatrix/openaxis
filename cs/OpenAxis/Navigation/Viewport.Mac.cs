using System;
using System.Globalization;
using System.Runtime.InteropServices;

namespace OpenAxis.Navigation
{
    public static partial class Viewport
    {
        public static ViewportSample FromNSWindow(IntPtr window, ViewportRect? region = null)
        {
            var r = Region(region);
            if (window == IntPtr.Zero || !RuntimeInformation.IsOSPlatform(OSPlatform.OSX)) return Clear();
            return FromNSView(AppKit.Get(window, AppKit.ContentView), r);
        }

        public static ViewportSample FromNSView(IntPtr view, ViewportRect? region = null)
        {
            var r = Region(region);
            if (view == IntPtr.Zero || !RuntimeInformation.IsOSPlatform(OSPlatform.OSX)) return Clear();
            return AppKit.Capture(view, r);
        }

        private static class AppKit
        {
            const string ObjC = "/usr/lib/libobjc.A.dylib";
            [StructLayout(LayoutKind.Sequential)] struct Rect { internal double X, Y, W, H; }
            [StructLayout(LayoutKind.Sequential)] struct Point { internal double X, Y; }
            [DllImport(ObjC)] static extern IntPtr objc_getClass(string name);
            [DllImport(ObjC)] static extern IntPtr sel_registerName(string name);
            [DllImport(ObjC, EntryPoint="objc_msgSend")] internal static extern IntPtr Get(IntPtr obj, IntPtr sel);
            [DllImport(ObjC, EntryPoint="objc_msgSend")] static extern byte Flag(IntPtr obj, IntPtr sel);
            [DllImport(ObjC, EntryPoint="objc_msgSend")] static extern Point Convert(IntPtr view, IntPtr sel, Point point, IntPtr target);
            [DllImport(ObjC, EntryPoint="objc_msgSend")] static extern Point ToScreen(IntPtr window, IntPtr sel, Point point);
            [DllImport(ObjC, EntryPoint="objc_msgSend")] static extern Rect ArmRect(IntPtr obj, IntPtr sel);
            [DllImport(ObjC, EntryPoint="objc_msgSend_stret")] static extern void IntelRect(out Rect result, IntPtr obj, IntPtr sel);
            internal static readonly IntPtr ContentView = sel_registerName("contentView");
            static readonly IntPtr Window = sel_registerName("window"), Visible = sel_registerName("isVisible"),
                Hidden = sel_registerName("isHiddenOrHasHiddenAncestor"), Miniaturized = sel_registerName("isMiniaturized"),
                Screens = sel_registerName("screens"), First = sel_registerName("firstObject"),
                Frame = sel_registerName("frame"), Bounds = sel_registerName("bounds"), Flipped = sel_registerName("isFlipped"),
                Number = sel_registerName("windowNumber"), ConvertPoint = sel_registerName("convertPoint:toView:"),
                ConvertScreen = sel_registerName("convertPointToScreen:");

            static Rect ReadRect(IntPtr obj, IntPtr sel)
            {
                if (RuntimeInformation.ProcessArchitecture != Architecture.X64) return ArmRect(obj, sel);
                IntelRect(out var result, obj, sel);
                return result;
            }

            internal static ViewportSample Capture(IntPtr view, ViewportRect r)
            {
                var window = Get(view, Window);
                if (window == IntPtr.Zero || Flag(window, Visible) == 0 || Flag(window, Miniaturized) != 0 ||
                    Flag(view, Hidden) != 0) return Clear();
                long id = Get(window, Number).ToInt64();
                var primary = Get(Get(objc_getClass("NSScreen"), Screens), First);
                if (id <= 0 || primary == IntPtr.Zero) return Clear();
                var frame = ReadRect(primary, Frame);
                var b = ReadRect(view, Bounds);
                if (b.W <= 0 || b.H <= 0) return Clear();
                bool flipped = Flag(view, Flipped) != 0;
                Point Desktop(double x, double y)
                {
                    var p = new Point { X = b.X + x*b.W, Y = b.Y + (flipped ? y : 1-y)*b.H };
                    return ToScreen(window, ConvertScreen, Convert(view, ConvertPoint, p, IntPtr.Zero));
                }
                var a = Desktop(r.X, r.Y);
                var c = Desktop(r.X + r.Width, r.Y);
                var d = Desktop(r.X, r.Y + r.Height);
                var z = Desktop(r.X + r.Width, r.Y + r.Height);
                // A transformed NSView can rotate the local axes.
                double left = Math.Min(Math.Min(a.X, c.X), Math.Min(d.X, z.X));
                double right = Math.Max(Math.Max(a.X, c.X), Math.Max(d.X, z.X));
                double top = Math.Max(Math.Max(a.Y, c.Y), Math.Max(d.Y, z.Y));
                double bottom = Math.Min(Math.Min(a.Y, c.Y), Math.Min(d.Y, z.Y));
                if (right <= left || top <= bottom) return Clear();
                return DesktopRelative(new ViewportRect(left, frame.Y + frame.H - top, right - left, top - bottom),
                    new ViewportWindow("macos-window-number", id.ToString(CultureInfo.InvariantCulture)));
            }
        }
    }
}
