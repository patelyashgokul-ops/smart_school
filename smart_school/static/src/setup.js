import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { user } from "@web/core/user";

// No record data is cached across screens. Restore only the year of the same school.
let lastSelection;

export class SetupChecklist extends Component {
    static template = "smart_school.SetupChecklist";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actions = useService("action");
        this.state = proxy({ data: null, busy: false });
        const saved = this.props.state?.year ? this.props.state : lastSelection;
        const year = saved?.company === user.activeCompany?.id ? saved.year : this.props.action.context?.school_setup_year;
        lastSelection = null;
        useSetupAction({getLocalState: () => this.selection()});
        onWillStart(() => this.reload(year || false));
    }
    selection() {
        return {year: this.state.data?.year_id, company: this.state.data?.company};
    }
    async reload(year) {
        this.state.busy = true;
        try {
            this.state.data = await this.orm.call("school.dashboard", "get_setup", [], {year_id: year || false});
        } finally {
            this.state.busy = false;
        }
    }
    get steps() {
        const d = this.state.data;
        const year = d.year_id;
        const active = d.state === "open";
        const sections = d.sections;
        const yearLabel = {open:"Open", missing:"Create year", closed:"Closed", planned:"Planned"}[d.state];
        const coverage = n => sections ? n+" / "+sections+(sections === 1 ? " class" : " classes") : "No classes";
        const inYear = [["section_id.year_id", "=", year]];
        return [
            {title:"Academic year", model:"year", ready:active, label:yearLabel, sample:"years",
                help:"Set the dates and required documents. Open the year to admit students."},
            {title:"Grades", model:"grade", ready:d.grades>0, label:d.grades, sample:"grades",
                help:"Add grade names and link each to the next grade for promotion."},
            {title:"Class sections", model:"section", ready:sections>0, label:sections, sample:"sections",
                domain:[["year_id","=",year]], defaults:{default_year_id:year}, blocked:!year,
                help:"Set the section and seat capacity for each grade in this year."},
            {title:"Subjects", model:"subject", ready:d.subjects>0, label:d.subjects, sample:"subjects",
                help:"Add each subject once with a short, unique code."},
            {title:"Teachers", model:"teacher", ready:d.teachers>0, label:d.teachers,
                help:"Give an internal user the Teacher role, then link a staff number."},
            {title:"Teaching assignments", model:"teaching.assignment", ready:sections>0 && d.assigned===sections,
                label:coverage(d.assigned), domain:inYear, blocked:!sections,
                help:"Assign a teacher and subject to each class with start and end dates."},
            {title:"Timetable", model:"slot", ready:sections>0 && d.scheduled===sections,
                label:coverage(d.scheduled), domain:inYear, blocked:!d.assigned,
                help:"Choose the weekly periods and rooms for the teaching assignments."},
            {title:"Admissions", model:"application", ready:d.admitted>0, label:d.admitted+" enrolled",
                domain:[["year_id","=",year]], defaults:{default_start_date:d.start}, blocked:!sections,
                help:"Review applications. A separate principal approves each new admission."},
        ];
    }
    open(step) {
        if (step.blocked || this.state.busy) {
            return;
        }
        lastSelection = this.selection();
        return this.actions.doAction({
            type:"ir.actions.act_window", name:step.title, res_model:"school."+step.model,
            views:[[false,"list"],[false,"form"]],
            domain:[["company_id","=",this.state.data.company], ...(step.domain || [])],
            context:step.defaults || {},
        });
    }
    dashboard() {
        return this.actions.doAction("smart_school.action_dashboard", {
            additionalContext: {school_dashboard_year:this.state.data.year_id},
        });
    }
}

registry.category("actions").add("smart_school.setup", SetupChecklist);
