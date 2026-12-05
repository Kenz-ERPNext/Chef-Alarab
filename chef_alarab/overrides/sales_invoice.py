# Copyright (c) 2026, Chef Al Arab and contributors
# For license information, please see license.txt
"""Sales Invoice: allow a different UOM than the Sales Order / Delivery Note row.

Customer orders BOX-10KG but we may deliver and bill BOX-14KG; the SI must save with the real UOM.
"""

try:
	# kenz_trading also overrides Sales Invoice (inclusive VAT rounding); keep its behaviour.
	from kenz_trading.overrides.sales_invoice_override import CustomSalesInvoice as BaseSalesInvoice
except ImportError:
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice as BaseSalesInvoice


class SalesInvoice(BaseSalesInvoice):
	def compare_values(self, ref_doc, fields, doc=None):
		if "Sales Order Item" in ref_doc or "Delivery Note Item" in ref_doc:
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_values(ref_doc, fields, doc)

	def compare_prev_doc_values(self, prev_doc_detail_map, reference_doctype, reference_name, fields, doc=None):
		# ERPNext 15.127+ checks item rows here instead of in compare_values.
		if reference_doctype in ("Sales Order Item", "Delivery Note Item"):
			fields = [f for f in fields if f[0] not in ("uom", "conversion_factor")]
		return super().compare_prev_doc_values(prev_doc_detail_map, reference_doctype, reference_name, fields, doc)
