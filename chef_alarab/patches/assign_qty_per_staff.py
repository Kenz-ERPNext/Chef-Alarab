# Copyright (c) 2026, Chef Al Arab and contributors
"""An item can now be given to several staff, each with a qty (Daily Purchase Sheet Assignment).

Existing sheets: an item with Staff set becomes one staff row for its whole Required Qty. Written straight
to the database, so submitted and billed sheets are not re-validated."""

import frappe
from frappe.utils import flt


def execute():
	for name in frappe.get_all("Daily Purchase Sheet", filters={"docstatus": ("<", 2)}, pluck="name"):
		doc = frappe.get_doc("Daily Purchase Sheet", name)
		have = {a.item_code for a in doc.assignments}
		for row in doc.items:
			if row.assigned_to and row.item_code not in have and flt(row.required_qty) > 0:
				doc.append(
					"assignments",
					{
						"item_code": row.item_code,
						"item_name": row.item_name,
						"uom": row.uom,
						"user": row.assigned_to,
						"user_name": frappe.db.get_value("User", row.assigned_to, "full_name"),
						"qty": flt(row.required_qty, 3),
					},
				).db_insert()
			given = sum(flt(a.qty) for a in doc.assignments if a.item_code == row.item_code)
			row.db_set("assigned_qty", flt(given, 3), update_modified=False)
