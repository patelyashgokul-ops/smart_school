from weasyprint import HTML
from weasyprint.urls import URLFetcher

from odoo import http
from odoo.addons.web.controllers.export import ExcelExport
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request
from odoo.http.stream import content_disposition

from .dashboard import parse_id


def as_text(v):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def excel_value(v):
    if isinstance(v, str) and v.lstrip().lower().startswith(("=", "+", "-", "@", "{=", "http:", "https:",
                                                              "ftp:", "mailto:", "internal:", "external:")):
        return "'" + v
    return v


def spreadsheet(data, blocks):
    cols = ["School", "Academic year", "Class filter", "Daily reference date"]
    fixed = [data["school"], data["year"], data["section"], data["day"]]
    rows = []
    if data["detail"]:
        cols += blocks[0]["headings"]
        rows = [fixed + r for r in blocks[0]["rows"]]
    else:
        cols += ["Report", "Item", "Breakdown", "Unit", "Measure", "Value", "Scope"]
        for name, block in data["blocks"].items():
            for r in block["rows"]:
                if name == "summary":
                    rows.append(fixed + [block["title"], r[0], "", "", r[0], r[1], r[2]])
                    continue
                start = {"exams": 3, "buses": 3, "fees": 2}.get(name, 1)
                for heading, value in zip(block["headings"][start:], r[start:]):
                    unit = r[start - 1] if name in ("fees", "totals") else "%" if heading.endswith("%") else ""
                    sub = " / ".join(map(str, r[1:start])) if name in ("exams", "buses") else ""
                    rows.append(fixed + [block["title"], r[0], sub, unit, heading, value, block["note"]])
    return ExcelExport().from_data([{} for _ in cols], cols, [[excel_value(v) for v in r] for r in rows])


class SchoolReports(http.Controller):
    @http.route("/school/management/<string:kind>", type="http", auth="user", methods=["GET"])
    def school_report(self, kind, company_id=None, year_id=None, section_id=None, day=None, detail="", **kw):
        try:
            company = parse_id(company_id)
            if (kind not in ("pdf", "xlsx") or not parse_id(year_id) or not day
                    or company not in request.env.user.company_ids.ids):
                raise request.not_found()
            model = request.env["school.dashboard"].with_context(allowed_company_ids=[company])
            data = model.get_dashboard(year_id, section_id, day, detail)
        except (AccessError, ValidationError):
            raise request.not_found()
        blocks = [data["table"]] if detail else list(data["blocks"].values())
        if kind == "pdf":
            markup = request.env["ir.qweb"]._render("smart_school.report", {
                "d": data, "tables": blocks, "fmt": as_text,
            })
            payload = HTML(string=str(markup), url_fetcher=URLFetcher(
                allowed_protocols=set(), allow_redirects=False, fail_on_errors=True)).write_pdf()
            mime = "application/pdf"
        else:
            payload = spreadsheet(data, blocks)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        name = "School-%s-%s.%s" % (detail or "overview", data["day"], kind)
        return request.make_response(payload, headers=[
            ("Content-Type", mime), ("Content-Disposition", content_disposition(name)),
            ("Cache-Control", "private, no-store, max-age=0"), ("X-Content-Type-Options", "nosniff"),
            ("X-Robots-Tag", "noindex, nofollow"),
        ])

    @http.route("/school/management/receipt/<int:company>/<int:run>/<int:allocation>.pdf",
                type="http", auth="user", methods=["GET"])
    def management_receipt(self, company, run, allocation, **kw):
        from odoo.addons.smart_school_portal.controllers import download, unavailable
        from odoo.tools.misc import format_amount, format_date
        from odoo import fields
        from .dashboard import allocations

        user = request.env.user
        if company not in user.company_ids.ids or not user.has_group("smart_school_fees.group_billing"):
            return unavailable()
        env = request.env(context=dict(request.env.context, allowed_company_ids=[company]))
        try:
            env["school.dashboard"]._authorize()
            bill = env["school.billing.run"].search([
                ("id", "=", run), ("company_id", "=", company), ("enrollment_id.company_id", "=", company),
                ("invoice_id.company_id", "=", company), ("invoice_id.state", "=", "posted")
            ], limit=1)
            if not bill:
                return unavailable()
            enrollment = bill.enrollment_id
            enrollment.check_access("read")
            invoice = bill.invoice_id
            invoice.check_access("read")
            curr = invoice.currency_id

            def money(value):
                return format_amount(env, value, curr)

            for part, amount, move in allocations(invoice, env.company):
                if part.id != allocation:
                    continue
                return download({
                    "profile": dict(school=env.company.name, year=enrollment.year_id.name,
                                    today=format_date(env, fields.Date.context_today(bill)),
                                    student=enrollment.student_id.name, admission=enrollment.student_id.admission_no),
                    "payment": dict(ref=move.origin_payment_id.name or move.name,
                                    amount=money(amount), date=format_date(env, move.date)),
                    "bill": dict(plan=bill.plan_id.name, number=invoice.name, installment=bill.installment,
                                 currency=curr.name, total=money(invoice.amount_total),
                                 balance=money(bill._balance()), credits=money(bill.credits) if bill.credits else False,
                                 components=[dict(label=line.name, value=money(line.price_total))
                                             for line in invoice.invoice_line_ids if line.display_type == "product"]),
                }, "receipt_pdf", f"School-receipt-{run}-{allocation}.pdf")
        except AccessError:
            return unavailable()
        return unavailable()
