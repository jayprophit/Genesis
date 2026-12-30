"""Local event isolation, explicit callback receipts and runtime interruption."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from genesis_model.platform_services import EventBus, ServiceError
from genesis_model.runtime import GenesisRuntime, RuntimeIntegrationError


class LocalEventBusTests(unittest.TestCase):
    def test_subscribers_and_public_views_cannot_modify_recorded_event(self):
        bus=EventBus()
        seen=[]
        bus.subscribe("fixture",lambda e:e["payload"]["nested"].append(2))
        bus.subscribe("fixture",seen.append)
        caller={"nested":[1]}
        result=bus.publish("fixture",caller,"local")
        self.assertEqual(caller,{"nested":[1]})
        self.assertEqual(seen[0]["payload"],caller)
        result["payload"]["nested"].append(3)
        bus.events[0]["payload"]["nested"].append(4)
        bus.subscribers["fixture"].clear()
        self.assertEqual(bus.events[0]["payload"],caller)
        self.assertEqual(bus.publish("fixture",caller,"local")["delivery"]["returned"],2)

    def test_handler_failure_is_explicit_and_does_not_hide_later_callback(self):
        bus=EventBus()
        seen=[]
        def fail(_):raise OSError("private fixture")
        bus.subscribe("fixture",fail)
        bus.subscribe("fixture",seen.append)
        r=bus.publish("fixture",{},"local")
        self.assertEqual(len(seen),1)
        self.assertEqual(r["delivery"],{"status":"partial_failure","attempted":2,"returned":1,
                                        "failed":[{"handler_index":0,"error_type":"OSError"}],
                                        "side_effects_verified":False})
        self.assertEqual(bus.events[0],r)
        for payload in ([],False,{"bad":float("nan")},{1:"bad"}):
            with self.assertRaises(ServiceError):
                bus.publish("fixture",payload,"local")
        self.assertEqual(len(bus.events),1)

    def test_concurrent_sequences_are_unique_and_no_subscribers_is_explicit(self):
        bus=EventBus()
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows=list(pool.map(lambda i:bus.publish("fixture",{"i":i},"local"),range(32)))
        self.assertEqual(sorted(r["seq"] for r in rows),list(range(1,33)))
        self.assertTrue(all(r["delivery"]["status"]=="no_subscribers" for r in rows))

    def test_actual_runtime_does_not_complete_after_subscriber_failure(self):
        with tempfile.TemporaryDirectory() as td:
            rt=GenesisRuntime(td)
            seen=[]
            def fail(_):raise OSError("fixture")
            rt.event_bus.subscribe("runtime.cycle",fail)
            rt.event_bus.subscribe("runtime.cycle",seen.append)
            try:
                with self.assertRaisesRegex(RuntimeIntegrationError,"subscriber failure"):
                    rt.run_cycle("benign local event fixture")
                self.assertEqual(len(seen),1)
                self.assertEqual(rt.event_bus.events[0]["delivery"]["status"],"partial_failure")
                self.assertEqual(rt.hive.tasks.tasks["cycle-1"].status,"interrupted")
                with self.assertRaisesRegex(RuntimeIntegrationError,"reconciliation required"):
                    rt.run_cycle("must not run")
            finally:
                rt.close()
