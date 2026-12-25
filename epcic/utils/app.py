# Copyright (c) 2026, Jide Olayinka [Pivotage] and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.naming import getseries
from frappe.utils import flt, formatdate, getdate

# Invoice item rates are stored with 6 decimals so "X% of the sheet rate" is kept exactly.
# (25% or 75% of a 2-decimal sheet rate has up to 4 decimals.)
RATE_PRECISION = 6

DEFAULT_NUMBER_FORMAT = "DOC-YYYY-MM-####"
SERIES_KEY_PREFIX = "PAIRED-INVOICE-"
TOKEN_RE = re.compile(r"(YYYY|YY|MM|DD|#+)", re.IGNORECASE)


def get_settings():
	return frappe.get_single("Invoice Pairing Settings")


# --------------------------------------------------------------------------
# Numbering
# --------------------------------------------------------------------------
def render_number(fmt, on_date, counter):
	"""Fill the date tokens and the (already zero-padded) counter into the format."""
	d = getdate(on_date)

	def replace(match):
		token = match.group(1)
		upper = token.upper()
		if upper == "YYYY":
			return f"{d.year:04d}"
		if upper == "YY":
			return f"{d.year % 100:02d}"
		if upper == "MM":
			return f"{d.month:02d}"
		if upper == "DD":
			return f"{d.day:02d}"
		return str(counter)

	return TOKEN_RE.sub(replace, fmt)


def mint_base_number(posting_date):
	"""Return the next shared base number, e.g. DOC-2026-10-0001.

	The counter is kept per calendar YEAR of the posting date, so it restarts every
	January even though the month is part of the number. It runs inside the current
	database transaction: if saving fails, the counter is rolled back too.
	"""
	d = getdate(posting_date)
	fmt = (get_settings().base_number_format or DEFAULT_NUMBER_FORMAT).strip()

	run = re.search(r"#+", fmt)
	if not run:
		frappe.throw(_("Base Number Format in Invoice Pairing Settings needs a counter such as ####."))

	counter = getseries(f"{SERIES_KEY_PREFIX}{d.year}", len(run.group(0)))
	return render_number(fmt, d, counter)


# --------------------------------------------------------------------------
# Financing scheme
# --------------------------------------------------------------------------
def get_scheme_for_date(on_date):
	"""The Vendor Invoicing Compliance record in force on `on_date`."""
	on_date = getdate(on_date)
	rows = frappe.db.sql(
		"""
		SELECT name, title, usd_percentage, local_percentage, effective_from
		FROM `tabVendor Invoicing Compliance`
		WHERE status = 'Active'
		  AND effective_from <= %(d)s
		  AND (effective_to IS NULL OR effective_to >= %(d)s)
		ORDER BY effective_from DESC
		LIMIT 1
		""",
		{"d": on_date},
		as_dict=True,
	)
	if not rows:
		frappe.throw(
			_("No active Vendor Invoicing Compliance (financing scheme) covers {0}.").format(formatdate(on_date))
		)
	return rows[0]


def split_rate(sheet_rate, percentage):
	"""The invoice rate: the scheme percentage of the sheet rate."""
	return flt(flt(sheet_rate) * flt(percentage) / 100, RATE_PRECISION)


# --------------------------------------------------------------------------
# Sheet status
# --------------------------------------------------------------------------
def refresh_sheet_status(sheet_name):
	"""Recompute the invoice links and billing status stored on an Entry Services Performed sheet."""
	if not sheet_name or not frappe.db.exists("Entry Services Performed", sheet_name):
		return

	rows = frappe.get_all(
		"Sales Invoice",
		filters={"entry_sheet": sheet_name, "docstatus": ["<", 2]},
		fields=["name", "invoice_role", "docstatus", "bill_group_number"],
		order_by="creation asc",
	)
	a = next((r for r in rows if r.invoice_role == "A"), None)
	b = next((r for r in rows if r.invoice_role == "B"), None)

	if not a and not b:
		status = "Not Billed"
	elif a and b and a.docstatus == 1 and b.docstatus == 1:
		status = "Submitted"
	else:
		status = "Draft"

	anchor = a or b
	frappe.db.set_value(
		"Entry Services Performed",
		sheet_name,
		{
			"billing_status": status,
			"invoice_a": a.name if a else None,
			"invoice_b": b.name if b else None,
			"bill_group_number": anchor.bill_group_number if anchor else None,
		},
		update_modified=False,
	)