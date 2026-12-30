#include <openaxis/navigation.hpp>
#include "pump_scheduler.hpp"
#include <fstream>
#include <iostream>
using namespace openaxis;
void check(bool value, const char *message) { if (!value) throw std::runtime_error(message); }
// Native contexts need not be strings or JSON-serializable.
struct Context { int viewport, operation; };
struct Adapter : NavigationAdapter {
    Context current{3, 1};
    Pose pose{{0, 0, 5}, {}, .8};
    bool object = false, available = true;
    int captures = 0, queries = 0, writes = 0, observations = 0;
    std::optional<std::int64_t> last_gesture, last_sequence;
    std::vector<int> cleared;
    std::vector<std::string> facts;
    std::function<void()> during_resolve, during_write;
    Value viewport;
    NavigationContext capture_context() override { ++captures; return available ? NavigationContext(current) : NavigationContext{}; }
    bool is_current(const NavigationContext &value) override {
        const auto &c = std::any_cast<const Context &>(value);
        return available && c.viewport == current.viewport && c.operation == current.operation;
    }
    struct Capture : NavigationCapture {
        Adapter &adapter;
        Pose initial;
        explicit Capture(Adapter &a) : adapter(a), initial(a.pose) {}
        Value resolve(const std::string &name) override {
            adapter.facts.push_back(name);
            if (adapter.during_resolve) adapter.during_resolve();
            if (name == "viewport.bounds") return adapter.viewport;
            if (name == (adapter.object ? "object.pose" : "camera.pose")) return pose_value(initial);
            if (name == "unavailable") return nullptr;
            if (name == "broken") throw std::runtime_error("native fact failed");
            return 42;
        }
        std::optional<Pose> initial_observation() override { ++adapter.observations; return initial; }
    };
    std::unique_ptr<NavigationCapture> begin_query(const NavigationContext &context) override {
        check(is_current(context), "begin_query used a stale context");
        ++queries; return std::make_unique<Capture>(*this);
    }
    WriteResult apply_pose(const NavigationContext &context, const NavigationPose &value, const Value &, std::optional<Vec3>) override {
        check(is_current(context), "write used a replacement context");
        ++writes; pose = value;
        last_gesture = value.gesture_id; last_sequence = value.seq;
        if (during_write) during_write();
        return {true, pose};
    }
    void show_pivot(const NavigationContext &context, std::optional<Vec3> point) override {
        if (!point) cleared.push_back(std::any_cast<const Context &>(context).operation);
    }
};
Value query(int id, Value params) {
    return {{"type", "request"}, {"id", id}, {"method", "navigation.query"}, {"params", std::move(params)}};
}
Value output(const char *type, const Pose &pose, int gesture, int seq) {
    auto m = pose_value(pose); m["type"] = type; m["gesture_id"] = gesture; m["seq"] = seq; return m;
}
struct FeedbackAdapter : Adapter, NavigationMarkerRenderer {
    std::vector<std::vector<NavigationMarker>> feedback;
    bool fail_feedback = false;
    std::vector<NavigationTarget> targets;
    int legacy_calls = 0;
    void show_pivot(const NavigationContext &context, std::optional<Vec3> point) override {
        ++legacy_calls; Adapter::show_pivot(context, point);
    }
    void show_navigation_markers(const NavigationContext &, NavigationTarget target, const std::vector<NavigationMarker> &value) override {
        if (fail_feedback) throw std::runtime_error("renderer unavailable");
        feedback.push_back(value);
        targets.push_back(target);
    }
};
void marker_lifecycle() {
    FeedbackAdapter camera, object;
    object.object = true; object.pose.fov = 0;
    PumpScheduler scheduler;
    NavigationOptions options; options.scheduler = &scheduler; options.object_adapter = &object;
    NavigationSession session(camera, [](const Value &) { return true; }, nullptr, options);
    auto bind = [&](int gesture) {
        session.receive({{"type","motion_start"}, {"gesture_id",gesture}});
        session.receive(query(gesture, {{"gesture_id",gesture},{"values",{"camera.pose","object.pose"}}}));
        scheduler.drain();
    };
    bind(1);
    const ObjectPivot legacy{1,{1,2,3}};
    session.receive(message_value(legacy));
    session.receive(message_value(CameraPivot{1,{2,2,2}, Vec3{3,3,3}}));
    scheduler.drain();
    check(object.feedback.back().size() == 1 && object.targets.back() == NavigationTarget::Object, "object pivot");
    check(camera.feedback.back().size() == 2 && camera.targets.back() == NavigationTarget::Camera, "camera snapshot");
    session.receive(message_value(ObjectPivot{1,{1,2,3},Vec3{1,2,3}}));
    scheduler.drain();
    check(object.feedback.back().size() == 1 && camera.feedback.size() == 1, "coincident reference");
    Value style = {{"color",{12,34,56}},{"inner_radius_px",0},{"outer_radius_px",6},{"outline_color",{1,2,3}},{"outline_width_px",1}};
    session.receive(message_value(NavigationMarkerStyles{ {{"pivot",style}} }));
    session.receive({{"type","navigation.marker_styles"},{"roles",nullptr}});
    scheduler.drain();
    check(camera.feedback.back()[0].style.outer_radius_px == 6 && object.feedback.back()[0].style.outer_radius_px == 6, "stationary style refresh");
    session.receive(message_value(NavigationMarkerStyles{}));
    scheduler.drain();
    check(camera.feedback.back()[0].style.outer_radius_px == 4 && object.feedback.back()[0].style.outer_radius_px == 4, "default restoration");
    session.receive(message_value(NavigationMarkerStyles{ {{"pivot",style}} }));
    session.connection_changed();
    bind(2);
    session.receive(message_value(CameraPivot{2,{0,0,0}}));
    scheduler.drain();
    check(object.feedback.back().empty() && camera.feedback.back()[0].style.outer_radius_px == 4, "reconnect retained references or styles");
    session.receive(message_value(NavigationMarkerStyles{ {{"pivot",style}} }));
    ++camera.current.operation;
    scheduler.drain();
    check(!session.active() && camera.feedback.back().empty() && object.feedback.back().empty(), "style refreshed a retired context");
    check(!camera.legacy_calls && !object.legacy_calls, "legacy renderer called alongside markers");

    bind(7);
    std::ifstream input(std::string(OPENAXIS_FIXTURES) + "/markers.json");
    Value fixture;
    input >> fixture;
    for (const auto &sample : fixture.at("pivot_snapshots")) {
        const auto &message = sample.at("message");
        auto &adapter = message.at("type") == "camera.pivot" ? camera : object;
        const auto before = adapter.feedback.size();
        session.receive(message);
        scheduler.drain();
        check(adapter.feedback.size() == before + 1, "fixture snapshot was not delivered");
        const auto &snapshot = adapter.feedback.back();
        check(snapshot.size() == sample.at("roles").size(), "fixture marker count");
        for (std::size_t i = 0; i < snapshot.size(); ++i) {
            const bool pivot_role = sample.at("roles").at(i) == "pivot";
            check(snapshot[i].role == (pivot_role ? MarkerRole::Pivot : MarkerRole::Anchor), "fixture role");
            check(vector_value(snapshot[i].point) == message.at(pivot_role ? "point" : "anchor"), "fixture point");
        }
    }
}
void viewport_lifecycle() {
    Value fixture;
    std::ifstream(std::string(OPENAXIS_FIXTURES) + "/viewport-lifecycle.json") >> fixture;
    for (bool reports : {false, true}) {
        Adapter adapter;
        adapter.available = false;
        adapter.viewport = {{"bounds", fixture.at("bounds")}};
        PumpScheduler scheduler;
        NavigationOptions options;
        options.scheduler = &scheduler;
        options.reports_viewport_bounds = reports;
        std::vector<Value> sent;
        NavigationSession session(adapter, [&](const Value &m) { sent.push_back(m); return true; }, nullptr, options);
        Value stages = Value::array();
        auto capture = [&] {
            scheduler.drain();
            Value stage = Value::array();
            for (const auto &m : sent) if (m["type"] == "viewport.bounds") {
                if (m["bounds"].is_null()) {
                    check(!m.contains("gesture_id"), "lost viewport clears idle placement");
                    stage.push_back("clear");
                } else {
                    check(m["bounds"] == fixture.at("bounds"), "viewport bounds changed");
                    if (m.contains("gesture_id")) check(m["gesture_id"] == 7, "incorrect viewport gesture");
                    stage.push_back(m.contains("gesture_id") ? "bound" : "idle");
                }
            }
            stages.push_back(stage);
            sent.clear();
        };
        capture();
        adapter.available = true;
        session.viewport_changed(); capture();
        session.receive({{"type", "motion_start"}, {"gesture_id", 7}});
        session.receive(query(1, {{"gesture_id", 7}, {"values", {"camera.pose"}}})); scheduler.drain();
        session.viewport_changed(); capture();
        adapter.available = false;
        session.check_context(); capture();
        session.connection_changed(); capture();
        check(stages == fixture.at("reports").at(reports ? "declared" : "auto"), "viewport reporter lifecycle");
    }
}

void extensions() {
    const CameraPivot legacy{7, {1,2,3}};
    check(!legacy.anchor && message_value(legacy)["point"] == Value::array({1,2,3}), "legacy CameraPivot initialization changed");
    FeedbackAdapter adapter;
    const Value bounds = {{"coordinate_space", "client-relative"}, {"rect", {{"x", 4}, {"y", 20}, {"width", 800}, {"height", 600}}}};
    adapter.viewport = {{"bounds", bounds}};
    PumpScheduler scheduler;
    NavigationOptions options; options.scheduler = &scheduler;
    options.observation = [&](const NavigationContext &) { return std::optional<Pose>{adapter.pose}; };
    std::vector<Value> sent;
    NavigationSession session(adapter, [&](const Value &m) { sent.push_back(m); return true; }, nullptr, options);
    auto updates = [&] { std::vector<Value> values; for (const auto &m : sent) if (m["type"] == "viewport.bounds") values.push_back(m); return values; };
    scheduler.drain();
    check(updates().size() == 1 && !updates().back().contains("gesture_id"), "initial viewport unscoped");
    session.receive({{"type", "motion_start"}, {"gesture_id", 7}});
    session.viewport_changed(); session.viewport_changed(); scheduler.drain();
    auto desired = adapter.pose; desired.t.x = 11;
    session.receive(output("camera.pose", desired, 7, 1)); scheduler.drain();
    check(adapter.writes == 0, "viewport capture authorized a write");
    session.receive(query(1, {{"gesture_id", 7}, {"values", {"camera.pose"}}})); scheduler.drain();
    session.viewport_changed(); session.viewport_changed(); scheduler.drain();
    check(updates().size() == 3 && updates().back()["gesture_id"] == 7, "bound resize coalesces and retains gesture");
    adapter.viewport = nullptr;
    session.viewport_changed(); scheduler.drain();
    check(updates().back()["bounds"].is_null(), "unavailable viewport did not clear");
    for (const auto &anchor : Value::array({Value::array({1,2,3}), Value::array({4,5,6}), nullptr})) {
        session.receive({{"type", "camera.pivot"}, {"gesture_id", 7}, {"point", {0,0,0}}, {"anchor", anchor}}); scheduler.drain();
    }
    check(adapter.feedback.size() == 3 && adapter.feedback[0].at(1).point.x == 1 && adapter.feedback[1].at(1).point.x == 4 && adapter.feedback[2].size() == 1, "anchor-only changes dropped");
    adapter.fail_feedback = true;
    session.receive({{"type", "camera.pivot"}, {"gesture_id", 7}, {"point", {1,0,0}}}); scheduler.drain();
    check(session.active() && adapter.legacy_calls == 0, "render failure cancels or invokes legacy fallback");
    adapter.fail_feedback = false;
    adapter.viewport = {{"bounds", bounds}};
    bool changed = false;
    adapter.during_resolve = [&] { if (!changed) { changed = true; session.viewport_changed(); } };
    session.receive(query(9, {{"gesture_id", 7}, {"values", {"viewport.bounds"}}, {"first", {"viewport.bounds"}}})); scheduler.drain();
    for (const auto &m : sent) if (m.value("id", 0) == 9)
        check(m["result"]["values"].empty() && m["result"]["first"].is_null(), "superseded viewport query retained");
    session.receive({{"type", "motion_end"}, {"gesture_id", 7}}); scheduler.drain();
    check(adapter.feedback.back().empty() && adapter.cleared.empty(), "feedback clear used legacy callback");
    session.close(); scheduler.drain();
}
int main() try {
    viewport_lifecycle();
    extensions();
    marker_lifecycle();
    Adapter camera, object; object.object = true; object.pose.fov = 0;
    bool rejected_scheduler = false;
    try { NavigationSession invalid(camera, [](const Value &) { return true; }); }
    catch (const std::invalid_argument &) { rejected_scheduler = true; }
    check(rejected_scheduler, "session accepted a missing scheduler");
    PumpScheduler scheduler;
    NavigationOptions options;
    options.scheduler = &scheduler;
    options.object_adapter = &object;
    std::vector<NavigationEvent> events;
    options.on_event = [&](const NavigationEvent &event) { events.push_back(event); };
    options.observation = [&](const NavigationContext &c) -> std::optional<Pose> {
        check(camera.is_current(c), "observation used stale context"); return camera.pose;
    };
    std::vector<Value> sent;
    NavigationSession session(camera, [&](const Value &m) { sent.push_back(m); return true; }, nullptr, options);
    session.receive({{"type", "motion_start"}, {"gesture_id", 1}});
    scheduler.drain();
    camera.captures = camera.queries = 0; camera.facts.clear(); // Initial viewport capability capture.
    session.receive(query(1, {{"gesture_id", 1}, {"values", {"camera.pose", "object.pose", "unavailable"}},
                              {"first", {"unavailable", "answer", "never"}}}));
    scheduler.drain();
    check(camera.captures == 1 && object.captures == 1 && camera.queries == 1 && object.queries == 1,
          "query did not capture independently once per adapter");
    check(camera.observations == 1 && object.observations == 0, "optional observation contract");
    check(camera.facts == std::vector<std::string>({"camera.pose", "unavailable", "answer"}), "fact memoization/laziness");
    check(sent.back()["result"]["first"]["value"] == 42, "first result missing");
    session.receive(query(2, {{"gesture_id", 1}, {"values", {"camera.pose"}}}));
    scheduler.drain();
    check(camera.captures == 1 && camera.queries == 2, "scoped query recaptured bound viewport");
    auto desired = camera.pose; desired.t.x = 2;
    session.receive(output("camera.pose", desired, 1, 1));
    scheduler.drain();
    auto desired_object = object.pose; desired_object.t.x = 4;
    session.receive(output("object.pose", desired_object, 1, 1));
    scheduler.drain();
    check(camera.writes == 1 && object.writes == 1, "independent adapter writes missing");
    check(camera.last_gesture == 1 && camera.last_sequence == 1 && object.last_gesture == 1,
          "adapter lost pose message metadata");
    int contextual_events = 0;
    for (const auto &event : events) {
        if (event.event == "query_context" || event.event == "camera_write" || event.event == "object_write") {
            check(std::any_cast<const Context &>(event.context).operation == 1, "observer lost native context");
            ++contextual_events;
        }
    }
    check(contextual_events >= 4, "contextual observer events missing");
    ++object.current.operation;
    session.check_context(); scheduler.drain();
    check(!session.active(), "object context change did not cancel shared gesture");
    check(camera.cleared.back() == 1 && object.cleared.back() == 1, "cleanup lost original contexts");
    session.receive(output("camera.pose", desired, 1, 2));
    scheduler.drain();
    check(camera.writes == 1, "retired output wrote to host");

    // Unscoped queries validate their capture too, without binding a gesture.
    camera.during_resolve = [&] { ++camera.current.operation; };
    session.receive(query(3, {{"values", {"camera.pose"}}}));
    scheduler.drain();
    check(sent.back().contains("error"), "unscoped stale capture returned a result");
    camera.during_resolve = {};
    session.receive(query(4, {{"values", {"broken", "camera.pose"}}}));
    scheduler.drain();
    check(sent.back()["result"]["values"].contains("camera.pose") &&
          !sent.back()["result"]["values"].contains("broken"), "one failed fact discarded other facts");

    session.receive({{"type", "motion_start"}, {"gesture_id", 2}});
    scheduler.drain();
    session.receive(query(5, {{"gesture_id", 2}, {"values", {"camera.pose"}}}));
    scheduler.drain();
    camera.during_write = [&] { ++camera.current.operation; session.check_context(); };
    desired.t.x = 3;
    session.receive(output("camera.pose", desired, 2, 2));
    scheduler.drain();
    check(!session.active() && sent.back()["type"] == "motion_cancel", "reentrant write kept retired context active");
    camera.during_write = {};

    Adapter only;
    NavigationOptions camera_options; camera_options.scheduler = &scheduler;
    NavigationSession camera_only(only, [&](const Value &m) { sent.push_back(m); return true; }, nullptr, camera_options);
    camera_only.receive({{"type", "motion_start"}, {"gesture_id", 7}});
    scheduler.drain();
    camera_only.receive(query(6, {{"gesture_id", 7}, {"values", {"camera.pose", "object.pose"}}}));
    scheduler.drain();
    check(!sent.back()["result"]["values"].contains("object.pose"), "missing object adapter supplied a pose");
    camera_only.receive(output("object.pose", object.pose, 7, 1));
    scheduler.drain();
    check(!camera_only.active() && sent.back()["reason"] == "object_navigation_unsupported", "unsupported object output not cancelled");
    Adapter retiring;
    NavigationSession closing(retiring, [&](const Value &m) { sent.push_back(m); return true; }, nullptr, camera_options);
    closing.receive({{"type", "motion_start"}, {"gesture_id", 8}});
    scheduler.drain();
    retiring.during_resolve = [&] { closing.close(); };
    const auto before_close = sent.size();
    closing.receive(query(8, {{"gesture_id", 8}, {"values", {"camera.pose"}}}));
    scheduler.drain();
    check(!closing.active() && sent.size() == before_close, "reentrant close emitted retired query or cancellation");
    std::cout << "Captured context, independent adapters, query snapshots and stale work passed\n";
} catch (const std::exception &e) { std::cerr << e.what() << '\n'; return 1; }
