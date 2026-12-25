frappe.listview_settings["Spes"] = {
	add_fields: ["billing_status"],
	get_indicator(doc) {
		const colors = { "Not Billed": "orange", Draft: "yellow", Submitted: "green" };
		return [__(doc.billing_status), colors[doc.billing_status] || "gray", "billing_status,=," + doc.billing_status];
	},
};