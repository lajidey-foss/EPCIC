# Copyright (c) 2026, Jide Olayinka [Pivotage] and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, getdate

DOCTYPE = "Vendor Invoicing Compliance"
LOCKED_WHEN_USED = ("usd_percentage", "local_percentage", "effective_from")


class IOCInvoicingCompliance(Document):
	""" holds the percentage of the invoice that is in USD and local currency, and the date from which it is effective. """
	# pass
	def validate(self):
		self.validate_percentages()
		self.validate_dates()
		self.guard_used_scheme()

	def on_update(self):
		self.close_previous_scheme()

	def on_trash(self):
		if self.used_by_invoices():
			frappe.throw(_("Invoices already use this scheme, so it cannot be deleted. Set it to Retired instead."))

	def validate_percentages(self):
		usd, local = flt(self.usd_percentage), flt(self.local_percentage)

		if not (0 < usd <= 100 and 0 < local <= 100):
			frappe.throw(_("Both percentages must be above 0 and at most 100."))

		if flt(usd + local, 6) != 100:
			frappe.throw(_("Invoice A % and Invoice B % must total 100 (currently {0}).").format(usd + local))

	def validate_dates(self):
		if self.status != "Active":
			return

		others = {"status": "Active", "name": ["!=", self.name or ""]}

		same_day = frappe.db.get_value(DOCTYPE, {**others, "effective_from": self.effective_from}, "name")
		if same_day:
			frappe.throw(_("Scheme {0} already starts on that date.").format(same_day))

		if self.is_new():
			later = frappe.db.get_value(
				DOCTYPE,
				{**others, "effective_from": [">", self.effective_from]},
				["name", "effective_from"],
				as_dict=True,
			)
			if later:
				frappe.throw(
					_("A new scheme must start after the latest existing one ({0}, from {1}).").format(
						later.name, later.effective_from
					)
				)

	def guard_used_scheme(self):
		"""Once invoices were raised under a scheme, its terms are frozen."""
		if self.is_new() or not self.used_by_invoices():
			return
		for fieldname in LOCKED_WHEN_USED:
			if self.has_value_changed(fieldname):
				frappe.throw(
					_("Invoices already use this scheme, so {0} cannot change. Add a new scheme instead.").format(
						self.meta.get_label(fieldname)
					)
				)

	def close_previous_scheme(self):
		"""Give the previous scheme an end date of the day before this one starts."""
		if self.status != "Active":
			return
		previous = frappe.get_all(
			DOCTYPE,
			filters={"status": "Active", "name": ["!=", self.name], "effective_from": ["<", self.effective_from]},
			fields=["name"],
			order_by="effective_from desc",
			limit=1,
		)
		if previous:
			frappe.db.set_value(
				DOCTYPE,
				previous[0].name,
				"effective_to",
				add_days(getdate(self.effective_from), -1),
				update_modified=False,
			)

	def used_by_invoices(self):
		if not frappe.db.has_column("Sales Invoice", "compliance_rule"):
			return False
		return bool(frappe.db.exists("Sales Invoice", {"compliance_rule": self.name}))
