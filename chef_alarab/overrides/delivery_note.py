# Copyright (c) 2026, Chef Al Arab and contributors
# For license information, please see license.txt
"""Delivery Note: allow a different UOM than the Sales Order row.

Customer orders BOX-10KG but we may deliver BOX-14KG; the DN must save with the real UOM.
"""

from erpnext.stock.doctype.delivery_note.delivery_note import DeliveryNote as BaseDeliveryNote


class DeliveryNote(BaseDeliveryNote):
	def compare_values(self, ref_doc, fields, doc=None):
		if "Sales Order Item" in ref_doc:
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_values(ref_doc, fields, doc)

	def compare_prev_doc_values(self, prev_doc_detail_map, reference_doctype, reference_name, fields, doc=None):
		# ERPNext 15.127+ checks item rows here instead of in compare_values.
		if reference_doctype in ("Sales Order Item",):
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_prev_doc_values(prev_doc_detail_map, reference_doctype, reference_name, fields, doc)
