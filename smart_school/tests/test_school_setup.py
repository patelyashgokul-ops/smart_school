import csv

from odoo import Command
from odoo.addons.smart_school_operations.qa.scenario import SchoolScenario
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open


@tagged("post_install", "-at_install")
class TestSchoolSetup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.s = SchoolScenario(cls.env)
        cls.dash = cls.env["school.dashboard"].with_user(cls.s.manager)

    def test_manager_only(self):
        for staff in (self.s.teacher, self.s.principal, self.s.transport, self.s.billing,
                      self.env.ref("base.public_user")):
            with self.assertRaises(AccessError):
                self.dash.with_user(staff).get_setup()
        self.assertEqual(self.dash.get_setup(self.s.year.id)["state"], "open")

    def test_coverage_by_class(self):
        s = self.s
        data = self.dash.get_setup(s.year.id)
        self.assertEqual((data["assigned"], data["scheduled"], data["sections"], data["admitted"]), (1, 1, 2, 1))
        assignment = s.assignment(s.b, s.t2, s.assignments[0].subject_id)
        data = self.dash.get_setup(s.year.id)
        self.assertEqual((data["assigned"], data["scheduled"]), (2, 1))
        s.slot(2, assignment=assignment)
        self.assertEqual(self.dash.get_setup(s.year.id)["scheduled"], 2)

    def test_isolated_year(self):
        zero = self.dash.get_setup(self.s.year8.id)
        self.assertEqual((zero["sections"], zero["assigned"], zero["scheduled"], zero["admitted"]), (1, 0, 0, 0))
        self.assertNotIn(self.s.e.student_id.name, str(zero))
        for wrong in (-4, "abc", 2147483647):
            with self.assertRaises(ValidationError):
                self.dash.get_setup(wrong)

    def test_company_filter_and_empty_setup(self):
        other = self.env["res.company"].create({"name": "Empty QA school"})
        self.s.manager.write({"company_ids": [Command.link(other.id)]})
        both = self.dash.with_context(allowed_company_ids=[other.id, self.env.company.id])
        empty = both.get_setup()
        self.assertEqual(empty["company"], other.id)
        self.assertEqual((empty["state"], empty["years"]), ("missing", []))
        for key in ("grades", "subjects", "teachers", "sections", "assigned", "scheduled", "admitted"):
            self.assertEqual(empty[key], 0)
        with self.assertRaises(ValidationError):
            both.get_setup(self.s.year.id)

    def test_csv_templates(self):
        imported = {}
        for key, model, qty in [
            ("years", "year", 1), ("grades", "grade", 2),
            ("sections", "section", 2), ("subjects", "subject", 3),
        ]:
            with file_open("smart_school/static/samples/" + key + ".csv", "r") as stream:
                columns, *rows = csv.reader(stream)
            records = self.s.as_user(model, self.s.manager)
            result = records.load(columns, rows)
            self.assertTrue(result["ids"], result["messages"])
            self.assertEqual(len(result["ids"]), qty)
            imported[key] = records.browse(result["ids"])
        yr = imported["years"]
        self.assertEqual(yr.state, "planned")
        self.assertEqual(imported["sections"].year_id, yr)
        self.assertEqual(set(imported["sections"].grade_id.ids), set(imported["grades"].ids))
        self.assertEqual(self.dash.get_setup(yr.id)["sections"], 2)
        self.assertFalse(self.dash.get_setup(yr.id)["admitted"])

    def test_planned_and_open_year(self):
        yr = self.s.as_user("year", self.s.manager).create({
            "name": "Orientation QA", "date_start": "2029-06-01", "date_end": "2030-05-31"})
        self.assertEqual(self.dash.get_setup(yr.id)["state"], "planned")
        yr.state = "open"
        self.assertEqual(self.dash.get_setup(yr.id)["state"], "open")
        self.assertEqual(self.dash.get_setup(yr.id)["sections"], 0)

    def test_new_school_overview_for_both_roles(self):
        school = self.env["res.company"].create({"name": "New dashboard QA"})
        for staff, manager in [(self.s.manager, True), (self.s.principal, False)]:
            staff.write({"company_ids": [Command.link(school.id)]})
            dash = self.dash.with_user(staff).with_context(allowed_company_ids=[school.id, self.env.company.id])
            data = dash.get_dashboard()
            self.assertEqual(data["company"], school.id)
            self.assertEqual(data["school"], school.name)
            self.assertEqual(data["manager"], manager)
            self.assertEqual(data["year_id"], 0)
            self.assertEqual(data["day"], data["today"])
            self.assertFalse(data["can_admit"])
            self.assertEqual(data["daily"], [0, 0, 0, None])
            self.assertEqual(data["blocks"]["totals"]["rows"], [])
            for key in ("years", "sections", "students", "trend", "payments", "pending", "roll_history", "upcoming"):
                self.assertFalse(data[key])
            for bad_filter in ({"year_id": self.s.year.id}, {"detail": "fees"}, {"section_id": self.s.a.id}):
                with self.assertRaises(ValidationError):
                    dash.get_dashboard(**bad_filter)
        self.assertFalse(self.env["school.year"].search_count([("company_id", "=", school.id)]))

    def test_first_year_switches_to_live_dashboard(self):
        school = self.env["res.company"].create({"name": "First year QA"})
        self.s.manager.write({"company_ids": [Command.link(school.id)]})
        dash = self.dash.with_context(allowed_company_ids=[school.id])
        self.assertFalse(dash.get_dashboard()["year_id"])
        year = dash.env["school.year"].create({
            "name": "2026-27", "date_start": "2026-06-01", "date_end": "2027-05-31", "state": "open"})
        data = dash.get_dashboard()
        self.assertEqual(data["year_id"], year.id)
        self.assertEqual(data["years"], [[year.id, "2026-27"]])
        self.assertFalse(data["sections"])
        self.assertEqual(data["students"], 0)
        self.assertIn("summary", data["blocks"])


    def test_quiz_workflow_and_correction(self):
        s = self.s
        quiz = s.as_user("exam", s.principal).with_context(default_is_quiz=True).create({
            "name": "Fractions quiz", "section_id": s.a.id, "day": "2026-03-02",
            "subject_ids": [Command.create({"assignment_id": a.id}) for a in s.assignments]})
        quiz.action_prepare()
        with self.assertRaises(UserError):
            quiz.is_quiz = False
        s.submit(quiz)
        quiz.action_approve()
        quiz.action_publish()
        self.assertTrue(quiz.result_ids)
        self.assertEqual(quiz.result_ids.total, 440)
        replacement = quiz.browse(quiz.action_replace()["res_id"])
        self.assertTrue(replacement.is_quiz)
        with self.assertRaises(UserError):
            s.batch(quiz)

    def test_exam_quiz_separation(self):
        s = self.s
        original = s.exam("Term")
        self.assertFalse(original.is_quiz)
        model = s.as_user("exam", s.manager).with_context(default_is_quiz=True)
        quiz = model.create(dict(name="Quiz", section_id=s.a.id, day="2025-09-01"))
        self.assertTrue(quiz.is_quiz)
        self.assertEqual(model.search([("section_id", "=", s.a.id), ("is_quiz", "=", True)]), quiz)
        self.assertEqual(model.search([("section_id", "=", s.a.id), ("is_quiz", "=", False)]).ids, original.ids)
        draft = self.dash.get_demo_dashboard(2025, 13, detail="quizzes")["table"]["rows"]
        self.assertEqual(len(draft), 1)
        self.assertEqual(draft[0][0], "Grade 7 · A")

