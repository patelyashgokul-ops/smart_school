"""Read-only Green Valley examples. Sample keys never identify database records."""
import csv
from collections import Counter, defaultdict
from datetime import date, timedelta

from odoo import api, models
from odoo.exceptions import ValidationError
from odoo.tools import file_open

from .dashboard import attendance, parse_id, rate, table


YEARS = {2026: "2026-27", 2025: "2025-26"}
ANCHORS = {2026: date(2026, 12, 27), 2025: date(2026, 3, 16)}
SUBJECTS = ("English", "Mathematics", "Science", "Social Science", "Computer")
TEACHERS = ("Neha Shah", "Arjun Rao", "Kavita Desai", "Dev Nair", "Jiya Verma")
EVENTS = (
    ("Science exhibition", "Main hall", "10:00 AM"),
    ("Parent–teacher meeting", "Classrooms", "9:00 AM"),
    ("Annual sports day", "School grounds", "8:00 AM"),
    ("End of term assembly", "Main hall", "11:00 AM"),
)


def demo_days(year):
    days = []
    cursor = ANCHORS[year]
    while len(days) < (100 if year == 2025 else 14):
        if year == 2026 or cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor -= timedelta(days=1)
    return list(reversed(days))


def sample_roll(year):
    if year not in YEARS:
        raise ValidationError("Select a demo year.")
    with file_open(f"smart_school/sample_data/green_valley_{year}.csv", "r") as stream:
        for row in csv.DictReader(stream):
            for field in ("section", "roll", "billed", "paid"):
                row[field] = int(row[field])
            row["marks"] = [int(n) for n in row["marks"].split("/")]
            row["due"] = row["billed"] - row["paid"]
            row["class"] = class_name(row["section"])
            yield row


def class_name(key):
    return f"Grade {(key + 1) // 2} · {'A' if key % 2 else 'B'}"


def demo_events(year):
    offsets = (8, 10, 14, 17) if year == 2026 else (2, 4, 8, 11)
    return [dict(id=i + 1, name=name, location=place, time=hour,
                 day=str(ANCHORS[year] + timedelta(days=offsets[i])))
            for i, (name, place, hour) in enumerate(EVENTS)]


def charges(group):
    return ["INR", sum(p["billed"] for p in group), sum(p["paid"] for p in group),
            0, sum(p["due"] for p in group), 0]


def stats(group):
    passed = sum(min(p["marks"]) >= 35 for p in group)
    return [len(group), passed, len(group) - passed, rate(passed, len(group)),
            round(sum(sum(p["marks"]) for p in group) / (5 * len(group)), 2)]


def daily(pupils, index):
    return Counter(present=sum(p["attendance"][index] == "P" for p in pupils),
                   absent=sum(p["attendance"][index] == "A" for p in pupils))


def sample_tables(year, pupils, groups, days, chosen):
    blocks = {}
    months, totals = defaultdict(Counter), Counter()
    each = {}
    for index, day in enumerate(days):
        counts = daily(pupils, index)
        months[day[:7]].update(counts)
        totals.update(counts)
        each[day] = attendance(counts)
    trend = [[day, values[3]] for day, values in each.items() if day <= chosen][-14:]
    blocks["monthly"] = table("Attendance by month", "Month|Present|Absent|Excused|Attendance %",
                              [[k] + attendance(v) for k, v in months.items()])
    heads = "Currency|Billed|Collected|Credits|Due|Surplus"
    blocks["totals"] = table("School fees", heads, [charges(pupils)])
    blocks["fees"] = table("Fees by class", "Class|" + heads,
                           [[label] + charges(rows) for label, rows in groups.items()])
    score_heads = "Reports|Pass|Fail|Pass %|Mean %"
    blocks["classes"] = table("Class performance", "Class|" + score_heads,
                              [[label] + stats(rows) for label, rows in groups.items()])
    exam = "Annual" if year == 2025 else "Term assessment"
    blocks["exams"] = table("Exam analysis", "Class|Exam|Date|" + score_heads,
                            [[label, exam, days[-1]] + stats(rows) for label, rows in groups.items()])
    routes = Counter(p["route"] for p in pupils)
    capacity = 80 if year == 2025 else 24
    blocks["buses"] = table("Bus seats", "Route|Bus|Trip|Booked|Seats|Share %",
                            [[f"Route {key}", f"GV-{key}", "To school", n, capacity, rate(n, capacity)]
                             for key, n in sorted(routes.items())], "Sample morning routes only.")
    entrants = [p for p in pupils if year == 2025 or p["number"] != "GV-0001"]
    blocks["admissions"] = table("Applications by stage", "Stage|Count", [["Enrolled", len(entrants)]])
    return blocks, each.get(chosen, [0, 0, 0, None]), attendance(totals), trend, entrants


def sample_detail(detail, pupils, entrants, payments, days, chosen, events):
    if detail == "students":
        return table("Student roll", "Admission|Name|Class|Roll",
                     [[p["number"], p["name"], p["class"], p["roll"]] for p in pupils])
    if detail == "applications":
        return table("Applications", "Number|Applicant|Target class|Stage",
                     [["APP-" + p["number"][3:], p["name"], p["class"], "Enrolled"] for p in entrants])
    if detail == "day":
        idx = days.index(chosen) if chosen in days else None
        return table("Daily attendance", "Student|Class|Roll|Status",
                     [[p["name"], p["class"], p["roll"], "Present" if p["attendance"][idx] == "P" else "Absent"]
                      for p in pupils] if idx is not None else [])
    if detail == "payments":
        return table("Payment history", "Date|Class|Currency|Applied|Student|Receipt",
                     [[r["day"], r["label"], "INR", r["amount"], r["pupil"], r["ref"]] for r in payments])
    if detail == "quizzes":
        return table("Class quizzes", "Class|Quiz|Subject|Day|Maximum|Status",
                     [[label, "Fractions", "Mathematics", days[-3], 20, "Draft"]
                      for label in sorted({p["class"] for p in pupils})],
                     "Sample draft quizzes. Published assessments appear under Results.")
    if detail == "results":
        return table("Published results", "Student|Class|" + "|".join(SUBJECTS) + "|Total / 500|Mean %",
                     [[p["name"], p["class"], *p["marks"], sum(p["marks"]), sum(p["marks"]) / 5] for p in pupils])
    if detail == "teachers":
        return table("Assigned teachers", "Staff no.|Teacher|Subject",
                     [[f"T-{i+1:02}", teacher, SUBJECTS[i]] for i, teacher in enumerate(TEACHERS)])
    if detail == "rides":
        return table("Bus bookings", "Student|Class|Route|Trip",
                     [[p["name"], p["class"], p["route"], "To school"] for p in pupils])
    if detail == "events":
        return table("School events", "Date|Time|Event|Location",
                     [[e["day"], e["time"], e["name"], e["location"]] for e in events])
    if detail == "timetable":
        return table("Sample timetable", "Class|Weekday|Time|Subject|Teacher",
                     [[label, weekday, f"{9 + (key-1) % 4}:00", SUBJECTS[(i + (key-1)//4) % 5],
                       TEACHERS[(i + (key-1)//4) % 5]]
                      for key, label in sorted({(p["section"], p["class"]) for p in pupils})
                      for i, weekday in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"))],
                     "One example period per class each weekday.")
    if detail == "family":
        child = next((p for p in pupils if p["number"] == "GV-0001"), pupils[0])
        return table("Parent portal preview", "Student|Class|Billed (₹)|Paid (₹)|Due (₹)|Attendance %|Result / 500",
                     [[child["name"], child["class"], child["billed"], child["paid"], child["due"],
                       rate(child["attendance"].count("P"), len(days)), sum(child["marks"])]],
                     "Example family view for the selected year. No portal account is created.")
    raise ValidationError("Select a demo report.")


class DemoDashboard(models.AbstractModel):
    _inherit = "school.dashboard"

    @api.model
    def get_demo_dashboard(self, year_id=False, section_id=False, day=False, detail=""):
        """Serve only fictional records. No ORM record lookup is based on a sample ID."""
        self._authorize()
        year = parse_id(year_id) or 2026
        if year not in YEARS or not isinstance(detail, str):
            raise ValidationError("Select a demo year and report.")
        section = parse_id(section_id)
        keys = range(1, 17) if year == 2025 else (16,)
        if section and section not in keys:
            raise ValidationError("Select a section in this demo year.")
        days = demo_days(year)
        chosen = day or days[-1]
        try:
            if date.fromisoformat(chosen).isoformat() != chosen or not days[0] <= chosen <= days[-1]:
                raise ValueError
        except (TypeError, ValueError):
            raise ValidationError("Choose a date within this example.") from None
        pupils = sorted((p for p in sample_roll(year) if not section or p["section"] == section),
                        key=lambda p: (p["section"], p["roll"]))
        groups = defaultdict(list)
        for pupil in pupils:
            groups[pupil["class"]].append(pupil)
        blocks, today, annual, trend, entrants = sample_tables(year, pupils, groups, days, chosen)
        events = demo_events(year)
        paid = sorted((p for p in pupils if p["paid"]), key=lambda p: (p["paid_on"], p["receipt"]), reverse=True)
        payments = [dict(ref=p["receipt"], pupil=p["name"], day=p["paid_on"],
                         label=p["class"], amount=p["paid"]) for p in paid]
        count = len(pupils)
        series = dict(rows=payments[:4], count=sum(p["due"] > 0 for p in pupils),
                      paid=[p["paid"] for p in reversed(paid[:12])],
                      due=[p["due"] for p in pupils if p["billed"]][-12:])
        result = dict(
            demo=True, school="Green Valley International School", username="Mira Shah",
            company=False, manager=False, named=True, can_admit=False,
            years=list(YEARS.items()), year_id=year, year=YEARS[year],
            today=days[-1], day=chosen, start=days[0], end=days[-1],
            section_id=section, section=class_name(section) if section else "All classes",
            sections=[[k, class_name(k)] for k in keys], occupied=len(groups),
            teachers=len(TEACHERS), registered=len(TEACHERS), seats=count,
            students=count, daily=today, annual=annual, trend=trend, performance=stats(pupils),
            roll_history=[round(count * n / 32) for n in range(21, 33)],
            blocks=blocks, payments={"INR": series}, upcoming=events,
            admitted=len(entrants), applications=len(entrants), pending=0, detail=detail,
        )
        if year == 2025:
            result["daily"][3] = round(today[3], 1) if today[3] is not None else None
        if detail:
            result["table"] = blocks.get(detail) or sample_detail(detail, pupils, entrants, payments, days, chosen, events)
        return result

