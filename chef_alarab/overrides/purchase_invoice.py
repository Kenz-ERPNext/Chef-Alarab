# Copyright (c) 2026, Chef Al Arab and contributors
# For license information, please see license.txt
"""Purchase Invoice: allow a different UOM than the Purchase Order / Purchase Receipt row.

We may order BOX-10KG but receive and bill BOX-14KG; the PI must save with the real UOM.
"""

try:
	# kenz_trading also overrides Purchase Invoice (VAT rounding); keep its behaviour.
	from kenz_trading.overrides.purchase_invoice_override import CustomPurchaseInvoice as BaseInvoice
except ImportError:
	from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import PurchaseInvoice as BaseInvoice


class PurchaseInvoice(BaseInvoice):
	def compare_values(self, ref_doc, fields, doc=None):
		if "Purchase Order Item" in ref_doc or "Purchase Receipt Item" in ref_doc:
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_values(ref_doc, fields, doc)

	def compare_prev_doc_values(self, prev_doc_detail_map, reference_doctype, reference_name, fields, doc=None):
		# ERPNext 15.127+ checks item rows here instead of in compare_values.
		if reference_doctype in ("Purchase Order Item", "Purchase Receipt Item"):
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_prev_doc_values(prev_doc_detail_map, reference_doctype, reference_name, fields, doc)
