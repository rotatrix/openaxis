#include <openaxis/viewport.hpp>
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

namespace openaxis::viewport {
ViewportSample from_hwnd(void *drawable, ViewportRect region) {
    detail::check_region(region);
    HWND hwnd = static_cast<HWND>(drawable);
    if (!hwnd) return clear();
    struct DpiScope {
        DPI_AWARENESS_CONTEXT previous = SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE);
        ~DpiScope() { if (previous) SetThreadDpiAwarenessContext(previous); }
    } scope;
    if (!scope.previous) return clear();
    HWND root = GetAncestor(hwnd, GA_ROOT);
    DWORD owner = 0;
    RECT rect{};
    POINT pt{};
    if (!root || !IsWindowVisible(hwnd) || IsIconic(root) ||
        !GetWindowThreadProcessId(root, &owner) || owner != GetCurrentProcessId() ||
        !GetClientRect(hwnd, &rect) || !ClientToScreen(hwnd, &pt) || !ScreenToClient(root, &pt))
        return clear();
    double w = rect.right - rect.left, h = rect.bottom - rect.top;
    if (w <= 0 || h <= 0) return clear();
    return client_relative({pt.x + region.x*w, pt.y + region.y*h, region.width*w, region.height*h},
                           ViewportWindow{"win32-hwnd", std::to_string(reinterpret_cast<std::uintptr_t>(root))});
}
} // namespace openaxis::viewport
