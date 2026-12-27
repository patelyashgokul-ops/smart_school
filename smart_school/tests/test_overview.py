from io import BytesIO
from datetime import date, timedelta
from PyPDF2 import PdfReader

from odoo import Command
from odoo.addons.smart_school_operations.qa.scenario import SchoolScenario
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestOverview(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.s = SchoolScenario(cls.env)

    def read(self, user=None, section=None, day="2025-06-16", detail=""):
        s = self.s
        return self.env["school.dashboard"].with_user(user or s.manager).get_dashboard(
            s.year.id, section.id if section else False, day, detail)

    def event(self, **values):
        s = self.s
        base = dict(name="Open day", year_id=s.year.id, day="2025-06-18", location="Hall", start_hour=10.5)
        return s.as_user("event", s.manager).create(base | values)

    def test_upcoming_dates_and_sections(self):
        s = self.s
        self.event(day="2025-06-15")
        self.event(day="2025-06-16", section_id=s.a.id)
        self.event(section_id=s.b.id)
        general = self.event(day="2025-06-20")
        self.assertEqual([x["day"] for x in self.read(section=s.a)["upcoming"]], ["2025-06-16", "2025-06-20"])
        self.assertEqual(len(self.read()["upcoming"]), 3)
        self.assertEqual(self.read(section=s.b)["upcoming"][0]["time"], "10:30 AM")
        general.active = False
        self.assertEqual(len(self.read()["upcoming"]), 2)

    def test_event_permissions(self):
        with self.assertRaises(ValidationError):
            self.event(section_id=self.s.c.id)
        with self.assertRaises(ValidationError):
            self.event(day="2026-06-30")
        with self.assertRaises(ValidationError):
            self.event(start_hour=24)
        event = self.event()
        for user in [self.s.teacher, self.s.billing, self.s.transport]:
            with self.assertRaises(AccessError):
                event.with_user(user).check_access("read")
        self.assertTrue(self.read(self.s.manager)["can_admit"])
        self.assertFalse(self.read(self.s.principal)["can_admit"])

    def test_attendance_dates(self):
        s = self.s
        self.assertFalse(self.read()["trend"])
        s.register("2025-06-02", "absent")
        s.register("2025-06-09", "leave")
        s.register("2025-06-16")
        s.register("2025-06-23", confirm=False)
        self.assertEqual(self.read()["trend"], [["2025-06-02", 0], ["2025-06-16", 100]])
        self.assertFalse(self.read(section=s.b)["trend"])
        self.assertEqual(len(self.read(day="2025-06-09")["trend"]), 1)
        self.assertEqual(len(self.read(day="2025-06-30")["trend"]), 2)

    def test_fourteen_most_recent(self):
        for n in range(16):
            self.s.register(date(2025, 6, 2) + timedelta(weeks=n))
        dates = self.read(day="2025-11-01")["trend"]
        self.assertEqual((len(dates), dates[0][0]), (14, "2025-06-16"))

    def test_receipt_scope_and_aggregate(self):
        s = self.s
        bill = s.post()
        s.pay(bill, 20000)
        anon = self.read(detail="payments")
        self.assertFalse(anon["named"])
        aggregated = anon["payments"]["INR"]["rows"]
        self.assertEqual(aggregated, [dict(day="2025-06-14", label="School QA 7 · A", amount=20000)])
        self.assertNotIn("Sample Pupil", str(anon["table"]))
        self.assertFalse(self.read(section=s.b)["payments"])
        s.manager.write({"group_ids": [Command.link(self.env.ref("smart_school_fees.group_billing").id)]})
        d = self.read(detail="payments")
        self.assertTrue(d["named"])
        payment = d["payments"]["INR"]["rows"][0]
        self.assertEqual(payment["pupil"], "Sample Pupil")
        self.assertEqual(payment["amount"], 20000)
        self.env.flush_all()
        self.authenticate(s.manager.login, s.manager.login)
        r = self.url_open(payment["url"])
        self.assertEqual(r.status_code, 200)
        self.assertIn("no-store", r.headers["Cache-Control"])
        pdf = PdfReader(BytesIO(r.content)).pages[0].extract_text()
        self.assertIn("Sample Pupil", pdf)
        self.assertIn("20,000", pdf)
        for u in [s.principal, s.billing]:
            self.authenticate(u.login, u.login)
            self.assertEqual(self.url_open(payment["url"]).status_code, 404)

    def test_credit_is_not_an_allocation(self):
        inv = self.s.post().invoice_id
        inv._reverse_moves([{"date": inv.date}], cancel=True)
        meta = self.read()["payments"]["INR"]
        self.assertFalse(meta["rows"])
        self.assertEqual(meta["count"], 0)
