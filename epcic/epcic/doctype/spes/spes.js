// Copyright (c) 2026, Jide Olayinka [Pivotage] and contributors
// For license information, please see license.txt

frappe.ui.form.on("Spes", {
	setup(frm) {
		frm.set_query("project", () => ({ filters: frm.doc.customer ? { customer: frm.doc.customer } : {} }));
	},

	refresh(frm) {
		if (frm.is_new()) return;

		if (frm.doc.billing_status && frm.doc.billing_status !== "Not Billed") {
			frm.disable_form();
			if (frm.doc.invoice_a) {
				frm.add_custom_button(
					__("Invoice A: {0}", [frm.doc.invoice_a]),
					() => frappe.set_route("Form", "Sales Invoice", frm.doc.invoice_a),
					__("View")
				);
			}
			if (frm.doc.invoice_b) {
				frm.add_custom_button(
					__("Invoice B: {0}", [frm.doc.invoice_b]),
					() => frappe.set_route("Form", "Sales Invoice", frm.doc.invoice_b),
					__("View")
				);
			}
			return;
		}

		if (!frm.is_dirty()) {
			frm.add_custom_button(__("Invoices A and B"), () => open_create_dialog(frm), __("Create"));
			frm.page.set_inner_btn_group_as_primary(__("Create"));
		}
	},
});

frappe.ui.form.on("Spes Details", {
	qty(frm, cdt, cdn) {
		fill_amounts(cdt, cdn);
	},
	rate_usd(frm, cdt, cdn) {
		fill_amounts(cdt, cdn);
	},
	rate_local(frm, cdt, cdn) {
		fill_amounts(cdt, cdn);
	},
});

// Convenience only: pre-fill an empty amount from qty x rate. The printed amount can be typed over it.
function fill_amounts(cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row.qty) return;
	if (row.rate_usd && !row.amount_usd) {
		frappe.model.set_value(cdt, cdn, "amount_usd", flt(row.qty * row.rate_usd, 2));
	}
	if (row.rate_local && !row.amount_local) {
		frappe.model.set_value(cdt, cdn, "amount_local", flt(row.qty * row.rate_local, 2));
	}
}

function open_create_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Create Invoices A and B"),
		fields: [
			{
				fieldname: "posting_date",
				fieldtype: "Date",
				label: __("Posting Date (both invoices)"),
				default: frappe.datetime.get_today(),
				reqd: 1,
			},
			{ fieldname: "scheme_info", fieldtype: "HTML" },
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			dialog.hide();
			frappe.call({
				method: "epcic.api.create_invoice_pair",
				args: { sheet: frm.doc.name, posting_date: values.posting_date },
				freeze: true,
				freeze_message: __("Creating Invoice A and Invoice B..."),
				callback: (r) => {
					if (!r.message) return;
					const link = (name) =>
						`<a href="/app/sales-invoice/${encodeURIComponent(name)}">${frappe.utils.escape_html(name)}</a>`;
					frappe.msgprint({
						title: __("Invoices created"),
						indicator: "green",
						message: `${__("Invoice A")}: ${link(r.message.invoice_a)}<br>${__("Invoice B")}: ${link(r.message.invoice_b)}`,
					});
					frm.reload_doc();
				},
			});
		},
	});

	dialog.fields_dict.posting_date.df.onchange = () => show_scheme(dialog);
	dialog.show();
	show_scheme(dialog);
}

function show_scheme(dialog) {
	const date = dialog.get_value("posting_date");
	const $box = dialog.get_field("scheme_info").$wrapper;
	if (!date) {
		$box.html("");
		return;
	}
	frappe.call({
		method: "epcic.api.get_scheme_preview",
		args: { posting_date: date },
		silent: true,
		callback: (r) => {
			const s = r.message;
			if (!s) return;
			$box.html(
				`<div class="text-muted">${__("Financing scheme in force on this date")}: ` +
					`<b>${frappe.utils.escape_html(s.title || s.name)}</b><br>` +
					`${__("Invoice A")}: ${flt(s.usd_percentage)}% ${__("of the USD rates")}<br>` +
					`${__("Invoice B")}: ${flt(s.local_percentage)}% ${__("of the NGN rates")}</div>`
			);
		},
		error: () => {
			$box.html(`<div class="text-danger">${__("No active financing scheme covers this date.")}</div>`);
		},
	});
}
