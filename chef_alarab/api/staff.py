# Copyright (c) 2026, Chef Al Arab and contributors
"""Mobile API for purchase staff (My Purchase Tasks) and the storekeeper (Receive Goods).

Same rule as accounts.py: thin wrappers over the Daily Purchase Sheet, so its validations apply.
The receive list shows each item's total qty and who ordered it (no rate, no supplier): count what came
in the van and enter it.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, getdate

from chef_alarab.api.accounts import default_warehouse, find_sheet, sheet_summary
from chef_alarab.chef_alarab.doctype.daily_purchase_sheet.daily_purchase_sheet import (
	ACCOUNTS_ROLES,
	STOCK_ROLES,
	require_role,
)
from chef_alarab.chef_alarab.doctype.chef_alarab_settings.chef_alarab_settings import assign_enabled
from chef_alarab.chef_alarab.doctype.daily_purchase_sheet.purchase_invoice import lines_on_open_invoices

MARKET_SUPPLIER = "Market Purchase"
BUY_ROLES = {"Purchase User", "Purchase Manager", "Accounts User", "Accounts Manager", "System Manager"}


def open_sheet(delivery_date):
	"""The submitted sheet of the date the current user may read, or None."""
	doc = find_sheet(delivery_date)
	if not doc or doc.docstatus != 1:
		return None
	doc.check_permission("read")
	return doc


# ---------- My Purchase Tasks ----------


@frappe.whitelist()
def get_my_tasks(delivery_date: str):
	"""Every item on the day's sheet, for every purchase staff member (and Accounts / Admin).

	With assigning on (Chef Alarab Settings), `mine` marks the items given to me and `required_qty` is my qty
	(e.g. 10 of 100); other staff's items come with the whole qty and `mine` false. Assigning off: all mine."""
	require_role(BUY_ROLES, _("see purchase tasks"))
	doc = open_sheet(delivery_date)
	if not doc:
		return None
	me = frappe.session.user
	# Assigning off (Chef Alarab Settings): every purchase staff member gets every item, whole qty.
	everyone = not assign_enabled()
	lines = {}
	for d in doc.supplier_lines:
		lines.setdefault(d.item_code, []).append(
			{
				"supplier": d.supplier,
				"qty": flt(d.qty, 3),
				"rate": flt(d.rate),
				"amount": flt(d.amount),
				"billed": bool(d.purchase_invoice),
			}
		)
	my_qty, staff = {}, {}
	for a in [] if everyone else doc.assignments:
		staff.setdefault(a.item_code, []).append(a.user_name or a.user)
		if a.user == me:
			my_qty[a.item_code] = my_qty.get(a.item_code, 0) + flt(a.qty)
	items = [
		{
			"item_code": d.item_code,
			"item_name": d.item_name,
			"uom": d.uom,
			"required_qty": flt(d.required_qty if everyone else my_qty.get(d.item_code, d.required_qty), 3),
			"customer_breakdown": d.customer_breakdown,
			"assigned_to_name": ", ".join(staff.get(d.item_code, [])) or None,
			"mine": everyone or d.item_code in my_qty,
			# Whole item, to compare: needed (orders) → bought (supplier lines) → received in the store.
			"item_required_qty": flt(d.required_qty, 3),
			"bought_qty": flt(d.ordered_qty, 3),
			"received_qty": flt(d.received_qty, 3),
			"lines": lines.get(d.item_code, []),
		}
		for d in doc.items
	]
	return {"sheet": doc.name, "status": doc.status, "items": items}


@frappe.whitelist()
def delete_supplier_line(sheet: str, item_code: str, supplier: str):
	"""Remove a mistaken supplier line (a billed line is refused by the sheet)."""
	require_role(BUY_ROLES, _("change supplier lines"))
	doc = frappe.get_doc("Daily Purchase Sheet", sheet)
	on_invoice = lines_on_open_invoices(doc)
	if any(d.name in on_invoice for d in doc.supplier_lines if d.item_code == item_code and d.supplier == supplier):
		frappe.throw(_("This line is on a Purchase Invoice. Delete that invoice first."))
	doc.set(
		"supplier_lines",
		[d for d in doc.supplier_lines if not (d.item_code == item_code and d.supplier == supplier)],
	)
	doc.save()
	return sheet_summary(doc)


@frappe.whitelist()
def search_suppliers(query: str = "", start: int = 0, page_length: int = 20):
	"""Supplier names matching the text, for the picker."""
	require_role(BUY_ROLES, _("search suppliers"))
	return frappe.get_list(
		"Supplier",
		filters={"disabled": 0, "name": ("!=", MARKET_SUPPLIER)},
		or_filters={"name": ("like", f"%{query}%"), "supplier_name": ("like", f"%{query}%")},
		fields=["name", "supplier_name"],
		order_by="supplier_name",
		limit_start=cint(start),
		limit_page_length=cint(page_length),
	)


# ---------- Receive Goods (blind) ----------


@frappe.whitelist()
def get_receive_items(delivery_date: str):
	"""Per item: total qty ordered, the customers and their qty, and what the store got so far.

	Storekeeper and Accounts / Admin count what came in the van and enter it."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	doc = open_sheet(delivery_date)
	if not doc:
		return None
	units = item_units(doc)
	return {
		"sheet": doc.name,
		"status": doc.status,
		"items": [
			{
				"item_code": d.item_code,
				"item_name": d.item_name,
				"uom": d.uom,
				# Units the store can count in, e.g. [{uom: Kg, factor: 1}, {uom: Box, factor: 10}]:
				# factor = how many of the sheet's unit (uom) one of that unit is.
				"units": [{"uom": u, "factor": f} for u, f in units[d.item_code].items()],
				"required_qty": flt(d.required_qty, 3),
				"customer_breakdown": d.customer_breakdown,
				"received_qty": flt(d.received_qty, 3),
				"received": bool(d.purchase_receipt) or flt(d.received_qty) > 0,
			}
			for d in doc.items
		],
	}


def item_units(doc):
	"""{item_code: {uom: factor}} for the sheet's items: the sheet's unit first (factor 1), then the item's
	stock unit and the units in its UOM table. factor = how many of the sheet's unit one of that unit is."""
	codes = [d.item_code for d in doc.items] or [""]
	stock = dict(frappe.get_all("Item", filters={"name": ("in", codes)}, fields=["name", "stock_uom"], as_list=True))
	to_stock = {}  # {item: {uom: stock units in one}}
	for r in frappe.get_all(
		"UOM Conversion Detail",
		filters={"parent": ("in", codes), "parenttype": "Item"},
		fields=["parent", "uom", "conversion_factor"],
		order_by="idx asc",
	):
		to_stock.setdefault(r.parent, {})[r.uom] = flt(r.conversion_factor) or 1.0
	units = {}
	for d in doc.items:
		factors = {stock.get(d.item_code): 1.0, **to_stock.get(d.item_code, {})}
		base = factors.get(d.uom) or 1.0
		ordered = [d.uom] + [u for u in factors if u and u != d.uom]
		units[d.item_code] = {u: flt((factors.get(u) or 1.0) / base, 6) for u in ordered}
	return units


@frappe.whitelist()
def confirm_received(sheet: str, entries):
	"""Save received qty per item; stock items also get their Purchase Receipt.

	Storekeeper and Accounts / Admin use the Receive Stock page. An entry may give its `uom` (e.g. counted in Box)."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	doc = frappe.get_doc("Daily Purchase Sheet", sheet)
	units = item_units(doc)
	qty = {}
	for e in frappe.parse_json(entries):
		# Counted in another unit (e.g. 10 Box): saved in the sheet's unit (10 × 10 = 100 Kg).
		uom = e.get("uom")
		factor = units.get(e["item_code"], {}).get(uom, 1.0) if uom else 1.0
		if uom and uom not in units.get(e["item_code"], {}):
			frappe.throw(_("{0} is not a unit of item {1}.").format(uom, e["item_code"]))
		qty[e["item_code"]] = flt(flt(e["qty"]) * factor, 3)
	for row in doc.items:
		if row.item_code in qty:
			row.received_qty = qty[row.item_code]
	doc.save()

	receipt = None
	if any(d.is_stock_item and flt(d.received_qty) > 0 and not d.purchase_receipt for d in doc.items):
		if not doc.set_warehouse:
			# Sheets made before the warehouse was filled in automatically: use the site's default.
			if warehouse := default_warehouse(doc.company):
				doc.db_set("set_warehouse", warehouse, update_modified=False)
		receipt = doc.create_purchase_receipt()
	return {"received": len(qty), "receipt": receipt}


# ---------- Goods Receive: one Van Receipt per van ----------


def van_card(van, lines):
	"""List card: vehicle, time, who, the items (name + qty in base unit) and the qty per base unit."""
	totals = {}
	for line in lines:
		totals[line.stock_uom] = flt(totals.get(line.stock_uom, 0) + flt(line.stock_qty), 3)
	return {
		"name": van.name,
		"vehicle": van.vehicle,
		"received_at": str(van.received_at),
		"received_by": van.received_by_name or van.received_by,
		"docstatus": van.docstatus,
		"total_items": len(lines),
		"totals": [{"uom": u, "qty": q} for u, q in totals.items()],
		"lines": [
			{"item_name": line.item_name, "stock_qty": flt(line.stock_qty, 3), "stock_uom": line.stock_uom} for line in lines
		],
	}


@frappe.whitelist()
def get_vans(delivery_date: str):
	"""The vans that came for the day's sheet, newest first. Null when the sheet is not submitted yet."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	doc = open_sheet(delivery_date)
	if not doc:
		return None
	vans = frappe.get_all(
		"Van Receipt",
		filters={"daily_purchase_sheet": doc.name, "docstatus": ("<", 2)},
		fields=["name", "vehicle", "received_at", "received_by", "received_by_name", "docstatus"],
		order_by="received_at desc",
	)
	lines = {}
	for line in frappe.get_all(
		"Van Receipt Item",
		filters={"parent": ("in", [v.name for v in vans] or [""])},
		fields=["parent", "item_name", "stock_uom", "stock_qty"],
		order_by="idx asc",
	):
		lines.setdefault(line.parent, []).append(line)
	return {"sheet": doc.name, "status": doc.status, "vans": [van_card(v, lines.get(v.name, [])) for v in vans]}


@frappe.whitelist()
def get_van(name: str):
	"""One van with its items: qty as counted (e.g. 5 Box) and in the base unit (50 Kg)."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	van = frappe.get_doc("Van Receipt", name)
	van.check_permission("read")
	return {
		**van_card(van, van.items),
		"sheet": van.daily_purchase_sheet,
		"items": [
			{
				"item_code": d.item_code,
				"item_name": d.item_name,
				"qty": flt(d.qty, 3),
				"uom": d.uom,
				"stock_qty": flt(d.stock_qty, 3),
				"stock_uom": d.stock_uom,
			}
			for d in van.items
		],
	}


@frappe.whitelist()
def create_van(sheet: str, items, vehicle: str | None = None, received_at: str | None = None):
	"""New Goods Receive: items [{item_code, qty, uom}] and, optionally, the vehicle. Saved and submitted at
	once, so the qty is added to the sheet's Received Qty."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	lines = [d for d in frappe.parse_json(items) if flt(d.get("qty")) > 0]
	if not lines:
		frappe.throw(_("Enter the qty of at least one item."))
	van = frappe.get_doc(
		{
			"doctype": "Van Receipt",
			"daily_purchase_sheet": sheet,
			"vehicle": vehicle or None,
			"received_at": get_datetime(received_at) if received_at else frappe.utils.now_datetime(),
			"items": [{"item_code": d["item_code"], "qty": flt(d["qty"]), "uom": d.get("uom")} for d in lines],
		}
	)
	van.insert()
	van.submit()
	return get_van(van.name)


@frappe.whitelist()
def cancel_van(name: str):
	"""A van entered by mistake: cancel it, its qty comes off the sheet's Received Qty."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	van = frappe.get_doc("Van Receipt", name)
	van.cancel()
	return {"name": van.name, "docstatus": van.docstatus}


@frappe.whitelist()
def search_vehicles(query: str = "", start: int = 0, page_length: int = 20):
	"""Vehicles in ERPNext (Vehicle list), for the picker. Read without the Vehicle permission (only Fleet
	Manager has it); the app role check above decides."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	return frappe.get_all(
		"Vehicle",
		or_filters={"name": ("like", f"%{query}%"), "make": ("like", f"%{query}%"), "model": ("like", f"%{query}%")},
		fields=["name", "make", "model"],
		order_by="name",
		limit_start=cint(start),
		limit_page_length=cint(page_length),
	)


@frappe.whitelist()
def create_vehicle(license_plate: str):
	"""A vehicle number typed on New Goods Receive that is not in the list yet: add it to ERPNext's Vehicle
	list so it can be picked next time. ERPNext's other required fields get placeholders (edit them on the desk)."""
	require_role(STOCK_ROLES | ACCOUNTS_ROLES, _("receive goods"))
	plate = " ".join((license_plate or "").upper().split())
	if not plate:
		frappe.throw(_("Enter the vehicle number."))
	if not frappe.db.exists("Vehicle", plate):
		frappe.get_doc(
			{
				"doctype": "Vehicle",
				"license_plate": plate,
				"make": "-",
				"model": "-",
				"last_odometer": 0,
				"fuel_type": "Diesel",
				"uom": "Litre" if frappe.db.exists("UOM", "Litre") else None,
			}
		).insert(ignore_permissions=True, ignore_mandatory=True)
	return {"name": plate}
