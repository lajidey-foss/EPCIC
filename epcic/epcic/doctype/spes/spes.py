# Copyright (c) 2026, Jide Olayinka [Pivotage] and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from epcic.utils.app import get_settings

class Spes(Document):
	def validate(self):
		settings = get_settings()
		self.set_currencies(settings)
		self.guard_if_billed()
		self.validate_items(settings)
		self.calculate()

	def on_trash(self):
		if self.has_active_invoices():
			frappe.throw(_("This sheet has invoices. Cancel or delete them first."))

	# ------------------------------------------------------------------
	def set_currencies(self, settings):
		if not self.currency_usd:
			self.currency_usd = settings.a_currency
		if not self.currency_local:
			self.currency_local = settings.b_currency

	def has_active_invoices(self):
		return bool(
			frappe.db.exists("Sales Invoice", {"entry_sheet": self.name, "docstatus": ["<", 2]})
		)

	def guard_if_billed(self):
		"""The sheet is the source of truth: once billed it cannot change under the invoices."""
		if not self.is_new() and self.has_active_invoices():
			frappe.throw(_("This sheet is already billed. Cancel the invoices before changing it."))

	def validate_items(self, settings):
		if not self.items:
			frappe.throw(_("Add at least one item."))

		tolerance = flt(settings.rounding_tolerance) or 0.05

		for row in self.items:
			if flt(row.qty) <= 0:
				frappe.throw(_("Row {0}: Quantity must be greater than zero.").format(row.idx))

			for fieldname in ("rate_usd", "rate_local", "amount_usd", "amount_local"):
				if flt(row.get(fieldname)) <= 0:
					frappe.throw(
						_("Row {0}: {1} must be greater than zero.").format(row.idx, row.meta.get_label(fieldname))
					)

			# Invoices bill from the RATE. The printed amount is kept for totals and reporting.
			allowed = tolerance + 0.005 * flt(row.qty)
			for rate, amount, label in (
				(row.rate_usd, row.amount_usd, "USD"),
				(row.rate_local, row.amount_local, "NGN"),
			):
				if abs(flt(row.qty) * flt(rate) - flt(amount)) > allowed:
					frappe.msgprint(
						_("Row {0}: Qty x Rate does not match the printed {1} amount. Check the sheet.").format(
							row.idx, label
						),
						indicator="orange",
						alert=True,
					)

	def calculate(self):
		self.total_usd = flt(sum(flt(r.amount_usd) for r in self.items), self.precision("total_usd"))
		self.total_local = flt(sum(flt(r.amount_local) for r in self.items), self.precision("total_local"))

		# The only exchange rate in the system: the one the vendor's sheet implies.
		self.b_conversion_rate = flt(self.total_usd / self.total_local, 9) if flt(self.total_local) else 0
		self.ngn_per_usd = flt(self.total_local / self.total_usd, 6) if flt(self.total_usd) else 0
