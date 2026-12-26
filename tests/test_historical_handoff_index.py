import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("handoff_index",root/"scripts/index_historical_handoffs.py")
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class HandoffIndexTest(unittest.TestCase):
    def test_exact_index(self):
        index=mod.build(root)
        self.assertEqual(index,json.loads((root/mod.INDEX).read_text()))
        self.assertEqual([len(x["sections"]) for x in index["sources"]],[102,43])
        self.assertEqual(sum(x["bytes"] for x in index["sources"]),150444)

    def test_no_false_acceptance(self):
        for source in mod.build(root)["sources"]:
            last=source["preamble_end_line"]
            for section in source["sections"]:
                self.assertEqual(section["start_line"],last+1)
                self.assertFalse(section["independent_verified"])
                self.assertEqual(section["implementation_status"],"not_assessed")
                self.assertIn(section["proposed_owner"],mod.PROJECTS)
                last=section["end_line"]

    def test_tamper_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            for _,path,*_ in mod.SOURCES:
                p=dest/path
                p.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(root/path,p)
            p=dest/mod.SOURCES[0][1]
            p.write_bytes(p.read_bytes()+b"x")
            with self.assertRaisesRegex(ValueError,"integrity failure"):
                mod.build(dest)

if __name__=="__main__":
    unittest.main()
