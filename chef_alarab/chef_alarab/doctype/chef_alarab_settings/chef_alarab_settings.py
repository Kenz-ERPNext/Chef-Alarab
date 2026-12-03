# Copyright (c) 2026, Chef Al Arab and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import cint


class ChefAlarabSettings(Document):
	pass


def assign_enabled() -> bool:
	"""True when items on the Purchase Sheet are assigned to purchase staff. Off (default): every purchase staff
	member sees every item and picks what to buy at the shop."""
	return bool(cint(frappe.db.get_single_value("Chef Alarab Settings", "assign_purchase_staff")))
