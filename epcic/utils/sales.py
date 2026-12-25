import frappe
from frappe import _
from frappe.utils import flt
from utils.app import RATE_PRECISION, get_settings, refresh_sheet_status, split_rate

ROLE_A = "A"
ROLE_B = "B"

# Cannot change once the invoice exists.
PROTECTED_FIELDS = (
	"invoice_role",
	"bill_group_number",
	"entry_sheet",
	"compliance_rule",
	"applied_percentage",
	"posting_date",
	"customer",
	"company",
	"currency",
)


def _get_counterpart(doc):
	"""The other invoice of the pair (not cancelled), or None."""
	other_role = ROLE_B if doc.get("invoice_role") == ROLE_A else ROLE_A
	return frappe.db.get_value(
		"Sales Invoice",
		{
			"bill_group_number": doc.get("bill_group_number"),
			"invoice_role": other_role,
			"docstatus": ["<", 2],
			"name": ["!=", doc.name or ""],
		},
		["name", "docstatus"],
		as_dict=True,
	)

# --------------------------------------------------------------------------
# Naming
# --------------------------------------------------------------------------
def autoname(doc, method=None):
	"""<base number>-A or <base number>-B. The base number is minted once, by the API."""
	role = doc.get("invoice_role")
	if not role:
		return
	if role not in (ROLE_A, ROLE_B):
		frappe.throw(_("Invoice Role must be A or B."))
	if not doc.get("bill_group_number"):
		frappe.throw(_("Paired invoices are created from an Entry Services Performed sheet only."))
	doc.name = f"{doc.bill_group_number}-{role}"


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
def before_validate(doc, method=None):
	# Paired invoices cannot be amended: copying drops the pairing fields and the pair would break.
	if doc.get("amended_from") and frappe.db.get_value("Sales Invoice", doc.amended_from, "invoice_role"):
		frappe.throw(
			_(
				"Paired invoices cannot be amended. Cancel the pair and create it again "
				"from the Entry Services Performed sheet."
			)
		)

	# Invoice B always uses the conversion rate derived from the sheet, never a market rate.
	if doc.get("invoice_role") == ROLE_B and doc.docstatus == 0 and doc.get("entry_sheet"):
		rate = frappe.db.get_value("Entry Services Performed", doc.entry_sheet, "b_conversion_rate")
		if flt(rate):
			doc.conversion_rate = flt(rate)


def validate(doc, method=None):
	role = doc.get("invoice_role")

	if not role:
		if doc.get("entry_sheet") or doc.get("bill_group_number") or doc.get("compliance_rule"):
			frappe.throw(_("Invoice Role is required on an invoice linked to an Entry Services Performed sheet."))
		return

	if role not in (ROLE_A, ROLE_B):
		frappe.throw(_("Invoice Role must be A or B."))

	if doc.is_new() and not frappe.flags.pairing_api:
		frappe.throw(_("Paired invoices are created from an Entry Services Performed sheet only."))

	if not doc.is_new():
		for fieldname in PROTECTED_FIELDS:
			if doc.has_value_changed(fieldname):
				frappe.throw(
					_("{0} cannot be changed on a paired invoice.").format(doc.meta.get_label(fieldname))
				)

	sheet = frappe.get_doc("Entry Services Performed", doc.entry_sheet)

	_validate_header(doc, sheet, role)
	_validate_uniqueness(doc, role)
	_validate_items(doc, sheet, role)
	_validate_pair(doc)


def _validate_header(doc, sheet, role):
	if doc.customer != sheet.customer:
		frappe.throw(_("Customer must match the sheet ({0}).").format(sheet.customer))
	if doc.company != sheet.company:
		frappe.throw(_("Company must match the sheet ({0}).").format(sheet.company))
	if sheet.project and doc.project != sheet.project:
		frappe.throw(_("Project must match the sheet ({0}).").format(sheet.project))

	expected_currency = sheet.currency_usd if role == ROLE_A else sheet.currency_local
	if doc.currency != expected_currency:
		frappe.throw(_("Invoice {0} must be in {1}.").format(role, expected_currency))

	if role == ROLE_B and abs(flt(doc.conversion_rate) - flt(sheet.b_conversion_rate)) > 1e-9:
		frappe.throw(
			_("Invoice B must use the conversion rate derived from the sheet ({0}).").format(
				sheet.b_conversion_rate
			)
		)

	if flt(doc.discount_amount) or flt(doc.get("additional_discount_percentage")):
		frappe.throw(_("Paired invoices cannot carry an additional discount."))

	# The percentage must be the one in the financing scheme record the invoice points to.
	scheme = frappe.db.get_value(
		"Vendor Invoicing Compliance",
		doc.compliance_rule,
		["usd_percentage", "local_percentage"],
		as_dict=True,
	)
	expected_pct = flt(scheme.usd_percentage if role == ROLE_A else scheme.local_percentage) if scheme else None
	if expected_pct is None or abs(flt(doc.applied_percentage) - expected_pct) > 1e-9:
		frappe.throw(_("The percentage on this invoice does not match its financing scheme."))


def _validate_uniqueness(doc, role):
	duplicate = frappe.db.get_value(
		"Sales Invoice",
		{
			"entry_sheet": doc.entry_sheet,
			"invoice_role": role,
			"docstatus": ["<", 2],
			"name": ["!=", doc.name or ""],
		},
		"name",
	)
	if duplicate:
		frappe.throw(
			_("{0} is already Invoice {1} for this sheet. A sheet has one A and one B.").format(duplicate, role)
		)


def _validate_items(doc, sheet, role):
	pct = flt(doc.applied_percentage)
	sheet_rows = {r.name: r for r in sheet.items}
	seen = set()

	for item in doc.items:
		source = sheet_rows.get(item.get("sheet_item_row"))
		if not source:
			frappe.throw(_("Row {0} is not linked to a line of the sheet.").format(item.idx))
		if item.sheet_item_row in seen:
			frappe.throw(_("Row {0}: this sheet line appears twice.").format(item.idx))
		seen.add(item.sheet_item_row)

		if item.item_code != source.item_code or abs(flt(item.qty) - flt(source.qty)) > 1e-6:
			frappe.throw(_("Row {0}: item and quantity must match the sheet.").format(item.idx))

		sheet_rate = flt(source.rate_usd if role == ROLE_A else source.rate_local)
		expected = split_rate(sheet_rate, pct)
		if abs(flt(item.rate) - expected) > 10 ** -RATE_PRECISION:
			frappe.throw(
				_(
					"Row {0}: rate {1} must be {2}% of the sheet rate ({3}). "
					"If the rate looks rounded, check that bench migrate applied the 6-decimal rate precision."
				).format(item.idx, item.rate, pct, expected)
			)

	if len(seen) != len(sheet_rows):
		frappe.throw(_("The invoice must contain every line of the sheet, and only those."))


def _validate_pair(doc):
	other = _get_counterpart(doc)
	if not other:
		return
	other_doc = frappe.db.get_value(
		"Sales Invoice",
		other.name,
		["posting_date", "customer", "company", "entry_sheet", "compliance_rule"],
		as_dict=True,
	)
	if (
		other_doc.posting_date != doc.posting_date
		or other_doc.customer != doc.customer
		or other_doc.company != doc.company
		or other_doc.entry_sheet != doc.entry_sheet
		or other_doc.compliance_rule != doc.compliance_rule
	):
		frappe.throw(_("Invoice A and Invoice B must share posting date, customer, company, sheet and scheme."))


# --------------------------------------------------------------------------
# Lifecycle
# --------------------------------------------------------------------------
def after_insert(doc, method=None):
	if doc.get("invoice_role"):
		refresh_sheet_status(doc.get("entry_sheet"))


def before_submit(doc, method=None):
	if doc.get("invoice_role") and not _get_counterpart(doc):
		frappe.throw(_("The paired invoice is missing, so this invoice cannot be submitted."))


def on_submit(doc, method=None):
	if not doc.get("invoice_role"):
		return

	# Submitting one submits the other in the same transaction (unless switched off in settings).
	if get_settings().submit_pair_together and not frappe.flags.pair_submitting:
		other = _get_counterpart(doc)
		if other and other.docstatus == 0:
			frappe.flags.pair_submitting = True
			try:
				frappe.get_doc("Sales Invoice", other.name).submit()
			finally:
				frappe.flags.pair_submitting = False

	refresh_sheet_status(doc.get("entry_sheet"))


def on_cancel(doc, method=None):
	if not doc.get("invoice_role"):
		return

	# Cancelling one cancels the other. If the partner cannot be cancelled (for example it has
	# a payment against it), the whole cancel is rolled back with that error.
	if not frappe.flags.pair_cancelling:
		other = _get_counterpart(doc)
		if other and other.docstatus == 1:
			frappe.flags.pair_cancelling = True
			try:
				frappe.get_doc("Sales Invoice", other.name).cancel()
			finally:
				frappe.flags.pair_cancelling = False

	refresh_sheet_status(doc.get("entry_sheet"))


def on_trash(doc, method=None):
	"""Deleting a draft deletes its draft partner, so the sheet can be billed again."""
	if not doc.get("invoice_role") or frappe.flags.pair_deleting:
		return
	other = _get_counterpart(doc)
	if other and other.docstatus == 0:
		frappe.flags.pair_deleting = True
		try:
			frappe.delete_doc("Sales Invoice", other.name)
		finally:
			frappe.flags.pair_deleting = False


def after_delete(doc, method=None):
	if doc.get("invoice_role"):
		refresh_sheet_status(doc.get("entry_sheet"))