# Copyright (c) 2026, Jide Olayinka [Pivotage] and contributors
# For license information, please see license.txt

import frappe

import re
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate
from epcic.utils.app import render_number



class EPCICSettings(Document):
    def	validate(self):
        if self.a_currency == self.b_currency:
            frappe.throw(_("Invoice A and Invoice B must use different currencies."))
            
        if not 0 <= flt(self.rounding_tolerance) <= 1:
            frappe.throw(_("Sheet Rounding Tolerance must be between 0 and 1."))

		
	#pass

    def validate_number_format(self): 
        fmt = (self.base_number_format or "").strip()
        self.base_number_format = fmt
        runs = re.findall(r"#+", fmt)
        if len(runs) != 1 or len(runs[0]) < 3:
            frappe.throw(_("The format needs exactly one counter of 3 or more # characters, for example ####."))
        if not re.search(r"YYYY|YY", fmt, re.IGNORECASE):
            frappe.throw(
				_("The format needs a year token (YYYY or YY): the counter restarts every year, so the year keeps numbers unique.")
			)
        sample = render_number(fmt, nowdate(), "1".zfill(len(runs[0])))
        if not re.fullmatch(r"[A-Za-z0-9._-]+", sample):
            frappe.throw(_("The format may only produce letters, digits, dots, hyphens and underscores."))
        self.number_preview = f"{sample}-A  /  {sample}-B"
