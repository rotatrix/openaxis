#include <openaxis/markers.hpp>
#include <algorithm>
#include <set>

namespace openaxis {
namespace {
void validate(const MarkerStyle &s) {
    if (!std::isfinite(s.inner_radius_px) || !std::isfinite(s.outer_radius_px) ||
        !std::isfinite(s.outline_width_px) || s.inner_radius_px < 0 ||
        s.outer_radius_px <= s.inner_radius_px || s.outline_width_px < 0 ||
        (s.shape != MarkerShape::Radial && s.shape != MarkerShape::Crosshair))
        throw std::invalid_argument("Invalid marker style");
}
MarkerColor rgb(const Value &v) {
    if (!v.is_array() || v.size() != 3) throw std::invalid_argument("Expected an RGB triple");
    MarkerColor result{};
    for (std::size_t i = 0; i < result.size(); ++i) {
        auto component = integer(v[i]);
        if (component > 255) throw std::invalid_argument("Expected an sRGB byte");
        result[i] = static_cast<std::uint8_t>(component);
    }
    return result;
}
}
MarkerStyles resolve_marker_styles(const Value &roles) {
    MarkerStyles styles;
    auto read = [&](const char *role, MarkerStyle &style) {
        if (!roles.contains(role)) return;
        const auto &v = roles.at(role);
        try {
            const auto shape = v.value("shape", std::string("radial"));
            if (shape != "crosshair" && shape != "radial") return;
            auto dimension = [&](const char *name) {
                const auto &n = v.at(name);
                if (!n.is_number()) throw std::invalid_argument("Expected a numeric dimension");
                return n.get<double>();
            };
            MarkerStyle next{rgb(v.at("color")), dimension("inner_radius_px"), dimension("outer_radius_px"),
                rgb(v.at("outline_color")), dimension("outline_width_px"),
                shape == "crosshair" ? MarkerShape::Crosshair : MarkerShape::Radial};
            validate(next);
            style = next;
        } catch (const Value::exception &) {
            // Missing or incorrectly typed fields restore this role's default.
        } catch (const std::invalid_argument &) {}
    };
    read("pivot", styles.pivot);
    read("anchor", styles.anchor);
    read("rail_target", styles.rail_target);
    return styles;
}
std::array<TickRectangle, 4> MarkerStyle::tick_rectangles() const {
    validate(*this);
    const double i = inner_radius_px, o = outer_radius_px;
    return {{{i,-.5,o,.5}, {-o,-.5,-i,.5}, {-.5,i,.5,o}, {-.5,-o,.5,-i}}};
}
std::vector<TickLayer> MarkerStyle::tick_layers() const {
    const auto ticks = tick_rectangles();
    auto outlines = ticks;
    std::set<double> xs, ys;
    for (auto &r : outlines) {
        r[0] -= outline_width_px; r[1] -= outline_width_px;
        r[2] += outline_width_px; r[3] += outline_width_px;
    }
    for (const auto &rects : {ticks, outlines})
        for (const auto &r : rects) {
            xs.insert({r[0],r[2]}); ys.insert({r[1],r[3]});
        }
    TickLayer fill{color, {}}, outline{outline_color, {}};
    for (auto x = std::next(xs.begin()); x != xs.end(); ++x)
        for (auto y = std::next(ys.begin()); y != ys.end(); ++y) {
            TickRectangle cell{*std::prev(x), *std::prev(y), *x, *y};
            auto covers = [&](const TickRectangle &r) {
                return r[0] <= cell[0] && r[1] <= cell[1] && r[2] >= cell[2] && r[3] >= cell[3];
            };
            if (std::any_of(ticks.begin(), ticks.end(), covers)) fill.rectangles.push_back(cell);
            else if (std::any_of(outlines.begin(), outlines.end(), covers)) outline.rectangles.push_back(cell);
        }
    if (outline.rectangles.empty()) return {fill};
    return {fill, outline};
}
std::vector<MarkerTriangleLayer> MarkerStyle::triangle_layers() const {
    validate(*this);
    std::vector<MarkerTriangleLayer> layers;
    if (shape == MarkerShape::Crosshair) {
        for (const auto &ticks : tick_layers()) {
            layers.push_back({ticks.color, {}});
            auto &vertices = layers.back().vertices;
            for (const auto &r : ticks.rectangles) {
                vertices.insert(vertices.end(), {{r[0],r[1]}, {r[2],r[1]}, {r[2],r[3]},
                                                 {r[0],r[1]}, {r[2],r[3]}, {r[0],r[3]}});
            }
        }
    } else {
        auto band = [&](double inner, double outer, MarkerColor rgb) {
            if (inner >= outer) return;
            layers.push_back({rgb, {}});
            auto &vertices = layers.back().vertices;
            constexpr int sides = 64;
            using Point = std::array<double, 2>;
            Point a{inner,0}, b{outer,0};
            for (int i = 1; i <= sides; ++i) {
                const double angle = i*6.283185307179586/sides;
                const double x = i == sides ? 1 : std::cos(angle), y = i == sides ? 0 : std::sin(angle);
                Point c{inner*x,inner*y}, d{outer*x,outer*y};
                vertices.insert(vertices.end(), {a,b,d});
                if (inner > 0) vertices.insert(vertices.end(), {a,d,c});
                a = c; b = d;
            }
        };
        band(std::max(0.,inner_radius_px-outline_width_px), inner_radius_px, outline_color);
        band(inner_radius_px, outer_radius_px, color);
        band(outer_radius_px, outer_radius_px+outline_width_px, outline_color);
    }
    return layers;
}
MarkerBitmap MarkerStyle::rasterize(double ratio) const {
    validate(*this);
    const bool cross = shape == MarkerShape::Crosshair;
    const double logical = 2 * ((cross ? std::max(.5, outer_radius_px) : outer_radius_px) + outline_width_px);
    const double extent = logical * ratio;
    if (!(extent > 0 && extent <= 256)) throw std::invalid_argument("Marker must fit 256 device pixels per side");
    const int side = static_cast<int>(std::ceil(extent));
    MarkerBitmap bitmap{side, side, logical, logical, std::vector<std::uint8_t>(side * side * 4)};
    const double inner = inner_radius_px * ratio, outer = outer_radius_px * ratio;
    const double width = outline_width_px * ratio, hole = std::max(0., inner-width), edge = outer+width;
    auto tick = [](double x, double y, double lo, double hi, double half) {
        return (lo <= x && x < hi && y < half) || (lo <= y && y < hi && x < half);
    };
    for (int y = 0; y < side; ++y) for (int x = 0; x < side; ++x) {
        int fill = 0, covered = 0;
        for (int j = 0; j < 4; ++j) for (int i = 0; i < 4; ++i) {
            const double dx = std::abs(x + (i+.5)/4 - side*.5), dy = std::abs(y + (j+.5)/4 - side*.5);
            if (cross) {
                fill += tick(dx, dy, inner, outer, .5*ratio);
                covered += tick(dx, dy, hole, edge, .5*ratio+width);
            } else {
                const double square = dx*dx + dy*dy;
                fill += inner*inner <= square && square < outer*outer;
                covered += hole*hole <= square && square < edge*edge;
            }
        }
        if (!covered) continue;
        auto pixel = bitmap.pixels.data() + (y*side+x)*4;
        for (int c = 0; c < 3; ++c)
            pixel[c] = static_cast<std::uint8_t>((fill*color[c]+(covered-fill)*outline_color[c]+covered/2)/covered);
        pixel[3] = static_cast<std::uint8_t>((255*covered+8)/16);
    }
    return bitmap;
}
} // namespace openaxis
