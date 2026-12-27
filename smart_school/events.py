from math import isfinite

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SchoolEvent(models.Model):
    _name = "school.event"
    _inherit = "school.owned"
    _description = "School calendar event"
    _order = "day, start_hour, id"

    name = fields.Char(string="Event", required=True, size=120)
    year_id = fields.Many2one("school.year", required=True, check_company=True, ondelete="restrict", index=True)
    section_id = fields.Many2one("school.section", check_company=True, ondelete="restrict",
                                 help="Leave blank for all sections of the selected year.")
    day = fields.Date(required=True, index=True)
    start_hour = fields.Float(string="Start time", required=True, default=9.0,
                              help="School local time, using a 24-hour clock.")
    location = fields.Char(required=True, size=120)
    active = fields.Boolean(default=True)

    @api.onchange("year_id")
    def _reset_section(self):
        if self.section_id.year_id != self.year_id:
            self.section_id = False

    @api.constrains("year_id", "section_id", "day", "start_hour", "name", "location", "company_id")
    def _validate_event(self):
        for r in self:
            if (r.company_id != self.env.company or not r.year_id.date_start <= r.day <= r.year_id.date_end
                    or (r.section_id and r.section_id.year_id != r.year_id)):
                raise ValidationError(self.env._("Use a date and class in the selected school and year."))
            if (not isfinite(r.start_hour) or not 0 <= r.start_hour <= 1439 / 60 + 0.000001
                    or not r.name.strip() or not r.location.strip()):
                raise ValidationError(self.env._("Enter an event name, a location and a time from 00:00 through 23:59."))
