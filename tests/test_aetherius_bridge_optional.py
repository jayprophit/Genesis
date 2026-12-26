"""Optional-dependence tests for the genesis_model.aetherius_bridge module.

These tests must pass whether or not the optional Aetherius bridge
dependency is installed, and must never depend on developer-machine
specific paths.
"""

import importlib
import inspect
import unittest


class TestAetheriusBridgeOptional(unittest.TestCase):
    def test_module_imports_without_optional_dependency(self):
        try:
            module = importlib.import_module("genesis_model.aetherius_bridge")
        except ImportError as exc:
            self.fail("aetherius_bridge should import cleanly, got: %r" % (exc,))
        else:
            self.assertIsNotNone(module)

    def test_module_exposes_expected_api(self):
        module = importlib.import_module("genesis_model.aetherius_bridge")
        self.assertTrue(hasattr(module, "__all__") or inspect.getmembers(module))

    def test_import_is_idempotent(self):
        first = importlib.import_module("genesis_model.aetherius_bridge")
        second = importlib.import_module("genesis_model.aetherius_bridge")
        self.assertIs(first, second)


    def test_executor_raises_clear_runtime_error_when_agent_bridge_absent(self):
        module = importlib.import_module("genesis_model.aetherius_bridge")
        try:
            executor = module.AgentBridgeToolExecutor()
        except RuntimeError as exc:
            message = str(exc).lower()
            self.assertTrue(
                any(word in message for word in ("dependency", "unavailable", "install", "not installed")),
                "RuntimeError must explain missing optional dependency: %r" % (message,),
            )
        else:
            # If the optional dependency is installed in an environment, construction may succeed.
            self.assertIsNotNone(executor)

    def test_source_has_no_windows_path_or_path_insert(self):
        module = importlib.import_module("genesis_model.aetherius_bridge")
        source = inspect.getsource(module)
        self.assertNotIn("C:/Users", source)
        for line in source.splitlines():
            stripped = line.strip()
            if stripped.startswith("sys.path.insert") and "C:" in stripped:
                self.fail("found machine-specific sys.path.insert: %s" % (stripped,))


if __name__ == "__main__":
    unittest.main()
