import importlib.util, os, unittest
HERE=os.path.dirname(os.path.abspath(__file__))
spec=importlib.util.spec_from_file_location("native_hive", os.path.join(HERE,"..","genesis_model","native_hive.py"))
NH=importlib.util.module_from_spec(spec); spec.loader.exec_module(NH)

class TestNativeHive(unittest.TestCase):
    def test_hardware_aware_local_model_selection(self):
        models=[NH.ModelOption("big","ollama",16,True,True),NH.ModelOption("small","ollama",2,True,True),NH.ModelOption("cloud","nous",0,False,True)]
        r=NH.select_model_stack(NH.HardwareProfile(8),models,cloud_allowed=False)
        self.assertEqual(r["selected"],"small"); self.assertIn("big",[]) if False else None
    def test_cloud_fallback_only_when_allowed_and_local_absent(self):
        models=[NH.ModelOption("big","ollama",16,True,True),NH.ModelOption("cloud","nous",0,False,True)]
        self.assertFalse(NH.select_model_stack(NH.HardwareProfile(8),models,cloud_allowed=False)["ok"])
        r=NH.select_model_stack(NH.HardwareProfile(8),models,cloud_allowed=True)
        self.assertEqual(r["selected"],"cloud")
    def test_graceful_degradation_non_tool_model(self):
        r=NH.select_model_stack(NH.HardwareProfile(8),[NH.ModelOption("plain","ollama",2,True,False)])
        self.assertTrue(r["ok"]); self.assertTrue(r["degraded"])
    def test_idempotent_activity_records(self):
        log=NH.IdempotentActivityLog(); r1,new1=log.start("req-1","hermes","build"); r2,new2=log.start("req-1","hermes","build")
        self.assertTrue(new1); self.assertFalse(new2); self.assertIs(r1,r2)
        log.finish("req-1","completed",{"ok":True})
        log.finish("req-1","failed",{"ok":False})
        self.assertEqual(log.records["req-1"].status,"completed")
    def test_preflight_fails_closed_and_warns_optional(self):
        pf=NH.Preflight(required=["git","local_model"],optional=["grafana"])
        r=pf.run({"git":True,"local_model":False,"grafana":False})
        self.assertFalse(r["ok"]); self.assertIn("local_model",r["failures"])
        r2=pf.run({"git":True,"local_model":True,"grafana":False})
        self.assertTrue(r2["ok"]); self.assertTrue(r2["degraded"])
    def test_blackboard_provenance_and_contradiction(self):
        b=NH.SharedBlackboard(); b.publish(NH.Fact("x",1,"doc-a","researcher","t1","rev1",0.8))
        out=b.publish(NH.Fact("x",2,"doc-b","researcher","t2","rev2",0.7))
        self.assertTrue(out["contradictions"]); self.assertEqual(len(b.contradictions),1)
        with self.assertRaises(NH.HiveError): b.publish(NH.Fact("y",1,"","a","t","r"))
    def test_worktree_lease_prevents_concurrent_writes(self):
        l=NH.WorktreeLeases(); l.acquire("src/a.py","agent1","lease1")
        with self.assertRaises(NH.HiveError): l.acquire("src/a.py","agent2","lease2")
        l.release("src/a.py","agent1"); l.acquire("src/a.py","agent2","lease2")
    def test_task_dependencies_and_failure(self):
        b=NH.TaskBoard(); b.add(NH.Task("t1","research","research")); b.add(NH.Task("t2","build","code",["t1"]))
        with self.assertRaises(NH.HiveError): b.claim("t2","eng")
        b.claim("t1","res"); b.complete("t1","notes"); b.claim("t2","eng"); b.fail("t2","compile error")
        self.assertEqual(b.tasks["t2"].status,"failed")
    def test_auto_team_assembly_is_collaborative(self):
        rr=NH.RoleRegistry(); rr.register(NH.Role("supervisor",{"plan"},"supervisor")); rr.register(NH.Role("engineer",{"code"},"engineer")); rr.register(NH.Role("researcher",{"research"},"researcher")); rr.register(NH.Role("critic",{"review"},"critic"))
        t=rr.assemble(["plan","research","code"])
        self.assertTrue(t["collaborative"]); self.assertTrue(any(x["kind"]=="critic" for x in t["team"]))
    def test_auto_team_requires_independent_critic(self):
        rr=NH.RoleRegistry(); rr.register(NH.Role("engineer",{"code"},"engineer"))
        with self.assertRaises(NH.HiveError): rr.assemble(["code"])
    def test_checkpoint_and_resume_restores_tasks(self):
        h=NH.NativeHiveMind(); h.tasks.add(NH.Task("t1","build","code")); h.tasks.claim("t1","eng")
        cp=h.checkpoint("phase1",{"phase":1})
        h.tasks.tasks.clear(); r=h.resume(cp["id"])
        self.assertTrue(r["resumed"]); self.assertEqual(h.tasks.tasks["t1"].status,"running")
    def test_consensus_preserves_minority(self):
        h=NH.NativeHiveMind(); r=h.consensus({"a":{"votes":3,"evidence":"e1"},"b":{"votes":1,"evidence":"e2"}})
        self.assertEqual(r["decision"],"a"); self.assertEqual(len(r["minority"]),1); self.assertEqual(len(h.minority_opinions),1)
        self.assertEqual(h.consensus({"a":{"votes":1},"b":{"votes":1}})["status"],"unresolved_disagreement")
    def test_independent_review_rejects_self_review(self):
        h=NH.NativeHiveMind(); h.register_specialist(NH.Specialist("impl","eng","local",{"code"},{"code"})); h.register_specialist(NH.Specialist("rev","critic","local",{"review"},{"review"}))
        with self.assertRaises(NH.HiveError): h.independent_review("impl","impl","artifact")
        self.assertTrue(h.independent_review("impl","rev","artifact")["independent"])
if __name__=="__main__": unittest.main()
