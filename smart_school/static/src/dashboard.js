import { Component, markup, onWillStart, proxy, signal, useProps } from "@odoo/owl";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";

import { user } from "@web/core/user";

// Browser Back can recreate a main client action without its Odoo breadcrumb state.
// Keep only display filters for the next return in this tab, never school records.
let returnView = null;

export class Dashboard extends Component {
    static template = "smart_school.Dashboard";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.scroller = signal.ref();
        this.pageSize = 40;
        const cached = returnView?.company === user.activeCompany?.id ? returnView : null;
        returnView = null;
        const targetYear = this.props.action.context?.school_dashboard_year;
        const prev = targetYear ? { filters: { year_id: targetYear } } :
            (this.props.state?.filters ? this.props.state : cached || {});
        this.state = proxy({data: null, busy: false, page: 0, report: false,
            panel: "", period: prev.period || 7, currency: prev.currency || ""});
        useSetupAction({getLocalState: () => this.viewOptions()});
        onWillStart(() => this.load(prev.filters || {}));
    }
    viewOptions() {
        if (this.state.data?.demo) {
            return this.schoolOptions || {};
        }
        return {
            company: this.state.data?.company, filters: this.filters(),
            period: this.state.period, currency: this.state.currency,
        };
    }
    filters() {
        const d = this.state.data;
        return d && d.year_id ? {
            year_id: d.year_id, section_id: d.section_id, day: d.day, detail: d.detail,
        } : {};
    }
    async switchDemo() {
        if (this.state.busy) {
            return;
        }
        const showDemo = !this.state.data.demo;
        if (showDemo) {
            this.schoolOptions = this.viewOptions();
        }
        const options = showDemo ? {} : this.schoolOptions || {};
        await this.load(options.filters || {}, showDemo);
        this.state.period = options.period || 7;
        if (this.state.data.payments[options.currency]) {
            this.state.currency = options.currency;
        }
        this.state.report = false;
        this.state.panel = "";
        this.scroller()?.scrollTo(0, 0);
    }
    demoPage(name) {
        this.state.panel = "";
        return this.load({detail: name});
    }
    async load(change = {}, demo = Boolean(this.state.data?.demo)) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const method = demo ? "get_demo_dashboard" : "get_dashboard";
            const filters = demo === Boolean(this.state.data?.demo) ? this.filters() : {};
            const d = await this.orm.call("school.dashboard", method, [], {...filters, ...change});
            if (!d.year_id) {
                this.state.report = false;
                this.state.panel = "";
            }
            this.state.data = d;
            if (!d.payments?.[this.state.currency]) {
                this.state.currency = d.blocks?.totals.rows[0]?.[0] || "";
            }
            this.state.page = 0;
        } finally {
            this.state.busy = false;
        }
    }
    createYear() {
        const d = this.state.data;
        if (!d.manager || d.year_id || this.state.busy) {
            return;
        }
        this.state.panel = "";
        return this.action.doAction({
            type: "ir.actions.act_window", name: "Create academic year",
            res_model: "school.year", views: [[false, "form"]], target: "new",
            context: {default_company_id: d.company},
        }, {onClose: () => this.overview()});
    }
    openSetup() {
        if (this.state.data.demo) {
            return;
        }
        this.state.panel = "";
        return this.action.doAction("smart_school.action_setup_checklist", {
            additionalContext: {school_setup_year: this.state.data.year_id},
        });
    }
    changeYear(ev) {
        return this.load({year_id: Number(ev.target.value), section_id: 0, day: false});
    }
    changeSection(ev) {
        return this.load({section_id: Number(ev.target.value)});
    }
    changeDay(ev) {
        if (ev.target.value && ev.target.validity.valid) {
            return this.load({day: ev.target.value});
        }
        ev.target.value = this.state.data.day;
    }
    toggle(name) {
        this.state.panel = this.state.panel === name ? "" : name;
        if (this.state.panel && name !== "nav") {
            this.scroller()?.scrollTo(0, 0);
        }
    }
    openReport() {
        if (!this.state.data.year_id) {
            return this.toggle("reports");
        }
        this.state.panel = "";
        this.state.report = true;
    }
    async overview() {
        this.scroller()?.scrollTo(0, 0);
        this.state.report = false;
        this.state.panel = "";
        await this.load({detail: ""});
    }
    select(ev) {
        const detail = ev.currentTarget.dataset.report || "";
        if (!this.state.data.year_id) {
            return this.workspace(detail);
        }
        this.state.panel = "";
        return this.load({detail});
    }
    // The sidebar opens work lists. Only the cards need a reporting date.
    // Never send a fictional year, class or pupil to an Odoo business action.
    workspace(key) {
        const d = this.state.data;
        if (d.demo) {
            return this.demoPage(key);
        }
        const scope = (path) => d.section_id ? [[path, "=", d.section_id]] :
            d.year_id ? [[path + ".year_id", "=", d.year_id]] : [];
        const context = d.year_id ? {default_day: d.day} : {};
        const year = d.year_id ? [["year_id", "=", d.year_id]] : [];
        switch (key) {
            case "students":
                return this.openWindow("school.student", "Students",
                    d.section_id ? [["placement_ids.section_id", "=", d.section_id]] :
                        d.year_id ? [["enrollment_ids.year_id", "=", d.year_id]] : [],
                    {}, "Confirm an admission to add the first student to this list.");
            case "day":
                return this.openWindow("school.register", "Attendance registers", scope("section_id"),
                    context, "Create a register for a scheduled class to start recording attendance.");
            case "fees":
                if (!d.named) {
                    if (d.year_id) {
                        this.state.panel = "";
                        return this.load({detail: "fees"});
                    }
                    return this.toggle("fees");
                }
                return this.openWindow("school.billing.run", "Student fees", scope("enrollment_id.section_id"),
                    {}, "Billing runs appear here after you choose a fee plan and an enrollment.");
            case "quizzes":
            case "exams": {
                const quiz = key === "quizzes";
                return this.openWindow("school.exam", quiz ? "Quizzes" : "Exams",
                    [...scope("section_id"), ["is_quiz", "=", quiz]],
                    {...context, default_is_quiz: quiz, fixed_assessment_type: true,
                        ...(d.section_id ? {default_section_id: d.section_id} : {})},
                    quiz ? "Create a short assessment for a class and choose the subjects and marks." :
                        "Create an exam for a class and add the subjects to assess.");
            }
            case "results":
                return this.openWindow("school.result", "Published results", scope("exam_id.section_id"),
                    {}, "Results appear after a principal publishes a marked assessment.");
            case "timetable":
                return this.openWindow("school.slot", "Timetable", scope("section_id"),
                    {}, "Set up teaching assignments before adding class periods.");
            case "events":
                return this.openWindow("school.event", "School events",
                    d.section_id ? [...year, ["section_id", "in", [d.section_id, false]]] : year,
                    d.year_id ? this.eventContext() : {}, "Add an event for a class or the whole school.");
            case "family":
                return this.openWindow("school.guardian.link", "Parent portal · Guardian access",
                    [], {}, "Link guardians to students here. Guardians sign in to My School with their own accounts.");
        }
    }
    async previewReport(key) {
        if (this.state.busy) {
            return;
        }
        await this.switchDemo();
        if (this.state.data.demo) {
            return key === "fees" ? this.demoPage("fees") : this.openReport();
        }
    }
    point(day) {
        this.state.panel = "";
        return this.load({detail: "day", day});
    }
    openWindow(model, title, extra = [], context = {}, hint = "") {
        if (this.state.data.demo) {
            return;
        }
        const d = this.state.data;
        this.state.panel = "";
        returnView = this.viewOptions();
        // All help text comes from the fixed workspace labels above.
        const needsYear = !d.year_id && model !== "school.guardian.link";
        const setup = d.manager ? "Create an academic year from School → Dashboard." :
            "Ask your school administrator to create an academic year.";
        const help = hint ? `<p class="o_view_nocontent_smiling_face">${title}</p><p>${hint}</p>` +
            (needsYear ? `<p>${setup}</p>` : "") : "";
        return this.action.doAction({
            type: "ir.actions.act_window", name: title, res_model: model,
            views: [[false, "list"], [false, "form"]],
            domain: [["company_id", "=", d.company], ...extra], help: markup(help),
            context: {...context, default_company_id: d.company,
                ...(needsYear ? {create: false} : {})},
        });
    }
    eventContext() {
        const d = this.state.data;
        return {default_year_id: d.year_id, default_section_id: d.section_id || false, default_day: d.day};
    }
    editEvent(id = false) {
        if (this.state.data.demo) {
            return this.demoPage("events");
        }
        this.state.panel = "";
        return this.action.doAction({
            type: "ir.actions.act_window", name: id ? "School event" : "New event",
            res_model: "school.event", views: [[false, "form"]], target: "new",
            res_id: id, context: this.eventContext(),
        }, {onClose: () => this.load()});
    }
    admission() {
        if (this.state.data.demo) {
            return this.demoPage("applications");
        }
        const d = this.state.data;
        if (!d.can_admit) {
            return this.openWindow("school.application", "Applications", d.section_id ?
                [["target_section_id", "=", d.section_id]] : [["year_id", "=", d.year_id]]);
        }
        const context = {default_start_date: d.day};
        if (d.section_id) {
            context.default_target_section_id = d.section_id;
        }
        return this.action.doAction({
            type: "ir.actions.act_window", name: "New admission", res_model: "school.application",
            views: [[false, "form"]], target: "new", context,
        }, {onClose: () => this.load()});
    }
    url(kind) {
        return "/school/management/" + kind + "?" + new URLSearchParams({
            company_id: this.state.data.company, ...this.filters(),
        });
    }
    get rows() {
        const offset = this.state.page * this.pageSize;
        return this.state.data.table.rows.slice(offset, offset + this.pageSize);
    }
    fmt(value) {
        if (value === null || value === undefined) {
            return "—";
        }
        return typeof value === "number" ? value.toLocaleString("en-IN", {maximumFractionDigits: 4}) : value;
    }
    formatDay(ymd, fmt = "long") {
        const types = {short: {day:"numeric", month:"short"}, month:{month:"short"},
            full:{day:"numeric", month:"short", year:"numeric"},
            long:{weekday:"long", day:"numeric", month:"long", year:"numeric"}};
        return new Date(ymd+"T12:00:00").toLocaleDateString("en-GB", types[fmt]);
    }
    month(ym) {
        return new Date(ym + "-01T12:00:00").toLocaleDateString("en-GB", {month:"short", year:"2-digit"});
    }
    pct(value) {
        return value === null ? "—" : this.fmt(value) + "%";
    }
    width(value) {
        return "width:" + Math.min(100, Math.max(0, value || 0)) + "%";
    }
    money(value, code) {
        return (code === "INR" ? "₹" : code + " ") + this.fmt(value);
    }
    initials(name) {
        return name.trim().split(/\s+/).slice(0, 2).map(w => w[0]).join("").toUpperCase();
    }
    get fees() {
        const d = this.state.data;
        const code = this.state.currency;
        const values = d.blocks.totals.rows.find(row => row[0] === code);
        if (!values) {
            return {paid:"—", due:"—", share:"—", style:"--pct:0%;--gold:#eaf0ef", rows:[],
                billed:"No posted bills", open:"No posted bills", payments:[], debts:[]};
        }
        const [, billed, paid, credits, due, surplus] = values;
        const info = d.payments[code];
        const pct = paid + due ? this.pct(Math.round(1000 * paid / (paid + due)) / 10) : "—";
        return {
            paid:this.money(paid,code), due:this.money(due,code), share:pct,
            billed: billed ? this.pct(Math.round(1000 * paid / billed) / 10) + " of billed fees" : "No billed fees",
            open:info.count + (info.count === 1 ? " open invoice" : " open invoices"),
            style:paid + due ? "--pct:" + pct : "--pct:0%;--gold:#eaf0ef",
            payments:info.paid, debts:info.due, rows:info.rows, adjusted: Boolean(credits || surplus || Math.abs(paid+due-billed)>0.001),
        };
    }
    get alerts() {
        const d = this.state.data;
        const entries = [];
        if (!d.daily.slice(0,3).some(Boolean) && d.students) {
            entries.push({message:"No confirmed attendance on " + this.formatDay(d.day,"short"), report:"day"});
        }
        if (d.pending) {
            entries.push({message:"Open applications · " + d.pending, report:"applications"});
        }
        for (const row of d.blocks.totals.rows) {
            if (row[4]) {
                entries.push({message:"Fees outstanding · " + this.money(row[4], row[0]), report:"fees"});
            }
        }
        return entries;
    }
    spark(values) {
        if (!values || values.length < 2) {
            return "";
        }
        const min = Math.min(...values);
        const max = Math.max(...values);
        return values.map((value,i) => (i ? "L" : "M") + (88*i/(values.length-1)) + " " +
            (min === max ? 21 : 34-28*(value-min)/(max-min))).join(" ");
    }
    get chart() {
        const rows = this.state.data.trend.slice(-this.state.period);
        const min = rows.some(r => r[1] < 80) ? 0 : 80;
        const pts = rows.map(([day,pct],i) => ({
            x:rows.length === 1 ? 250 : 4 + i * 492 / (rows.length-1),
            y:6 + (100-pct)*180/(100-min), day, pct, label:this.formatDay(day,"short"),
            show: rows.length < 8 || i === 0 || i === rows.length-1 || (i % 2 === 0 && i < rows.length-2),
        }));
        const line = pts.map(({x,y},i) => {
            if (!i) {
                return "M"+x+" "+y;
            }
            const prev = pts[i-1];
            const m = (x-prev.x)*0.47;
            return "C"+(prev.x+m)+" "+prev.y+" "+(x-m)+" "+y+" "+x+" "+y;
        }).join(" ");
        return {pts, line, axis:min ? [100,95,90,85,80] : [100,75,50,25,0]};
    }
}

registry.category("actions").add("smart_school.dashboard", Dashboard);
