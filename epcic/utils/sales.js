


frappe.ui.form.on("Sales Invoice", {
	refresh(frm) {
		const role = frm.doc.invoice_role;
		if (!role) return;

		const other = role === "A" ? "B" : "A";

		frm.dashboard.add_comment(
			__("Invoice {0} of pair {1}: {2}% of the sheet rates. Cancelling this invoice also cancels Invoice {3}.", [
				role,
				frm.doc.bill_group_number || "",
				frm.doc.applied_percentage || "",
				other,
			]),
			role === "A" ? "blue" : "green",
			true
		);

		if (frm.doc.docstatus === 0) {
			lock_paired_draft(frm);
		}
		add_counterpart_button(frm, other);
	},
});

function lock_paired_draft(frm) {
	// Everything comes from the sheet and the scheme: nothing here is typed by hand.
	["customer", "company", "currency", "conversion_rate", "project", "posting_date"].forEach((fieldname) =>
		frm.set_df_property(fieldname, "read_only", 1)
	);

	const grid = frm.fields_dict.items.grid;
	grid.cannot_add_rows = true;
	grid.cannot_delete_rows = true;
	["item_code", "qty", "rate", "uom"].forEach((fieldname) =>
		grid.update_docfield_property(fieldname, "read_only", 1)
	);
	frm.refresh_field("items");
}

function add_counterpart_button(frm, other) {
	if (!frm.doc.bill_group_number) return;

	frappe.db
		.get_value(
			"Sales Invoice",
			{ bill_group_number: frm.doc.bill_group_number, invoice_role: other, docstatus: ["<", 2] },
			"name"
		)
		.then(({ message }) => {
			if (!message || !message.name) return;
			frm.add_custom_button(
				__("Invoice {0}: {1}", [other, message.name]),
				() => frappe.set_route("Form", "Sales Invoice", message.name),
				__("View")
			);
		});
}