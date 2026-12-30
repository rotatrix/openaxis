#pragma once
#include "protocol.hpp"
#include <optional>
#include <string>

namespace openaxis {
struct ViewportRect { double x, y, width, height; };
struct ViewportWindow { std::string kind, id; };

class ViewportSample {
    Value bounds_ = nullptr;

public:
    ViewportSample() = default;
    ViewportSample(const std::string &space, ViewportRect r, const std::optional<ViewportWindow> &window) {
        if (space != "client-relative" && space != "desktop-relative")
            throw std::invalid_argument("invalid viewport coordinate space");
        Value bounds = {{"coordinate_space", space},
                        {"rect", {{"x", r.x}, {"y", r.y}, {"width", r.width}, {"height", r.height}}}};
        if (window) bounds["window"] = {{"kind", window->kind}, {"id", window->id}};
        bounds_ = viewport_bounds_value({{"bounds", bounds}}).at("bounds");
    }
    std::optional<ViewportRect> rect() const {
        if (bounds_.is_null()) return {};
        const auto &r = bounds_.at("rect");
        return ViewportRect{r.at("x").get<double>(), r.at("y").get<double>(),
                            r.at("width").get<double>(), r.at("height").get<double>()};
    }
    std::optional<ViewportWindow> window() const {
        if (!bounds_.contains("window")) return {};
        const auto &w = bounds_.at("window");
        return ViewportWindow{w.at("kind").get<std::string>(), w.at("id").get<std::string>()};
    }
    std::optional<std::string> coordinate_space() const {
        if (bounds_.is_null()) return {};
        return bounds_.at("coordinate_space").get<std::string>();
    }
    Value fact() const { return {{"bounds", bounds_}}; }
    bool operator==(const ViewportSample &other) const { return bounds_ == other.bounds_; }
    bool operator!=(const ViewportSample &other) const { return !(*this == other); }
};

namespace viewport {
inline ViewportSample clear() { return {}; }
inline ViewportSample client_relative(ViewportRect r, std::optional<ViewportWindow> window = {}) {
    return {"client-relative", r, window};
}
inline ViewportSample desktop_relative(ViewportRect r, std::optional<ViewportWindow> window = {}) {
    return {"desktop-relative", r, window};
}

namespace detail {
inline void check_region(ViewportRect r) {
    if (!(r.x >= 0 && r.y >= 0 && r.width > 0 && r.height > 0 &&
          r.x + r.width <= 1 && r.y + r.height <= 1))
        throw std::invalid_argument("region must be inside the unit square");
}
} // namespace detail

// Borrow live handles on the UI thread. Regions are top-left fractions of the drawable.
#ifdef _WIN32
ViewportSample from_hwnd(void *drawable, ViewportRect region = {0, 0, 1, 1});
#elif defined(__APPLE__)
ViewportSample from_nsview(void *view, ViewportRect region = {0, 0, 1, 1});
ViewportSample from_nswindow(void *window, ViewportRect region = {0, 0, 1, 1});
#elif defined(OPENAXIS_HAS_X11)
ViewportSample from_x11_window(void *display, unsigned long drawable, ViewportRect region = {0, 0, 1, 1});
#endif
} // namespace viewport
} // namespace openaxis
