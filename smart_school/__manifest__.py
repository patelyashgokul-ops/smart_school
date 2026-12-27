{
    "name": "Smart School - Management Dashboard",
    "summary": "Daily operations, annual performance, fee statistics and filtered PDF and Excel reports",
    "category": "Education",
    "author": "Smart School Project",
    "license": "OPL-1",
    "version": "20.0.1.1.0",
    "depends": ["smart_school_portal", "web"],
    "external_dependencies": {"python": ["weasyprint", "xlsxwriter"]},
    "data": ["security/ir.access.csv", "views/events.xml", "views/dashboard.xml", "views/report.xml"],
    "assets": {
        "web.assets_backend": [
            "smart_school/static/src/dashboard.js",
            "smart_school/static/src/dashboard.xml",
            "smart_school/static/src/dashboard.css",
            "smart_school/static/src/overview.css",
        ],
    },
    "installable": True,
    "application": True,
}
