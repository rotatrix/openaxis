#include <openaxis/viewport.hpp>
#import <AppKit/AppKit.h>

namespace openaxis::viewport {
ViewportSample from_nsview(void *view, ViewportRect r) {
    detail::check_region(r);
    @autoreleasepool {
        NSView *v = (__bridge NSView *)view;
        NSWindow *window = v.window;
        NSScreen *primary = NSScreen.screens.firstObject;
        if (!primary || ![window isVisible] || [window isMiniaturized] || [v isHiddenOrHasHiddenAncestor] ||
            window.windowNumber <= 0) return clear();
        NSRect b = v.bounds;
        if (b.size.width <= 0 || b.size.height <= 0) return clear();
        NSRect local = NSMakeRect(b.origin.x + r.x*b.size.width,
            b.origin.y + ([v isFlipped] ? r.y : 1-r.y-r.height)*b.size.height,
            r.width*b.size.width, r.height*b.size.height);
        NSRect screen = [window convertRectToScreen:[v convertRect:local toView:nil]];
        if (NSIsEmptyRect(screen)) return clear();
        return desktop_relative({NSMinX(screen), NSMaxY(primary.frame)-NSMaxY(screen),
                                 NSWidth(screen), NSHeight(screen)},
                                ViewportWindow{"macos-window-number", std::to_string(window.windowNumber)});
    }
}

ViewportSample from_nswindow(void *window, ViewportRect r) {
    NSWindow *w = (__bridge NSWindow *)window;
    return from_nsview((__bridge void *)w.contentView, r);
}
} // namespace openaxis::viewport
