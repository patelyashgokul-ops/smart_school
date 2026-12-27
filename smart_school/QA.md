> Historical component test record. Use smart_school_communications/QA.md for the current combined release and installation checks.

# Smart School 20.0.1.1.0 | Release checks

Local QA on 27 December 2026 used Odoo 20.0-20261227 Community, PostgreSQL 16.2, Python 3.12, WeasyPrint 70.0 and fictional school records. The installed application comprises eight modules.

| Test | Passed | Failures | Errors |
| --- | ---: | ---: | ---: |
| Update all eight modules on a populated test copy | 94 | 0 | 0 |
| Install smart_school_communications and its dependencies on a fresh database | 94 | 0 | 0 |
| Upgrade all eight modules on that new database | 94 | 0 | 0 |

The same 94 checks ran three times. They cover 18 admission, 26 operations, 15 portal, 13 management, 16 communications and 6 new overview scenarios. The overview tests cover section filters and dates for events, staff permissions, attendance gaps and the last 14 dates, payment grouping, receipt access and credit notes.

## Run the suite

Use disposable databases with the standard and custom add-ons paths and the dependencies listed in the combined installation instructions. The test fixtures require a chart with an income account, a bank journal and a manual inbound payment method. They create fictional accounts. Keep them out of production.

```sh
TAGS="/smart_school_core:TestSchoolAdmission,/smart_school_operations:TestOperations,/smart_school_portal:TestFamilyPortal,/smart_school:TestDashboard,/smart_school_communications:TestCommunications,/smart_school:TestOverview"
MODS="smart_school_core,smart_school_academics,smart_school_services,smart_school_fees,smart_school_operations,smart_school_portal,smart_school,smart_school_communications"
odoo -d school_test_09 -i smart_school_communications --test-tags "$TAGS" --stop-after-init
odoo -d school_test_09 -u "$MODS" --test-tags "$TAGS" --stop-after-init
```

## Browser verification

In a separate copy of the earlier populated test school, both changed modules were upgraded together. A browser signed in to the running Odoo server as a school administrator with billing access and then as a principal without that access.

- The updated dashboard opened at /odoo/school-dashboard. The desktop and mobile layouts were checked in Chromium between 320 and 1440 CSS pixels. The mobile navigation drawer, class and date controls, 7/14-day switch and chart point actions worked.
- A selected class and date were used for PDF and Excel downloads. A payment receipt was downloaded as a PDF. Payment history displayed nine records. The principal saw grouped payments without receipt links or student names in those rows.
- The admission, event creation and existing event forms opened. The timetable, event list, guardian access and principal's application list were reachable. The previous academic year remained selected when returning from the three sidebar lists.
- The earlier year for a promoted student showed INR 20,000 allocated and INR 10,000 outstanding. Its school reports showed 92% attendance and an 88% result.
- The screenshots use an isolated demo with a simulated school, 32 students in the later year, 14 attendance dates and nine payments. A normal installation does not seed these figures.

These checks cover the supplied Community version and simulated browser widths. Enterprise, physical devices, large-scale performance, migrations from other major versions and deployment on a particular school server were outside this test. Validate settings, role combinations and the actual accounting workflow on a restored staging copy before deployment.
