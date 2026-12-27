"""A single management read model shared by the web client and both exports."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


def rate(n, d):
    return round(100 * n / d, 2) if d else None


def attendance(count):
    p, a, x = count["present"], count["absent"], count["leave"]
    return [p, a, x, rate(p, p + a)]


def scores(rows):
    passed = sum(r.outcome == "pass" for r in rows)
    return [len(rows), passed, len(rows) - passed, rate(passed, len(rows)),
            round(sum(r.percentage for r in rows) / len(rows), 2) if rows else None]


def table(title, headings, rows, note=""):
    return dict(title=title, headings=headings.split("|"), rows=rows, note=note)


def parse_id(value):
    if value is False or value is None or value == "":
        return 0
    if type(value) not in (str, int) or not str(value).isascii() or not str(value).isdecimal() or len(str(value)) > 10:
        raise ValidationError("Invalid school selection.")
    return int(value)


def allocations(invoice, company):
    for partial, amount, line in invoice._get_reconciled_invoices_partials()[0]:
        move = line.move_id
        pay = move.origin_payment_id
        if move.company_id == company and move.state == "posted" and (
                move.statement_line_id or (pay and pay.payment_type == "inbound"
                                           and pay.state not in ("canceled", "draft", "rejected"))):
            yield partial, amount, move


class Dashboard(models.AbstractModel):
    _name = "school.dashboard"
    _description = "School management reporting"

    def _authorize(self):
        user = self.env.user
        if not user._is_internal() or not (user.has_group("smart_school_core.group_principal")
                                          or user.has_group("smart_school_core.group_manager")):
            raise AccessError(self.env._("School management access required."))

    def _financials(self, section_ids, labels, full=False):
        company = self.env.company
        enrollments = self.env["school.enrollment"].search([
            ("company_id", "=", company.id), ("section_id", "in", section_ids)])
        # Existing management totals include all eligible school bills. Individual
        # receipts additionally require the native billing role and readable records.
        named = self.env.user.has_group("smart_school_fees.group_billing")
        domain = [("company_id", "=", company.id), ("enrollment_id", "in", enrollments.ids),
                  ("invoice_id.company_id", "=", company.id), ("invoice_id.state", "=", "posted")]
        model = self.env["school.billing.run"]
        runs = model.sudo().search(domain)
        permitted = set(model.search(domain).ids) if named else set()
        totals, by_section = defaultdict(Counter), defaultdict(Counter)
        due_bins, paid_bins = defaultdict(Counter), defaultdict(Counter)
        recent = defaultdict(list)
        grouped = Counter()
        for run in runs:
            inv = run.invoice_id
            sec = run.enrollment_id.section_id.id
            currency = inv.currency_id
            allocated = 0.0
            for part, amount, move in allocations(inv, company):
                allocated += amount
                paid_bins[currency][move.date] += amount
                if named and run.id in permitted:
                    pupil = run.enrollment_id.student_id
                    recent[currency].append(dict(
                        ref=move.origin_payment_id.name or move.name, pupil=pupil.name,
                        day=str(move.date), label=labels[sec], amount=currency.round(amount),
                        url=f"/school/management/receipt/{company.id}/{run.id}/{part.id}.pdf"))
                elif not named:
                    grouped[currency, sec, move.date] += amount
            net = run._balance()
            values = dict(billed=inv.amount_total, paid=currency.round(allocated),
                          credits=sum((run._posted() - inv).mapped("amount_total")),
                          due=max(0, net), excess=max(0, -net), open_count=int(net > 0))
            totals[currency].update(values)
            by_section[currency, sec].update(values)
            due_bins[currency][inv.invoice_date_due or inv.date] += values["due"]

        for (c, sec, day), amount in grouped.items():
            recent[c].append(dict(day=str(day), label=labels[sec], amount=c.round(amount)))

        def amounts(currency, amounts):
            return [currency.name] + [currency.round(amounts[k]) for k in ("billed", "paid", "credits", "due", "excess")]

        def series(bins):
            return [bins[d] for d in sorted(bins)[-12:]]

        order = sorted(totals, key=lambda c: c.name)
        payments = {}
        for c in order:
            rows = sorted(recent[c], key=lambda row: row["day"], reverse=True)
            payments[c.name] = dict(rows=rows if full else rows[:4], count=totals[c]["open_count"],
                                    paid=series(paid_bins[c]), due=series(due_bins[c]))
        return ([amounts(c, totals[c]) for c in order],
                [[labels[s]] + amounts(c, by_section[c, s]) for c in order for s in section_ids if (c, s) in by_section],
                payments, named)

    def _trend(self, att_scope, chosen, classes):
        # The last 14 dates with a denominator, ending on the selected reference date.
        counts = defaultdict(Counter)
        for day, status, count in self.env["school.attendance"]._read_group(
                att_scope + [("day", "<=", chosen), ("status", "in", ["present", "absent"])],
                ["day:day", "status"], ["__count"]):
            counts[day][status] = count
        dates = sorted(counts)[-14:]
        trend = [[str(day), attendance(counts[day])[3]] for day in dates]
        # Counts of dated placements, not the most recent class on an enrollment.
        changes = Counter()
        placements = self.env["school.placement"]
        for field, sign in [("date_from", 1), ("date_to", -1)]:
            for day, count in placements._read_group(classes, [field + ":day"], ["__count"]):
                changes[day + timedelta(days=int(sign < 0))] += sign * count
        count = 0
        history = []
        for day in sorted(changes):
            if day <= chosen:
                count += changes[day]
                history.append(count)
        return trend, history[-12:]

    def _events(self, year, section, chosen):
        domain = [("company_id", "=", self.env.company.id), ("year_id", "=", year.id), ("day", ">=", chosen)]
        if section:
            domain += ["|", ("section_id", "=", False), ("section_id", "=", section)]
        rows = self.env["school.event"].search(domain, limit=4)
        return [dict(id=e.id, name=e.name, day=str(e.day), location=e.location,
                     time=(datetime.min + timedelta(minutes=round(e.start_hour * 60))).strftime("%I:%M %p").lstrip("0"))
                for e in rows]

    @api.model
    def get_dashboard(self, year_id=False, section_id=False, day=False, detail=""):
        self._authorize()
        company = self.env.company
        scope = [("company_id", "=", company.id)]
        year_id, section_id = parse_id(year_id), parse_id(section_id)
        years = self.env["school.year"].search(scope, order="date_start desc, id desc")
        today = fields.Date.context_today(self)
        data = dict(school=company.name, username=self.env.user.name,
                    can_admit=self.env.user.has_group("smart_school_core.group_registrar"),
                    manager=self.env.user.has_group("smart_school_core.group_manager"), company=company.id, years=[[y.id, y.name] for y in years],
                    today=today.isoformat(), year_id=0, detail=detail)
        if not years and not (year_id or section_id or day or detail):
            # A fresh company has no year to query. Return the complete overview
            # shape without creating records or borrowing another school's figures.
            data.update(
                day=data["today"], section_id=0, section="No academic year", sections=[],
                can_admit=False, students=0, occupied=0, roll_history=[], trend=[],
                daily=attendance(Counter()), upcoming=[], pending=0, payments={},
                blocks={"totals": {"rows": []}},
                named=self.env.user.has_group("smart_school_fees.group_billing"),
            )
            return data
        year = (years.filtered(lambda y: y.id == year_id) if year_id else
                years.filtered(lambda y: y.date_start <= today <= y.date_end)[:1] or years[:1])
        if not year:
            raise ValidationError(self.env._("Select an academic year for this school."))
        options = self.env["school.section"].search(scope + [("year_id", "=", year.id)])
        options = options.sorted(lambda r: (r.grade_id.name, r.name, r.id))
        sections = options.filtered(lambda r: r.id == section_id) if section_id else options
        if section_id and not sections:
            raise ValidationError(self.env._("Select a section from the chosen academic year."))
        labels = {s.id: f"{s.grade_id.name} · {s.name}" for s in options}
        try:
            chosen = date.fromisoformat(day) if day else max(year.date_start, min(year.date_end, today))
        except (TypeError, ValueError):
            raise ValidationError(self.env._("Choose a valid date.")) from None
        if not year.date_start <= chosen <= year.date_end:
            raise ValidationError(self.env._("The day must fall within the selected year."))
        data.update(year_id=year.id, year=year.name, can_admit=data["can_admit"] and year.state != "closed", start=year.date_start.isoformat(),
                    end=year.date_end.isoformat(), day=chosen.isoformat(), section_id=section_id,
                    section=labels.get(section_id, "All classes"), sections=list(labels.items()))
        classes = scope + [("section_id", "in", sections.ids)]
        on_day = [("date_from", "<=", chosen), ("date_to", ">=", chosen)]
        pupils = self.env["school.placement"].search(classes + on_day, order="section_id, roll_no")
        teaching = self.env["school.teaching.assignment"].search(classes + on_day)
        staff = teaching.teacher_id
        staff_count = self.env["school.teacher"].search_count(scope)
        admissions = self.env["school.application"].search(
            scope + [("target_section_id", "in", sections.ids)], order="number")
        stages = Counter(admissions.mapped("state"))
        new = sum(a.state == "enrolled" and not a.enrollment_id.previous_id for a in admissions)
        statuses = ("draft", "verified", "approved", "waitlisted", "enrolled", "rejected", "withdrawn")
        att = self.env["school.attendance"]
        att_scope = scope + [("placement_id.section_id", "in", sections.ids), ("state", "=", "confirmed")]
        daily = att.search(att_scope + [("day", "=", chosen)])
        months = defaultdict(Counter)
        annual = Counter()
        for month, status, count in att._read_group(att_scope, ["day:month", "status"], ["__count"]):
            months[month][status] = count
            annual[status] += count
        day_stats = attendance(Counter(daily.mapped("status")))
        year_stats = attendance(annual)
        result_set = self.env["school.result"].search(
            scope + [("exam_id.section_id", "in", sections.ids), ("exam_id.state", "=", "published")])
        replaced = set(result_set.exam_id.replaces_id.ids)
        results = result_set.filtered(lambda r: r.exam_id.id not in replaced)
        class_scores = defaultdict(list)
        exam_scores = defaultdict(list)
        for r in results:
            class_scores[r.exam_id.section_id.id].append(r)
            exam_scores[r.exam_id.id].append(r)
        rides = self.env["school.bus.assignment"].search(scope + on_day + [
            ("year_id", "=", year.id), ("enrollment_id", "in", pupils.enrollment_id.ids)])
        route_counts = Counter(r.route_id.id for r in rides)
        routes = rides.route_id if section_id else self.env["school.route"].search(scope)
        fee_totals, fee_classes, payments, named = self._financials(sections.ids, labels, detail == "payments")
        trend, roll_history = self._trend(att_scope, chosen, classes)
        data.update(payments=payments, named=named, trend=trend, roll_history=roll_history,
                    occupied=len(pupils.section_id), upcoming=self._events(year, section_id, chosen),
                    pending=sum(stages[k] for k in ("draft", "verified", "approved", "waitlisted")))
        performance = scores(results)
        overview = [
            ["Students", len(pupils), "On selected date"],
            ["Assigned teachers", len(staff), "On selected date"],
            ["Registered teachers", staff_count, "Entire school, all years"],
            ["Present", day_stats[0], "Confirmed on selected date"],
            ["Absent", day_stats[1], "Confirmed on selected date"],
            ["Excused", day_stats[2], "Confirmed on selected date"],
            ["Attendance %", day_stats[3], "Selected date, excluding excused"],
            ["Annual attendance %", year_stats[3], "Confirmed, excluding excused"],
            ["Published reports", performance[0], "Latest versions only"],
            ["Pass rate %", performance[3], "Published reports"],
            ["Mean mark %", performance[4], "Published reports"],
            ["Applications", len(admissions), "Target class in this year"],
            ["First admissions", new, "Enrolled without a previous year"],
            ["Seat bookings", len(rides), "On selected date, by trip"],
        ]
        att_head = "Present|Absent|Excused|Attendance %"
        marks_head = "Reports|Pass|Fail|Pass %|Mean %"
        fees_head = "Currency|Billed|Collected|Credits|Due|Surplus"
        notes = "Current balances of posted school invoices by last class of the year. Payments exclude credit notes."
        blocks = dict(
            summary=table("School overview", "Measure|Value|Scope", overview),
            totals=table("School fees", fees_head, fee_totals, notes),
            fees=table("Fees by class", "Class|" + fees_head, fee_classes, notes),
            monthly=table("Attendance by month", "Month|" + att_head,
                          [[m.strftime("%Y-%m")] + attendance(months[m]) for m in sorted(months)],
                          "Confirmed attendance only. Excused days are excluded from the rate."),
            admissions=table("Applications by stage", "Stage|Count", [[k.title(), stages[k]] for k in statuses],
                             "By target class. Promotions do not create applications."),
            classes=table("Class performance", "Class|" + marks_head,
                          [[labels[s.id]] + scores(class_scores[s.id]) for s in sections],
                          "Mean of published exam percentages. Each report has equal weight."),
            exams=table("Exam analysis", "Class|Exam|Day|" + marks_head,
                        [[labels[e.section_id.id], e.name, str(e.day)] + scores(exam_scores[e.id])
                         for e in results.exam_id.sorted(lambda e: (e.day, e.id))],
                        "Only the latest published version of each exam is counted."),
            buses=table("Bus seats", "Route|Bus|Trip|Booked|Seats|Share %",
                        [[r.name, r.bus, "To school" if r.trip == "in" else "From school",
                          route_counts[r.id], r.capacity, rate(route_counts[r.id], r.capacity)]
                         for r in routes.sorted(lambda r: (r.name, r.trip, r.id))],
                        "Selected class bookings as a share of full trip capacity." if section_id else
                        "Bookings as a share of available seats per trip on the selected date."),
        )
        data.update(students=len(pupils), teachers=len(staff), registered=staff_count, applications=len(admissions),
                    admitted=new, seats=len(rides), daily=day_stats, annual=year_stats,
                    performance=performance, blocks=blocks)
        if not detail:
            return data
        if detail in blocks:
            data["table"] = blocks[detail]
        elif detail == "payments":
            rows = [[r["day"], r["label"], code, r["amount"]] + ([r["pupil"], r["ref"]] if named else [])
                    for code, meta in payments.items() for r in meta["rows"]]
            data["table"] = table("Payment history", "Date|Class|Currency|Applied" + ("|Student|Receipt" if named else ""),
                                  sorted(rows, key=lambda r: r[0], reverse=True),
                                  "Current allocations on school invoices for this year." if named else
                                  "Applied payments grouped by posting date, class and currency.")
        elif detail == "students":
            data["table"] = table("Student roll", "Admission|Name|Class|Roll",
                [[p.student_id.admission_no, p.student_id.name, labels[p.section_id.id], p.roll_no] for p in pupils],
                "Section placements on the selected date.")
        elif detail == "teachers":
            by_teacher = defaultdict(set)
            for a in teaching:
                by_teacher[a.teacher_id.id].add(labels[a.section_id.id] + " / " + a.subject_id.name)
            data["table"] = table("Assigned teachers", "Staff no.|Teacher|Class and subjects",
                [[t.staff_no, t.user_id.name, ", ".join(sorted(by_teacher[t.id]))] for t in staff],
                "Distinct teachers with an assignment on the selected date.")
        elif detail == "day":
            data["table"] = table("Daily attendance", "Student|Class|Roll|Status",
                [[a.pupil, labels[a.placement_id.section_id.id], a.placement_id.roll_no,
                  "Excused" if a.status == "leave" else a.status.title()] for a in daily],
                "Only confirmed registers are included. A missing entry is not an absence.")
        elif detail == "applications":
            data["table"] = table("Applications", "Number|Applicant|Target class|Stage",
                [[a.number, a.applicant_name, labels[a.target_section_id.id], a.state.title()] for a in admissions])
        elif detail == "results":
            data["table"] = table("Published results", "Student|Class|Exam|Version|Score|Maximum|Mark %|Outcome",
                [[r.pupil, labels[r.exam_id.section_id.id], r.exam_id.name, r.version, r.total, r.maximum,
                  r.percentage, r.outcome.title()] for r in results], blocks["exams"]["note"])
        elif detail == "rides":
            data["table"] = table("Bus bookings", "Student|Route|Bus|Trip",
                [[r.pupil, r.route_id.name, r.route_id.bus, "To school" if r.trip == "in" else "From school"]
                 for r in rides], "Only bookings for the selected students and day.")
        else:
            raise ValidationError(self.env._("Unknown report."))
        return data
