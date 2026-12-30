using System;
using System.Globalization;
using System.Runtime.InteropServices;

namespace OpenAxis.Navigation
{
    public static partial class Viewport
    {
        // The caller owns both the live Display* and the drawable.
        public static ViewportSample FromX11Window(IntPtr display, uint drawable, ViewportRect? region = null)
        {
            var r = Region(region);
            if (display == IntPtr.Zero || drawable == 0 || !RuntimeInformation.IsOSPlatform(OSPlatform.Linux))
                return Clear();
            try { return X11.Capture(display, drawable, r); }
            catch (DllNotFoundException) { return Clear(); }
        }

        private static class X11
        {
            const string Lib = "libX11.so.6";

            [StructLayout(LayoutKind.Sequential)]
            struct Attributes
            {
                internal int X, Y, Width, Height, Border, Depth;
                internal IntPtr Visual;
                internal nuint Root;
                internal int Class, BitGravity, Gravity, Backing;
                internal nuint Planes, Pixel;
                internal int Save;
                internal nuint Colormap;
                internal int Installed, MapState;
                internal nint All, Ours, Mask;
                internal int Override;
                internal IntPtr Screen;
            }

            [DllImport(Lib)] static extern int XGetWindowAttributes(IntPtr d, nuint id, out Attributes attrs);
            [DllImport(Lib)] static extern nuint XInternAtom(IntPtr d, string name, int onlyIfExists);
            [DllImport(Lib)] static extern int XGetWindowProperty(IntPtr d, nuint id, nuint key, nint offset,
                nint length, int delete, nuint requested, out nuint type, out int format,
                out nuint count, out nuint remaining, out IntPtr data);
            [DllImport(Lib)] static extern int XQueryTree(IntPtr d, nuint id, out nuint root, out nuint parent,
                out IntPtr children, out uint count);
            [DllImport(Lib)] static extern int XTranslateCoordinates(IntPtr d, nuint src, nuint dst, int x, int y,
                out int dx, out int dy, out nuint child);
            [DllImport(Lib)] static extern int XFree(IntPtr data);

            internal static ViewportSample Capture(IntPtr d, nuint drawable, ViewportRect r)
            {
                if (XGetWindowAttributes(d, drawable, out var a) == 0 || a.MapState != 2 ||
                    a.Width <= 0 || a.Height <= 0 || drawable == a.Root) return Clear();
                nuint state = XInternAtom(d, "WM_STATE", 1), top = drawable;
                while (true)
                {
                    // WM_STATE belongs to the client below any window manager frame.
                    if (state != 0)
                    {
                        int status = XGetWindowProperty(d, top, state, 0, 0, 0, 0, out var type,
                            out _, out _, out _, out var data);
                        if (data != IntPtr.Zero) XFree(data);
                        if (status != 0) return Clear();
                        if (type == state) break;
                    }
                    int ok = XQueryTree(d, top, out var root, out var parent, out var children, out _);
                    if (children != IntPtr.Zero) XFree(children);
                    if (ok == 0 || root != a.Root || parent == 0) return Clear();
                    if (parent == root) break;
                    top = parent;
                }
                if (XTranslateCoordinates(d, drawable, top, 0, 0, out var x, out var y, out _) == 0)
                    return Clear();
                return ClientRelative(new ViewportRect(x + r.X*a.Width, y + r.Y*a.Height,
                    r.Width*a.Width, r.Height*a.Height),
                    new ViewportWindow("x11-xid", ((ulong)top).ToString(CultureInfo.InvariantCulture)));
            }
        }
    }
}
