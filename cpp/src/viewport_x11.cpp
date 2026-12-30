#include <openaxis/viewport.hpp>
#include <X11/Xlib.h>

namespace openaxis::viewport {
ViewportSample from_x11_window(void *display, unsigned long drawable, ViewportRect region) {
    detail::check_region(region);
    if (drawable > 0xffffffffUL) throw std::invalid_argument("invalid XID");
    auto *d = static_cast<Display *>(display);
    if (!d || !drawable) return clear();
    XWindowAttributes a{};
    if (!XGetWindowAttributes(d, drawable, &a) || a.map_state != IsViewable ||
        a.width <= 0 || a.height <= 0) return clear();
    // WM_STATE is on the application window, below any window manager frame.
    Atom state = XInternAtom(d, "WM_STATE", True);
    Window top = drawable;
    while (top && top != a.root) {
        if (state) {
            Atom type{};
            int format{};
            unsigned long count{}, extra{};
            unsigned char *data = nullptr;
            int result = XGetWindowProperty(d, top, state, 0, 0, False, AnyPropertyType,
                                            &type, &format, &count, &extra, &data);
            if (data) XFree(data);
            if (result != Success) return clear();
            if (type == state) break;
        }
        Window root{}, parent{}, *children = nullptr;
        unsigned int count{};
        int ok = XQueryTree(d, top, &root, &parent, &children, &count);
        if (children) XFree(children);
        if (!ok || root != a.root || !parent) return clear();
        if (parent == root) break;
        top = parent;
    }
    int x{}, y{};
    Window child{};
    if (!top || top == a.root || !XTranslateCoordinates(d, drawable, top, 0, 0, &x, &y, &child))
        return clear();
    return client_relative({x + region.x*a.width, y + region.y*a.height,
                            region.width*a.width, region.height*a.height},
                           ViewportWindow{"x11-xid", std::to_string(top)});
}
} // namespace openaxis::viewport
