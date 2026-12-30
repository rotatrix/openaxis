#pragma once
#include <openaxis/logging.hpp>
#include <cstdio>
#include <exception>
#include <string>

namespace openaxis::detail {
// Call only while handling an exception. Diagnostics must not invoke the failed
// callback again or replace its failure with a logging failure.
inline void report_callback_failure(const char *where) noexcept {
    static thread_local bool reporting = false;
    if (reporting) {
        std::fputs("OpenAxis callback failed recursively during diagnostic reporting\n", stderr);
        return;
    }
    reporting = true;
    struct Reset { bool &flag; ~Reset() { flag = false; } } reset{reporting};
    try {
        std::string message = std::string("OpenAxis callback failed [") + where + "]: ";
        try { throw; }
        catch (const std::exception &e) { message += e.what(); }
        catch (...) { message += "non-standard exception"; }
        DiagnosticLog::emit("error", message);
    } catch (...) {
        std::fputs("OpenAxis callback failed; diagnostic reporting also failed\n", stderr);
    }
}
// This is a host callback boundary, not a blanket SDK exception handler.
template<class F> void invoke_callback(const char *where, F callback) {
    try { callback(); }
    catch (...) { report_callback_failure(where); }
}
} // namespace openaxis::detail
