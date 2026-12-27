# Smart School | Management dashboard, Odoo 20.0.1.3.1

This is the dashboard component of the eight-add-on Smart School package. See `smart_school_communications/README.md` for installation and upgrade instructions. The dashboard is part of the existing School menu. No external service or demo dataset is needed.

## View demo

Choose **View demo** in the overview banner. The two bundled CSV files under `sample_data` drive this view without a live school, native demo installation or additional dependencies. They are fictional source registers for the dashboard. Do not import them into a real student list. Calendar anchors are 27 December 2026 for 32 pupils and 16 March 2026 for 602 pupils. Dates before each anchor use the supplied attendance registers. Some names may repeat across the two independent examples.

Sample year and class keys are separate from Odoo record IDs. The preview uses a separate read method, summary cards, charts, class and year selection, parent example and detail tables. It omits financial downloads and write actions. The normal school action and toolbar continue to use the live company. Choose **Exit demo** to go back. See `smart_school_communications/docs/Green-Valley-GU.md` for Gujarati instructions.

## Workspace shortcuts

On the live dashboard, the sidebar opens the selected company's students, registers, billing runs, quizzes, exams, published results, timetable, school events and guardian access. The school year and class scope apply when relevant. Guardians are managed across years. The date filter is for the dashboard and report cards. An empty list includes a short setup prompt. Before the first year, creation is hidden for work that needs the year. Reports offer a demo or year setup. Individual bills require School billing. Other dashboard users can open the class summary after the first academic year exists.

The Quizzes shortcut opens short assessments in the existing exam workflow. It sets the Quiz flag on new records. The Exams shortcut lists regular examinations. Both support mark entry, approval, publishing, corrections and reports. Quizzes are excluded from the final exam selector for promotion. Existing assessments remain ordinary exams. The overview and parent results include published assessments of both kinds.

## School setup

School administrators can open the checklist from the dashboard or School → Configuration → School setup. Its eight checks cover an open school year, grades, sections, subjects, teachers, assignments, periods and first enrollment. Each class needs at least one teaching assignment and one period for the two coverage checks. School-wide counts are independent of the selected year. This checklist does not certify every subject, date or accounting policy. See smart_school_communications/docs/OPERATIONS.md for the four sample CSV files.

## School overview

- Open **School → Dashboard** as a Principal or School administrator. Check the active company. The overview appears even without an academic year. A School administrator can click **Create academic year**, save the new year and open **Set up classes**. A Principal can use **Refresh dashboard** once the administrator has saved the year. Reports and year filters become available when a year exists. A normal installation has no example transactions.
- Use the date in the banner or the filter button beside the academic year for a class, reference date, Today and PDF or Excel downloads. Changing years resets the class and bounds the date to that year. Select a currency when the school has invoices in multiple currencies.
- **New admission** opens an application for a registrar in a year accepting applications. **Review applications** opens the filtered list for reviewers and closed years. Access is checked again when the record is saved.
- With a selected year, the four cards open the roll, daily register detail and fee breakdown. Before a year exists they use the same destinations as the sidebar. The small lines show changes in active headcount, attendance by recorded day, payments by posting date and balances grouped by due date. A line needs at least two observations.
- The line chart uses the last 7 or 14 confirmed school dates with present or absent marks through the reference date. Click a point for the corresponding daily report. The fee ring compares allocated payments with allocated payments plus remaining positive balances. The fee card compares payments to billed fees. Credits and other adjustments can make these percentages differ.
- **Recent payments** shows up to four rows in the selected currency. **View all** opens payment history across currencies for the selected section and year. Use the receipt link or the compact PDF button on a small screen for authorized downloads.
- The calendar button adds an event. Set its academic year, local date, school-local time and location. Leave the section blank for the whole year. The overview lists the next four events on or after the reference date. Select an event to edit it, or use **School events** for the full list and archiving. Events are staff records and do not publish notices to families.
- The bell opens operational reminders and upcoming events. **Parent portal** opens Guardian access directly in the active school. In demo mode it opens the sample family report. Guardians sign in to My School using their own accounts. The staff shortcut does not impersonate a guardian.
- **Reports & exports** opens the full report workspace including attendance by month, admissions, class results, exams, teacher assignments and bus routes. Click Dashboard to return. Use Refresh data to reload committed records.
- Choose Excel or PDF in Filters and exports for an aggregate report. Each detail page exports all matching records, including pages beyond the first 40. The Excel overview has one measure per row for filtering. Filter the Report column before summing to avoid adding school totals to class subtotals. Percentages are given in percentage points. The file has no macros. The PDF uses a live QWeb template and WeasyPrint. Each download runs the query again using the selected filters. Changes committed between viewing and downloading can affect totals.
- The dashboard is in English. A separate Gujarati operator guide accompanies this release.

## How the figures are counted

| Area | Basis |
| --- | --- |
| Students and staff | Student placement and teacher assignments valid on the chosen date. A teacher who covers five subjects counts once. The smaller schoolwide figure counts teacher records across years. |
| Attendance | Confirmed daily registers from the class at the time of attendance. The rate is present divided by present plus absent. Excused entries are shown separately. A dash means no eligible observations. Annual and monthly figures use the entire selected academic year. |
| Applications | Current stage grouped by the original target section. First admissions are enrolled applications without an earlier enrollment. A promotion does not create a fresh admission. |
| Fees | Posted school invoices attributed once to the enrollment's last section in this academic year. Collected includes only applied inbound payments and bank statement allocations. Credits display posted reversal amounts. Due and surplus use each bill's remaining balance after linked reversals. Different currencies and separate bills are kept apart. Write-offs or other adjustments may also affect the balance. The daily reference date has no effect on fees. These figures reflect the current ledger. |
| Results | Latest published version per exam. Equal weight per report when averaging percentages. A pass is the published outcome, which accounts for minimum subject marks. The denominator is published reports, including separate exams of the same student. |
| Transport | Active bookings by route and direction on the selected date. With a section selected, the numerator is that section's bookings, and the denominator is the full trip capacity. The school view includes configured routes with zero bookings. |

## Permissions and deployment limits

School administrators and principals can view school and class totals, including those for small classes. Without the additional **School billing** group, payment rows are summarized by class, posting date and currency. Only staff with both management and billing access can see the names and references from readable bills in the payment history or download individual receipts. Receipt links recheck the bill, company and allocation when downloaded. No billing authorization is granted by the dashboard. Native Odoo permissions control all form actions. Store downloads in an approved location.

DM Sans is distributed under the SIL Open Font License. Lucide icon licensing is included alongside the font license in `static/dashboard`. The interface is in English.

Validate the access of multi-role staff, localized accounting settings, fonts, expected data volume and payroll or other customizations on the target host. Large result sets are calculated synchronously. The detail view pages records in the browser. No load capacity is certified. See smart_school_communications/QA.md for release checks.
