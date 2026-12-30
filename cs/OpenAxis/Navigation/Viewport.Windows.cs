using System;
using System.Globalization;
using System.Runtime.InteropServices;

namespace OpenAxis.Navigation
{
    public static partial class Viewport
    {
        private static class Win32
        {
            [StructLayout(LayoutKind.Sequential)] internal struct Point { internal int X, Y; }
            [StructLayout(LayoutKind.Sequential)] internal struct Rect { internal int Left, Top, Right, Bottom; }
            [DllImport("user32.dll")] internal static extern IntPtr SetThreadDpiAwarenessContext(IntPtr value);
            [DllImport("user32.dll")] internal static extern IntPtr GetAncestor(IntPtr hwnd, uint flags);
            [DllImport("user32.dll")] internal static extern bool IsWindowVisible(IntPtr hwnd);
            [DllImport("user32.dll")] internal static extern bool IsIconic(IntPtr hwnd);
            [DllImport("user32.dll")] internal static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
            [DllImport("kernel32.dll")] internal static extern uint GetCurrentProcessId();
            [DllImport("user32.dll")] internal static extern bool GetClientRect(IntPtr hwnd, out Rect rect);
            [DllImport("user32.dll")] internal static extern bool ClientToScreen(IntPtr hwnd, ref Point pt);
            [DllImport("user32.dll")] internal static extern bool ScreenToClient(IntPtr hwnd, ref Point pt);
        }

        public static ViewportSample FromHwnd(IntPtr drawable, ViewportRect? region = null)
        {
            var r = Region(region);
            if (drawable == IntPtr.Zero || !RuntimeInformation.IsOSPlatform(OSPlatform.Windows)) return Clear();
            IntPtr previous;
            try { previous = Win32.SetThreadDpiAwarenessContext(new IntPtr(-3)); }
            catch (EntryPointNotFoundException) { return Clear(); }
            if (previous == IntPtr.Zero) return Clear();
            try
            {
                var root = Win32.GetAncestor(drawable, 2);
                var pt = new Win32.Point();
                if (root == IntPtr.Zero || !Win32.IsWindowVisible(drawable) || Win32.IsIconic(root) ||
                    Win32.GetWindowThreadProcessId(root, out var owner) == 0 || owner != Win32.GetCurrentProcessId() ||
                    !Win32.GetClientRect(drawable, out var rect) || !Win32.ClientToScreen(drawable, ref pt) ||
                    !Win32.ScreenToClient(root, ref pt)) return Clear();
                int w = rect.Right - rect.Left, h = rect.Bottom - rect.Top;
                if (w <= 0 || h <= 0) return Clear();
                ulong id = IntPtr.Size == 4 ? unchecked((uint)root.ToInt32()) : unchecked((ulong)root.ToInt64());
                return ClientRelative(new ViewportRect(pt.X + w*r.X, pt.Y + h*r.Y, w*r.Width, h*r.Height),
                    new ViewportWindow("win32-hwnd", id.ToString(CultureInfo.InvariantCulture)));
            }
            finally { Win32.SetThreadDpiAwarenessContext(previous); }
        }
    }
}
