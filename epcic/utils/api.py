# Copyright (c) 2026, Jide Olayinka [Pivotage] and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, getdate

from utils.app import (
	get_scheme_for_date,
	get_settings,
	mint_base_number,
	refresh_sheet_status,
	split_rate,
)


def _assert_can_invoice():
	settings = get_settings()
	allowed = {"System Manager", "Accounts Manager", settings.invoice_action_role or "Accounts User"}
	if not allowed.intersection(frappe.get_roles()):
		frappe.throw(_("You are not allowed to create paired invoices."), frappe.PermissionError)
	frappe.has_permission("Sales Invoice", "create", throw=True)


@frappe.whitelist()
def get_scheme_preview(posting_date: str) -> dict:
	"""Shown in the dialog so the user sees the split that will be used."""
	frappe.has_permission("Vendor Invoicing Compliance", "read", throw=True)
	rule = get_scheme_for_date(posting_date)
	return {
		"name": rule.name,
		"title": rule.title,
		"usd_percentage": rule.usd_percentage,
		"local_percentage": rule.local_percentage,
		"effective_from": str(rule.effective_from),
	}


def _build_invoice(sheet, role, base_number, posting_date, scheme):
	"""Build (not insert) a draft Sales Invoice, role 'A' (USD) or 'B' (NGN), from the sheet."""
	settings = get_settings()
	is_a = role == "A"
	currency = sheet.currency_usd if is_a else sheet.currency_local
	percentage = flt(scheme.usd_percentage if is_a else scheme.local_percentage)
	conversion_rate = 1 if is_a else flt(sheet.b_conversion_rate)

	si = frappe.new_doc("Sales Invoice")
	si.company = sheet.company
	si.customer = sheet.customer
	#si.project = sheet.project
	# tin_no
	si.ioc_vendor_code = sheet.vendor_code
	si.ioc_po_item_date = sheet.po_itemdate
	si.ioc_sepia_number_date = sheet.sepra_nodate
	si.ioc_invoice_details = sheet.invoice_details
	si.po_no = sheet.po_number
	si.posting_date = posting_date
	si.set_posting_time = 1
	si.currency = currency
	si.conversion_rate = conversion_rate
	si.ignore_pricing_rule = 1
	si.update_stock = 0

	price_list = settings.selling_price_list or frappe.db.get_single_value(
		"Selling Settings", "selling_price_list"
	)
	if price_list:
		si.selling_price_list = price_list

	# The naming series is mandatory on Sales Invoice; the autoname hook replaces the name anyway.
	series_field = frappe.get_meta("Sales Invoice").get_field("naming_series")
	if series_field and not si.get("naming_series"):
		options = [o for o in (series_field.options or "").split("\n") if o]
		si.naming_series = series_field.default or (options[0] if options else None)

	# Pairing fields
	si.invoice_role = role
	si.bill_group_number = base_number
	si.entry_sheet = sheet.name
	si.compliance_rule = scheme.name
	si.applied_percentage = percentage

	for row in sheet.items:
		sheet_rate = flt(row.rate_usd if is_a else row.rate_local)
		sheet_amount = flt(row.amount_usd if is_a else row.amount_local)
		si.append(
			"items",
			{
				"item_code": row.item_code,
				"qty": row.qty,
				"uom": frappe.db.get_value("Item", row.item_code, "stock_uom"),
				"conversion_factor": 1,
				"rate": split_rate(sheet_rate, percentage),
				"discount_percentage": 0,
				"ioc_po_item_no": row.po_item_code,
				"ioc_agreement_service_item": row.agreed_service_item,
				"ioc_sheet_item_row": row.name,
				"ioc_sheet_rate": sheet_rate,
				"ioc_sheet_amount": sheet_amount,
			},
		)

	si.set_missing_values()
	if hasattr(si, "set_taxes"):
		si.set_taxes()
	si.calculate_taxes_and_totals()
	return si


@frappe.whitelist()
def create_invoice_pair(sheet: str, posting_date: str) -> dict:
	"""Create draft Invoice A (USD) and draft Invoice B (NGN) from a sheet, in one transaction."""
	_assert_can_invoice()
	frappe.has_permission("Entry Services Performed", "read", doc=sheet, throw=True)

	# Row lock: two users clicking at the same moment are serialised here.
	frappe.db.get_value("Entry Services Performed", sheet, "name", for_update=True)
	doc = frappe.get_doc("Entry Services Performed", sheet)

	existing = frappe.db.get_value(
		"Sales Invoice", {"entry_sheet": sheet, "docstatus": ["<", 2]}, "name"
	)
	if existing:
		frappe.throw(_("This sheet is already billed ({0}). A sheet is billed once, in full.").format(existing))

	if not doc.items:
		frappe.throw(_("The sheet has no items."))
	if not flt(doc.b_conversion_rate):
		frappe.throw(_("The sheet totals are zero, so the Invoice B conversion rate cannot be derived."))

	company_currency = frappe.get_cached_value("Company", doc.company, "default_currency")
	if company_currency != doc.currency_usd:
		frappe.throw(
			_("Company {0} uses {1} but Invoice A is configured in {2}. The company currency must be the A currency.").format(
				doc.company, company_currency, doc.currency_usd
			)
		)

	posting_date = getdate(posting_date)
	scheme = get_scheme_for_date(posting_date)
	base_number = mint_base_number(posting_date)

	invoice_a = _build_invoice(doc, "A", base_number, posting_date, scheme)
	invoice_b = _build_invoice(doc, "B", base_number, posting_date, scheme)

	frappe.flags.pairing_api = True
	try:
		invoice_a.insert()  # named <base>-A by the autoname hook
		invoice_b.insert()  # named <base>-B
	finally:
		frappe.flags.pairing_api = False

	refresh_sheet_status(sheet)
	return {"base": base_number, "invoice_a": invoice_a.name, "invoice_b": invoice_b.name}