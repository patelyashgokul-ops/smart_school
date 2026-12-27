"""Administrator onboarding. All counts use the active company's records."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .dashboard import parse_id


class SchoolSetup(models.AbstractModel):
    _inherit = "school.dashboard"

    @api.model
    def get_setup(self, year_id=False):
        self._authorize()
        if not self.env.user.has_group("smart_school_core.group_manager"):
            raise AccessError(self.env._("School administrator access required."))
        company = self.env.company
        scope = [("company_id", "=", company.id)]
        years = self.env["school.year"].search(scope, order="date_start desc, id desc")
        chosen = parse_id(year_id)
        if chosen:
            year = years.filtered(lambda y: y.id == chosen)
            if not year:
                raise ValidationError(self.env._("Choose a year in the current school."))
        else:
            today = fields.Date.context_today(self)
            current = years.filtered(lambda y: y.date_start <= today <= y.date_end)
            opened = years.filtered(lambda y: y.state == "open")
            year = (current & opened)[:1] or opened[:1] or current[:1] or years[:1]

        def count(model, extra=None):
            return self.env["school." + model].search_count(scope + (extra or []))

        sections = self.env["school.section"].search(scope + [("year_id", "=", year.id)]) if year else self.env["school.section"]
        domain = scope + [("section_id", "in", sections.ids)]

        def coverage(model):
            return len(self.env["school." + model]._read_group(domain, ["section_id"], ["__count"]))

        # Only counts are returned, never names of pupils, staff, guardians or contacts.
        return {
            "company": company.id, "school": company.name,
            "years": [[r.id, r.name] for r in years], "year_id": year.id or 0,
            "state": year.state if year else "missing", "start": str(year.date_start) if year else False,
            "grades": count("grade"), "sections": len(sections),
            "subjects": count("subject"), "teachers": count("teacher"),
            "assigned": coverage("teaching.assignment"), "scheduled": coverage("slot"),
            "admitted": count("enrollment", [("year_id", "=", year.id)]) if year else 0,
        }
