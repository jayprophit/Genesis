import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_model.platform_services import PlatformServices, ServiceError


class PlatformServiceTests(unittest.TestCase):
    def setUp(self):
        self.ps = PlatformServices()
        self.ps.payments.open_account("buyer", 1000)
        self.ps.payments.open_account("seller", 0)
        self.ps.ps_permissions = self.ps.permissions

    def test_permissions_rbac_and_owner(self):
        p = self.ps.permissions
        p.define_role("editor", ["docs.edit", "docs.read"])
        p.assign("u1", "editor")
        self.assertTrue(p.allowed("u1", "docs.edit"))
        self.assertFalse(p.allowed("u1", "payments.refund"))
        with self.assertRaises(ServiceError):
            p.require("u1", "payments.refund")
        p.grant("u1", "payments.refund")
        p.require("u1", "payments.refund")
        p.revoke("u1", "payments.refund")
        self.assertFalse(p.allowed("u1", "payments.refund"))

    def test_storage_tenant_isolation_and_export(self):
        s = self.ps.storage
        h = s.put("t1", "a.txt", b"hello")
        self.assertEqual(len(h), 64)
        self.assertEqual(s.get("t1", "a.txt"), b"hello")
        with self.assertRaises(ServiceError):
            s.get("t2", "a.txt")
        self.assertEqual(s.export_tenant("t1"), {"a.txt": h})
        s.delete("t1", "a.txt")
        with self.assertRaises(ServiceError):
            s.get("t1", "a.txt")

    def test_events_search_and_notifications(self):
        got = []
        self.ps.events.subscribe("orders", got.append)
        self.ps.events.publish("orders", {"id": "o1"}, "market")
        self.assertEqual(len(got), 1)
        self.ps.search.index("d1", "Python course", "learn python and data", ["education", "code"])
        self.ps.search.index("d2", "Guitar lessons", "music theory", ["music"])
        self.assertEqual(self.ps.search.search("python"), ["d1"])
        self.assertEqual(self.ps.search.search("", tag="music"), ["d2"])
        self.assertFalse(self.ps.notifications.send("u1", "email", "hi"))
        self.ps.notifications.set_consent("u1", "email", True)
        self.assertTrue(self.ps.notifications.send("u1", "email", "hi"))
        self.assertEqual(len(self.ps.notifications.queue), 1)

    def test_scheduling_conflict_and_booking(self):
        b = self.ps.scheduling.book("room-1", 100, 200, "u1")
        self.assertEqual(b["id"], "bk-1")
        with self.assertRaises(ServiceError):
            self.ps.scheduling.book("room-1", 150, 250, "u2")
        self.assertEqual(self.ps.scheduling.book("room-1", 200, 300, "u2")["id"], "bk-2")
        with self.assertRaises(ServiceError):
            self.ps.scheduling.book("room-2", 10, 10, "u1")

    def test_marketplace_checkout_practice_ledger_idempotent(self):
        m = self.ps.marketplace
        m.add_listing("l1", "seller", "Book", 100, 3)
        m.add_to_cart("buyer", "l1", 2)
        order = m.checkout("buyer", idempotency_key="k1")
        self.assertEqual(order["total"], 200)
        self.assertEqual(self.ps.payments.balance("buyer"), 800)
        self.assertEqual(self.ps.payments.balance("seller"), 200)
        self.assertEqual(m.listings["l1"]["stock"], 1)
        # second cart checkout with same idempotency key does not double charge
        m.add_to_cart("buyer", "l1", 1)
        order2 = m.checkout("buyer", idempotency_key="k1")
        self.assertEqual(order2["total"], 100)
        # idempotency is per listing key k1:l1, so 100 transfer reuses first 200 transfer -> ledger idempotency behavior
        self.assertEqual(self.ps.payments.balance("seller"), 200)

    def test_insufficient_funds_and_invalid_cart(self):
        m = self.ps.marketplace
        m.add_listing("l1", "seller", "Expensive", 5000, 1)
        m.add_to_cart("buyer", "l1", 1)
        with self.assertRaises(ServiceError):
            m.checkout("buyer")
        self.assertEqual(m.listings["l1"]["stock"], 1)
        self.assertEqual(self.ps.payments.balance("buyer"), 1000)
        with self.assertRaises(ServiceError):
            self.ps.payments.transfer("buyer", "seller", 0)

    def test_platform_describe(self):
        d = self.ps.describe()
        self.assertFalse(d["real_money_enabled"])
        self.assertFalse(d["network_enabled"])
        self.assertEqual(len(d["services"]), 8)


if __name__ == "__main__":
    unittest.main()
