from io import BytesIO
from zipfile import ZipFile

from lxml import etree
from PyPDF2 import PdfReader

from odoo import Command
from odoo.addons.smart_school_operations.qa.scenario import SchoolScenario
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestDashboard(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.s = SchoolScenario(cls.env)
        cls.head = cls.env["school.dashboard"].with_user(cls.s.principal)

    def read_view(self, section=None, day="2025-06-02", detail=""):
        return self.head.get_dashboard(self.s.year.id, section.id if section else False, day, detail)

    def test_d01_filters(self):
        s = self.s
        s.admit("Other pupil", 9, s.b)
        d = self.read_view(s.a, detail="students")
        self.assertEqual((d["students"], d["teachers"], d["admitted"]), (1, 1, 1))
        self.assertEqual(d["table"]["rows"][0][1], "Sample Pupil")
        self.assertEqual(self.read_view()["students"], 2)
        self.assertEqual(self.read_view(s.b)["teachers"], 0)
        self.assertEqual(self.head.with_user(s.manager).get_dashboard(s.year.id, s.a.id,
                         "2025-06-02", "teachers")["table"]["rows"][0][0], s.t.staff_no)

    def test_attendance(self):
        s = self.s
        s.register(confirm=False)
        self.assertEqual(self.read_view()["daily"], [0, 0, 0, None])
        s.register("2025-06-09", "leave")
        s.register("2025-06-16", "absent")
        s.register("2025-06-23")
        d = self.read_view(s.a, "2025-06-09", "day")
        self.assertEqual(d["daily"], [0, 0, 1, None])
        self.assertEqual(d["annual"], [1, 1, 1, 50])
        self.assertEqual(d["blocks"]["monthly"]["rows"], [["2025-06", 1, 1, 1, 50]])

    def test_transfer(self):
        s = self.s
        s.register()
        s.post()
        s.as_user("transfer", s.manager).create({
            "enrollment_id": s.e.id, "section_id": s.b.id, "date_from": "2025-06-10",
            "reason": "Class change"}).action_apply()
        self.assertEqual(self.read_view(s.a)["daily"][0], 1)
        self.assertEqual(self.read_view(s.a, "2025-06-11")["students"], 0)
        self.assertEqual(self.read_view(s.b, "2025-06-11")["students"], 1)
        self.assertEqual(self.read_view(s.a)["blocks"]["fees"]["rows"], [])
        self.assertEqual(self.read_view(s.b)["blocks"]["totals"]["rows"][0][1], 30000)

    def test_payment_and_promotion(self):
        s = self.s
        bill = s.post()
        s.pay(bill, 20000)
        new = s.promote(s.publish())
        s.post(new)
        old = self.read_view(s.a, detail="results")
        self.assertEqual(old["blocks"]["totals"]["rows"], [["INR", 30000, 20000, 0, 10000, 0]])
        self.assertEqual(old["table"]["rows"][0][4:], [440, 500, 88, "Pass"])
        now = self.head.get_dashboard(s.year8.id, s.c.id, "2026-06-04")
        self.assertEqual((now["students"], now["admitted"], now["performance"][0]), (1, 0, 0))
        self.assertEqual(now["blocks"]["totals"]["rows"][0][4], 35000)

    def test_credit_note(self):
        run = self.s.post()
        inv = run.invoice_id
        inv._reverse_moves([{"date": inv.date}], cancel=True)
        self.assertEqual(self.read_view()["blocks"]["totals"]["rows"], [["INR", 30000, 0, 30000, 0, 0]])

    def test_latest_published_only(self):
        s = self.s
        first = s.publish()
        updated = first.browse(first.action_replace()["res_id"])
        updated.reason = "Review"
        updated.action_prepare()
        s.submit(updated, [34, 100, 100, 100, 100])
        self.assertEqual(self.read_view()["performance"], [1, 1, 0, 100, 88])
        updated.action_approve()
        updated.action_publish()
        self.assertEqual(self.read_view()["performance"], [1, 0, 1, 0, 86.8])

    def test_seats(self):
        s = self.s
        route = s.route("QA school bus", 4)
        s.ride(route, s.e)
        s.ride(route, s.admit("Bus pupil", 9, s.b))
        self.assertEqual(self.read_view(s.a)["blocks"]["buses"]["rows"][0][3:], [1, 4, 25])
        self.assertEqual(self.read_view()["seats"], 2)
        self.assertEqual(self.read_view(s.a, "2025-06-01")["seats"], 0)

    def test_scope(self):
        s = self.s
        for user in (s.teacher, s.transport, s.billing, self.env.ref("base.public_user")):
            with self.assertRaises(AccessError):
                self.head.with_user(user).get_dashboard(s.year.id)
        foreign = self.env["res.company"].create({"name": "Separate campus"})
        y = self.env["school.year"].with_company(foreign).create({
            "name": "Foreign", "date_start": "2025-01-01", "date_end": "2025-12-31"})
        for opts in [dict(year_id=y.id), dict(year_id=s.year.id, section_id=s.c.id),
                     dict(year_id=s.year.id, day="2024-01-01"), dict(year_id=s.year.id, day="bad"),
                     dict(year_id=s.year.id, detail="unknown"), dict(section_id="no")]:
            with self.assertRaises(ValidationError):
                self.head.get_dashboard(**opts)

    def report(self, kind, detail):
        s = self.s
        path = (f"/school/management/{kind}?company_id={self.env.company.id}&year_id={s.year.id}"
                f"&section_id={s.a.id}&day=2025-06-02&detail={detail}")
        return self.url_open(path, timeout=40)

    def test_downloads(self):
        s = self.s
        s.admit("Excluded pupil", 9, s.b)
        s.register()
        self.env.flush_all()
        self.authenticate(s.principal.login, s.principal.login)
        for detail in ("students", ""):
            pdf = self.report("pdf", detail)
            self.assertEqual(pdf.status_code, 200)
            self.assertIn("no-store", pdf.headers["Cache-Control"])
            content = " ".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
            xlsx = self.report("xlsx", detail)
            self.assertEqual(xlsx.status_code, 200)
            with ZipFile(BytesIO(xlsx.content)) as z:
                sheet = etree.fromstring(z.read("xl/worksheets/sheet1.xml"))
                self.assertTrue(sheet.findall(".//{*}v"))
                self.assertFalse(sheet.findall(".//{*}f"))
                cells = " ".join(sheet.itertext())
            for string in [cells, content]:
                self.assertNotIn("Excluded pupil", string)
                if detail:
                    self.assertIn("Sample Pupil", string)
                else:
                    self.assertIn("Attendance", string)

    def test_download_roles(self):
        self.authenticate(self.s.teacher.login, self.s.teacher.login)
        for kind in ("pdf", "xlsx"):
            self.assertEqual(self.report(kind, "students").status_code, 404)

    def other_bill(self, original, name, usd=False):
        s = self.s
        other = s.admit(name, 11, s.b)
        plan = original.plan_id
        if usd:
            plan = s.as_user("fee.plan", s.billing).create({
                "name": "USD tuition", "year_id": s.year.id, "grade_id": s.grade.id,
                "currency_id": self.env.ref("base.USD").id,
                "line_ids": [Command.create({"name": "Tuition", "amount": 30000,
                    "account_id": plan.line_ids[0].account_id.id, "due_date": "2025-06-30"})]})
        run = s.as_user("billing.run", s.billing).create({
            "plan_id": plan.id, "enrollment_id": other.id, "invoice_date": "2025-06-03"})
        run.action_prepare()
        run.invoice_id.action_post()

    def test_currency_totals(self):
        s = self.s
        self.other_bill(s.post(), "USD class", usd=True)
        self.assertEqual(self.read_view()["blocks"]["totals"]["rows"],
                         [["INR", 30000, 0, 0, 30000, 0], ["USD", 30000, 0, 0, 30000, 0]])
        self.assertEqual(self.read_view(s.b)["blocks"]["totals"]["rows"], [["USD", 30000, 0, 0, 30000, 0]])

    def test_year_empty_and_invalid_export(self):
        s = self.s
        empty = self.env["school.year"].create({
            "name": "Next term", "date_start": "2028-01-01", "date_end": "2028-12-31"})
        d = self.head.get_dashboard(empty.id)
        self.assertEqual((d["students"], d["teachers"], d["applications"], d["seats"]), (0, 0, 0, 0))
        self.assertIsNone(d["annual"][-1])
        self.assertFalse(d["blocks"]["totals"]["rows"])
        self.env.flush_all()
        self.authenticate(s.manager.login, s.manager.login)
        self.assertEqual(self.report("pdf", "bad-report").status_code, 404)
        self.assertEqual(self.report("xlsx", "fees").status_code, 200)

    def test_fee_export_totals(self):
        s = self.s
        bill = s.post()
        s.pay(bill, 20000)
        self.other_bill(bill, "Other class")
        self.env.flush_all()
        self.authenticate(s.principal.login, s.principal.login)
        with ZipFile(BytesIO(self.report("xlsx", "fees").content)) as z:
            sheet = etree.fromstring(z.read("xl/worksheets/sheet1.xml"))
            self.assertEqual([float(n.text) for n in sheet.findall(".//{*}v")], [30000, 20000, 0, 10000, 0])
        content = " ".join(p.extract_text() for p in PdfReader(BytesIO(self.report("pdf", "fees").content)).pages)
        self.assertIn("10,000.00", content)
        self.assertNotIn("60,000.00", content)
        self.assertNotIn("Sample Pupil", content)
