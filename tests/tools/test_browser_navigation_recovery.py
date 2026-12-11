"""Bounded recovery for a new browser tab's navigation timeout.

Pure unittest cases intentionally run without the full Hermes/provider test
environment; browser-harness itself is not contacted.
"""
import unittest
from types import SimpleNamespace
from tools.browser_use_shot import make_navigation_recovering_new_tab, install, ACTIVATE_NEVER


class NavigationRecoveryTests(unittest.TestCase):
    def test_page_navigate_timeout_retries_once_using_direct_target(self):
        calls = []
        def old(url):
            calls.append(("old", url))
            raise TimeoutError("Page.navigate timed out after 5s waiting for the daemon")
        def cdp(method, **kwargs):
            calls.append((method, kwargs))
            return {"targetId": "new-retry-target"}
        def switch_tab(tid):
            calls.append(("switch_tab", tid))

        wrapped = make_navigation_recovering_new_tab(old, cdp, switch_tab)
        self.assertEqual(wrapped("https://muse.ai/"), "new-retry-target")
        self.assertEqual(calls, [
            ("old", "https://muse.ai/"),
            ("Target.createTarget", {"url": "https://muse.ai/", "background": True}),
            ("switch_tab", "new-retry-target"),
        ])

    def test_successful_navigation_is_unchanged(self):
        calls = []
        def old(url):
            calls.append(("old", url))
            return "old-target"
        def cdp(*args, **kwargs):
            self.fail("should not call CDP when original navigation succeeds")
        wrapped = make_navigation_recovering_new_tab(old, cdp, lambda _: None)
        self.assertEqual(wrapped("https://suno.com/create"), "old-target")
        self.assertEqual(calls, [("old", "https://suno.com/create")])

    def test_other_timeouts_and_non_http_urls_do_not_retry(self):
        calls = []
        def old(url):
            raise TimeoutError("Page.navigate timed out after 5s waiting for the daemon")
        def cdp(*args, **kwargs):
            calls.append(args)
            raise AssertionError("must not create target")
        wrapped = make_navigation_recovering_new_tab(old, cdp, lambda _: None)
        for url in ("about:blank", "file:///tmp/a.html", "javascript:alert(1)"):
            with self.assertRaises(TimeoutError):
                wrapped(url)
        def wrong_step(url):
            raise TimeoutError("Runtime.evaluate timed out after 5s")
        wrapped = make_navigation_recovering_new_tab(wrong_step, cdp, lambda _: None)
        with self.assertRaises(TimeoutError):
            wrapped("https://muse.ai/")
        self.assertEqual(calls, [])

    def test_retry_attach_failure_closes_only_its_own_target(self):
        calls = []
        def old(url):
            raise TimeoutError("Page.navigate timed out after 5s waiting for the daemon")
        def cdp(method, **kwargs):
            calls.append((method, kwargs))
            if method == "Target.createTarget":
                return {"targetId": "recover-only"}
            return {"success": True}
        def switch_tab(tid):
            raise RuntimeError("failed to attach")
        wrapped = make_navigation_recovering_new_tab(old, cdp, switch_tab)
        with self.assertRaisesRegex(RuntimeError, "failed to attach"):
            wrapped("https://muse.ai/")
        self.assertEqual(calls, [
            ("Target.createTarget", {"url": "https://muse.ai/", "background": True}),
            ("Target.closeTarget", {"targetId": "recover-only"}),
        ])

    def test_retry_can_fail_without_looping(self):
        calls = []
        def old(url):
            calls.append("old")
            raise TimeoutError("Page.navigate timed out after 5s")
        def cdp(method, **kwargs):
            calls.append(method)
            raise TimeoutError("Target.createTarget timed out after 5s")
        wrapped = make_navigation_recovering_new_tab(old, cdp, lambda _: None)
        with self.assertRaises(TimeoutError):
            wrapped("https://suno.com/create")
        self.assertEqual(calls, ["old", "Target.createTarget"])

    def test_install_recovery_on_local_browser_without_forced_activation(self):
        calls = []
        def old(url):
            raise TimeoutError("Page.navigate timed out after 5s")
        old.__module__ = "browser_harness.helpers"
        def cdp(method, **kwargs):
            calls.append((method, kwargs))
            return {"targetId": "retry-id"}
        def switch_tab(tid):
            calls.append(("switch_tab", tid))
        helpers = SimpleNamespace(
            new_tab=old, cdp=cdp, current_tab=lambda: {},
            switch_tab=switch_tab, capture_screenshot=lambda *a, **k: ""
        )
        install(helpers, activate=ACTIVATE_NEVER)
        self.assertEqual(helpers.new_tab("https://suno.com/create"), "retry-id")
        self.assertNotIn("Target.activateTarget", [i[0] for i in calls])


if __name__ == "__main__":
    unittest.main()
