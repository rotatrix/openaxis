#pragma once
#include <functional>
namespace openaxis {
// Implement using the host event loop. Both methods must be thread-safe and
// enqueue callbacks, never invoke them inline. Deadlines are absolute monotonic
// seconds, on the same clock as the caller (diagnostic_time by default).
// The scheduler must outlive every client/session using it. Queued callbacks
// become inert when those objects stop/close; no host timer cancellation is required.
// Service callbacks while the application is inactive or in a native modal
// dialog: transport heartbeats, timeouts and retries use this scheduler too.
// An idle-only queue may stall in native modal loops. Use a host-native wakeup
// or timer that continues there, dispatching on the same serialized host thread.
// Disable navigation separately from connection servicing. After a delayed
// callback, run it once (not once per missed interval); deadlines may be late,
// but must not run early. No scheduler can service a fully blocked host thread.
struct Scheduler {
    using Callback = std::function<void()>;
    virtual ~Scheduler() = default;
    virtual void post(Callback) = 0;
    virtual void post_at(double deadline, Callback) = 0;
};
} // namespace openaxis
