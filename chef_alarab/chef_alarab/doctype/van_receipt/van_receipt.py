# Copyright (c) 2026, Chef Al Arab and contributors
# For license information, please see license.txt
"""One van that came to the store: which vehicle, when, and the items with their qty.

The van can come more than once a night. Each Van Receipt adds its qty to the Received Qty of the
day's Daily Purchase Sheet when submitted, and takes it off again when cancelled.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from chef_alarab.chef_alarab.doctype.daily_purchase_sheet.daily_purchase_sheet import uom_factor


class VanReceipt(Document):
	def validate(self):
		sheet = frappe.get_doc("Daily Purchase Sheet", self.daily_purchase_sheet)
		if sheet.docstatus != 1:
			frappe.throw(_("Submit the Daily Purchase Sheet {0} first.").format(sheet.name))
		if not self.received_by:
			self.received_by = frappe.session.user
		self.received_by_name = frappe.utils.get_fullname(self.received_by)

		from chef_alarab.api.staff import item_units

		units = item_units(sheet)
		rows = {d.item_code: d for d in sheet.items}
		seen = set()
		for line in self.items:
			row = rows.get(line.item_code)
			if not row:
				frappe.throw(_("Row #{0}: Item {1} is not in sheet {2}.").format(line.idx, line.item_code, sheet.name))
			if line.item_code in seen:
				frappe.throw(_("Row #{0}: {1} is already in this van. Change that row's qty.").format(line.idx, line.item_code))
			seen.add(line.item_code)
			if flt(line.qty) <= 0:
				frappe.throw(_("Row #{0}: enter the qty of {1}.").format(line.idx, line.item_code))
			line.uom = line.uom or row.uom
			factor = units[line.item_code].get(line.uom)
			if factor is None:
				frappe.throw(_("Row #{0}: {1} is not a unit of item {2}.").format(line.idx, line.uom, line.item_code))
			# Van unit → the sheet's unit (Received Qty) → the item's base unit (shown on the van card).
			line.item_name = row.item_name
			line.sheet_uom = row.uom
			line.sheet_qty = flt(flt(line.qty) * factor, 3)
			line.stock_uom = frappe.get_cached_value("Item", line.item_code, "stock_uom")
			line.stock_qty = flt(line.sheet_qty * uom_factor(line.item_code, row.uom), 3)
		self.total_items = len(self.items)

	def on_submit(self):
		self.update_sheet(1)

	def on_cancel(self):
		self.update_sheet(-1)

	def update_sheet(self, sign):
		"""Add (submit) or take off (cancel) this van's qty on the sheet. The first time an item is received,
		its Purchase Receipt is made, as on the Receive page before."""
		sheet = frappe.get_doc("Daily Purchase Sheet", self.daily_purchase_sheet)
		rows = {d.item_code: d for d in sheet.items}
		for line in self.items:
			row = rows[line.item_code]
			row.received_qty = max(0, flt(flt(row.received_qty) + sign * flt(line.sheet_qty), 3))
		sheet.save()

		if sign > 0 and any(
			rows[d.item_code].is_stock_item and not rows[d.item_code].purchase_receipt for d in self.items
		):
			from chef_alarab.api.accounts import default_warehouse

			if not sheet.set_warehouse and (warehouse := default_warehouse(sheet.company)):
				sheet.db_set("set_warehouse", warehouse, update_modified=False)
			sheet.create_purchase_receipt()
