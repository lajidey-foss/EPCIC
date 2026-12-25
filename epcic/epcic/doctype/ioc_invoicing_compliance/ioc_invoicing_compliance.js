// Copyright (c) 2026, Jide Olayinka [Pivotage] and contributors
// For license information, please see license.txt

frappe.ui.form.on("IOC Invoicing Compliance", {
	refresh(frm) {
		if (frm.is_new()) return;

		frappe.db.count("Sales Invoice", { compliance_rule: frm.doc.name }).then((count) => {
			if (!count) return;
			frm.dashboard.add_comment(
				__(
					"{0} invoice(s) were raised under this scheme, so its percentages and date of commencement are locked. " +
						"To change the split, add a new scheme with a later date of commencement.",
					[count]
				),
				"yellow",
				true
			);
			["usd_percentage", "local_percentage", "effective_from"].forEach((fieldname) =>
				frm.set_df_property(fieldname, "read_only", 1)
			);
		});
	},

	usd_percentage(frm) {
		// Convenience only: both percentages stay explicit fields.
		if (frm.doc.usd_percentage != null && !frm.doc.local_percentage) {
			frm.set_value("local_percentage", 100 - flt(frm.doc.usd_percentage));
		}
	},
});
