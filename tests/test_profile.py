import hashlib, unittest
from lexvera.ingest import parse_profile

class ProfileTests(unittest.TestCase):
    def test_wrapped_and_schedule_reference(self):
        lines=["1. First heading", "continued.—First body", "Third Schedule, shall apply.", "2. Second heading.—Body.", "FIRST SCHEDULE", "Excluded"]
        def anchor(i, **kw):
            return {"page":1,"line":i,"line_sha256":hashlib.sha256(lines[i].encode()).hexdigest(),**kw}
        prof={"anchors":[anchor(0,number="1",heading="First heading continued"),anchor(3,number="2",heading="Second heading")],"end":anchor(4)}
        r=parse_profile(["\n".join(lines)],prof)
        self.assertEqual([s["number"] for s in r],["1","2"])
        self.assertIn("Third Schedule, shall apply.",r[0]["body"])
        self.assertNotIn("FIRST SCHEDULE",r[1]["body"])
        with self.assertRaises(ValueError):
            parse_profile(["\n".join(["Changed",*lines[1:]])],prof)
