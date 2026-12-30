#include <openaxis/viewport.hpp>
#include <fstream>
#include <stdexcept>
#include <vector>

using namespace openaxis;

static ViewportSample capture(const Value &fact) {
    const auto &b = fact.at("bounds");
    if (b.is_null()) return viewport::clear();
    const auto &r = b.at("rect");
    ViewportRect rect{r.at("x"), r.at("y"), r.at("width"), r.at("height")};
    std::optional<ViewportWindow> window;
    if (b.contains("window")) window = ViewportWindow{b.at("window").at("kind"), b.at("window").at("id")};
    return b.at("coordinate_space") == "client-relative"
        ? viewport::client_relative(rect, window) : viewport::desktop_relative(rect, window);
}

int main() {
    auto cases = Value::parse(std::ifstream(OPENAXIS_FIXTURES "/viewport-samples.json"));
    std::vector<ViewportSample> seen;
    for (const auto &fact : cases.at("valid")) {
        auto sample = capture(fact);
        auto copy = sample.fact();
        if (!copy.at("bounds").is_null()) copy["bounds"]["rect"]["width"] = -1;
        if (sample.fact() != fact || sample != capture(fact)) throw std::runtime_error("unstable sample");
        for (const auto &previous : seen)
            if (sample == previous) throw std::runtime_error("different samples compared equal");
        seen.push_back(sample);
    }
    for (const auto &fact : cases.at("invalid")) {
        try { capture(fact); }
        catch (const std::invalid_argument &) { continue; }
        throw std::runtime_error("invalid viewport accepted");
    }
}
