# Copyright (c) 2026, Chef Al Arab and contributors
# For license information, please see license.txt
"""Purchase Receipt: allow a different UOM than the Purchase Order row.

We may order BOX-10KG but receive BOX-14KG; the PR must save with the real UOM.
"""

from erpnext.stock.doctype.purchase_receipt.purchase_receipt import PurchaseReceipt as BasePurchaseReceipt


class PurchaseReceipt(BasePurchaseReceipt):
	def compare_values(self, ref_doc, fields, doc=None):
		if "Purchase Order Item" in ref_doc:
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_values(ref_doc, fields, doc)

	def compare_prev_doc_values(self, prev_doc_detail_map, reference_doctype, reference_name, fields, doc=None):
		# ERPNext 15.127+ checks item rows here instead of in compare_values.
		if reference_doctype in ("Purchase Order Item",):
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_prev_doc_values(prev_doc_detail_map, reference_doctype, reference_name, fields, doc)
