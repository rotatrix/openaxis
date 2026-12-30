import contextlib
import io
import logging
import unittest
from openaxis.client import CallbackHandler
from openaxis._navigation_session import NavigationSession
from openaxis.async_navigation_session import AsyncNavigationSession


class CallbackBoundaryTests(unittest.TestCase):
    def test_sync_and_async_observers_report_each_failure(self):
        class Diagnostics:
            def observe(self, *args, **kwargs):
                raise ValueError("collector bug")
        def observer(*args, **kwargs):
            raise ValueError("observer bug")
        for implementation in (NavigationSession, AsyncNavigationSession):
            session = object.__new__(implementation)
            session.diagnostics, session._observer = Diagnostics(), observer
            with self.assertLogs("openaxis", level="ERROR") as logs:
                session._notify("test")
            self.assertTrue(any("collector bug" in entry for entry in logs.output))
            self.assertTrue(any("observer bug" in entry for entry in logs.output))

    def test_bad_log_callback_does_not_block_other_handlers(self):
        records = []
        def broken(message):
            raise ValueError("log callback bug")
        logger = logging.Logger("isolated-boundary-test")
        logger.addHandler(CallbackHandler(broken))
        logger.addHandler(CallbackHandler(records.append))
        output = io.StringIO()
        with contextlib.redirect_stderr(output):
            logger.error("original event")
        self.assertEqual(records, ["original event"])
        self.assertIn("log callback bug", output.getvalue())

    def test_redraw_callback_failure_is_visible(self):
        from openaxis.navigation_diagnostics import NavigationDiagnostics
        diagnostics = NavigationDiagnostics(enabled=True)
        def broken():
            raise ValueError("redraw bug")
        diagnostics.on_changed = broken
        with self.assertLogs("openaxis", level="ERROR") as logs:
            diagnostics.clear()
        self.assertTrue(any("redraw bug" in entry for entry in logs.output))
