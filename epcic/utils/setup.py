import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


# Item rate fields that must hold more than 2 decimals so that
# qty x rate reproduces "X% of the sheet amount" exactly.
RATE_PRECISION = 6
PRECISION_FIELDS = (
	"rate",
	"base_rate",
	"net_rate",
	"base_net_rate",
	"price_list_rate",
	"base_price_list_rate",
)

CUSTOM_FIELDS = {
	"Sales Invoice": [
		{
			"fieldname": "ioc_scheme_section",
			"label": "IOC SCHEME",
			"fieldtype": "Section Break",
			"insert_after": "po_date",
			"collapsible": 1,
		},
		{
			"bold": 1,
            "fieldname": "ioc_vendor_code",
            "fieldtype": "Data",
            "label": "VENDOR CODE",
            "insert_after": "ioc_scheme_section",
        },
        {
			"fieldname": "ioc_col_break_i",
			"fieldtype": "Column Break",
			"insert_after": "ioc_vendor_code",
		},
		{
			"bold": 1,
            "fieldname": "ioc_po_item_date",
            "fieldtype": "Data",
            "label": "P.O. ITEM/DATE",
            "insert_after": "ioc_col_break_i",
        },
        {
			"fieldname": "ioc_col_break_ii",
			"fieldtype": "Column Break",
			"insert_after": "ioc_po_item_date",
		},
		{
			"bold": 1,
            "fieldname": "ioc_sepia_number_date",
            "fieldtype": "Data",
            "label": "SEPRA NUMBER/DATE",
            "insert_after": "ioc_col_break_ii",
        },
		{
			"fieldname": "ioc_section_break_i",
			"fieldtype": "Section Break",
			"insert_after": "ioc_sepia_number_date",
        },
		{
			"bold": 1,
            "fieldname": "ioc_invoice_details",
            "fieldtype": "Data",
            "label": "SEPRA NUMBER/DATE",
            "insert_after": "ioc_section_break_i",
        },
		{
			"fieldname": "ioc_bill_group_number",
			"label": "Bill Group Number",
			"fieldtype": "Data",
			"insert_after": "ioc_invoice_details",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"in_standard_filter": 1,
		},
		{
			"fieldname": "ioc_pairing_column_break",
			"fieldtype": "Column Break",
			"insert_after": "io_cbill_group_number",
		},
		{
			"fieldname": "ioc_entry_sheet",
			"label": "Entry Services Performed",
			"fieldtype": "Link",
			"options": "Spes",
			"insert_after": "ioc_pairing_column_break",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
		},
		{
			"fieldname": "ioc_compliance_rule",
			"label": "Financing Scheme (Vendor Invoicing Compliance)",
			"fieldtype": "Link",
			"options": "IOC Invoicing Compliance",
			"insert_after": "ioc_entry_sheet",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "ioc_applied_percentage",
			"label": "Percentage of Sheet Rate Billed",
			"fieldtype": "Percent",
			"insert_after": "ioc_compliance_rule",
			"read_only": 1,
			"no_copy": 1,
		},
	],
	"Sales Invoice Item": [
		{
			"fieldname": "ioc_po_item_no",
			"label": "P.O. Item Number",
			"fieldtype": "Data",
			"insert_after": "page_break",
			"no_copy": 1,
		},
		{
			"fieldname": "ioc_agreement_service_item",
			"label": "Agreement Service Item",
			"fieldtype": "Data",
			"insert_after": "ioc_po_item_no",
			"no_copy": 1,
		},
		{
			"fieldname": "ioc_sheet_item_row",
			"label": "Sheet Row",
			"fieldtype": "Data",
			"insert_after": "ioc_agreement_service_item",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "ioc_sheet_rate",
			"label": "Sheet Rate (100%)",
			"fieldtype": "Float",
			"precision": "6",
			"insert_after": "ioc_sheet_item_row",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "ioc_sheet_amount",
			"label": "Sheet Amount (100%)",
			"fieldtype": "Currency",
			"options": "currency",
			"insert_after": "ioc_sheet_rate",
			"read_only": 1,
			"no_copy": 1,
		},
	],
}

def after_install():
	setup_customizations()


def after_migrate():
	setup_customizations()


def setup_customizations():
	create_custom_fields(CUSTOM_FIELDS, update=True)

	for fieldname in PRECISION_FIELDS:
		make_property_setter(
			"Sales Invoice Item", fieldname, "precision", str(RATE_PRECISION), "Select"
		)

	frappe.clear_cache(doctype="Sales Invoice")
	frappe.clear_cache(doctype="Sales Invoice Item")