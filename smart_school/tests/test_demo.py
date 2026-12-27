from odoo.addons.smart_school_operations.qa.scenario import SchoolScenario
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from ..demo_dashboard import demo_days, sample_roll


@tagged("post_install", "-at_install")
class TestDemoDashboard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.s = SchoolScenario(cls.env)
        cls.model = cls.env["school.dashboard"].with_user(cls.s.manager)

    def test_preview_never_writes_to_school(self):
        models = ["school.year", "school.student", "school.enrollment", "school.register",
                  "school.event", "school.billing.run", "account.move", "account.payment", "res.users"]
        def counts():
            return {m: self.env[m].search_count([]) for m in models}
        before = counts()
        for user in (self.s.manager, self.s.principal):
            data = self.model.with_user(user).get_demo_dashboard()
            self.assertTrue(data["demo"])
            self.assertFalse(data["company"])
            self.assertFalse(data["can_admit"])
            self.assertEqual((data["students"], data["occupied"]), (32, 1))
            self.assertEqual(data["daily"], [30, 2, 0, 93.75])
            self.assertEqual(data["blocks"]["totals"]["rows"], [["INR", 315000, 206000, 0, 109000, 0]])
            self.assertEqual(data["payments"]["INR"]["count"], 6)
            self.assertEqual(len(data["trend"]), 14)
            self.assertEqual(len(data["upcoming"]), 4)
            self.assertFalse(any("url" in row for row in data["payments"]["INR"]["rows"]))
        self.assertEqual(counts(), before)
        self.assertNotIn("demo", self.model.get_dashboard())

    def test_prior_year_and_family(self):
        data = self.model.get_demo_dashboard(2025, detail="family")
        self.assertEqual((data["students"], data["occupied"]), (602, 16))
        self.assertEqual(data["daily"], [567, 35, 0, 94.2])
        self.assertEqual(data["blocks"]["totals"]["rows"], [["INR", 15302000, 9727000, 0, 5575000, 0]])
        self.assertEqual(data["payments"]["INR"]["count"], 331)
        self.assertEqual(data["table"]["rows"][0], ["Aarav Patel", "Grade 7 · A", 30000, 20000, 10000, 92, 440])
        current = self.model.get_demo_dashboard(2026, detail="family")
        self.assertEqual(current["table"]["rows"][0][1], "Grade 8 · B")

    def test_drilldown_matches_source(self):
        for year in (2025, 2026):
            samples = list(sample_roll(year))
            self.assertEqual(len({p["number"] for p in samples}), len(samples))
            days = demo_days(year)
            self.assertTrue(all(len(p["attendance"]) == len(days) for p in samples))
            data = self.model.get_demo_dashboard(year)
            for detail in ("students", "teachers", "day", "applications", "results", "fees", "payments",
                           "classes", "buses", "rides", "exams", "events", "monthly", "timetable"):
                rows = self.model.get_demo_dashboard(year, detail=detail)["table"]["rows"]
                self.assertTrue(rows)
                if detail == "payments":
                    self.assertEqual(sum(row[3] for row in rows), data["blocks"]["totals"]["rows"][0][2])
                if detail == "students":
                    self.assertEqual(len(rows), len(samples))
            for key, label in data["sections"]:
                selected = self.model.get_demo_dashboard(year, key, days[0], "day")
                rows = selected["table"]["rows"]
                self.assertTrue(all(row[1] == label for row in rows))
                self.assertEqual(len(rows), selected["students"])
                self.assertEqual(len(selected["trend"]), 1)

    def test_scope_and_invalid_inputs(self):
        for user in (self.s.teacher, self.s.billing, self.env.ref("base.public_user")):
            with self.assertRaises(AccessError):
                self.model.with_user(user).get_demo_dashboard()
        for values in (dict(year_id=2027), dict(section_id=1), dict(section_id=-1), dict(day="2025-12-20"),
                       dict(day="foo"), dict(detail="not_a_report"), dict(detail=[])):
            with self.assertRaises(ValidationError):
                self.model.get_demo_dashboard(**values)

