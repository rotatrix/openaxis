#pragma once
#include "protocol.hpp"
#include <array>
#include <type_traits>
#include <vector>

namespace openaxis {
enum class NavigationTarget { Camera, Object };
enum class MarkerRole { Pivot, Anchor, RailTarget };
enum class MarkerShape { Radial, Crosshair };
using MarkerColor = std::array<std::uint8_t, 3>;
using TickRectangle = std::array<double, 4>; // left, bottom, right, top
struct TickLayer {
    MarkerColor color;
    std::vector<TickRectangle> rectangles;
};
struct MarkerTriangleLayer {
    MarkerColor color;
    // Consecutive triples are disjoint triangles in centered logical pixels.
    std::vector<std::array<double, 2>> vertices;
};
struct MarkerBitmap {
    int width, height;
    double logical_width, logical_height;
    std::vector<std::uint8_t> pixels; // top-to-bottom, straight-alpha RGBA8
};
struct MarkerStyle {
    MarkerColor color;
    double inner_radius_px, outer_radius_px;
    MarkerColor outline_color;
    double outline_width_px;
    MarkerShape shape = MarkerShape::Radial;

    bool operator==(const MarkerStyle &s) const {
        return color == s.color && outline_color == s.outline_color && shape == s.shape &&
               inner_radius_px == s.inner_radius_px && outer_radius_px == s.outer_radius_px &&
               outline_width_px == s.outline_width_px;
    }
    std::array<TickRectangle, 4> tick_rectangles() const;
    std::vector<TickLayer> tick_layers() const;
    std::vector<MarkerTriangleLayer> triangle_layers() const;
    MarkerBitmap rasterize(double pixel_ratio) const;
    template<typename T, std::enable_if_t<std::is_same_v<T, bool>, int> = 0>
    MarkerBitmap rasterize(T) const = delete;
};
struct NavigationMarker {
    MarkerRole role;
    Vec3 point;
    MarkerStyle style;
};
struct MarkerStyles {
    bool operator==(const MarkerStyles &s) const {
        return pivot == s.pivot && anchor == s.anchor && rail_target == s.rail_target;
    }
    MarkerStyle pivot{{0,255,0}, 0, 4, {}, 1.5};
    MarkerStyle anchor{{0,255,255}, 2.5, 4.5, {}, 1, MarkerShape::Crosshair};
    MarkerStyle rail_target{{255,255,255}, 0, 4, {}, 1.5};
};
MarkerStyles resolve_marker_styles(const Value &roles);
} // namespace openaxis
