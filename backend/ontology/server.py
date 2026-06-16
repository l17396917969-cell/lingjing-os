"""
MES/WMS MCP Server
Exposes tools for an AI agent to query MES (Dolibarr) and WMS (InvenTree).
Transport: SSE/HTTP via FastMCP
"""

import httpx
from fastmcp import FastMCP
from config import (
    INVENTREE_URL, INVENTREE_TOKEN,
    DOLIBARR_URL, DOLIBARR_API_KEY,
    MCP_HOST, MCP_PORT,
)

mcp = FastMCP("MES/WMS Demo Server")

# ── HTTP clients ─────────────────────────────────────────────────────────────

def inv_client():
    return httpx.Client(
        base_url=INVENTREE_URL,
        headers={"Authorization": f"Token {INVENTREE_TOKEN}"},
        timeout=15,
    )

def doli_client():
    return httpx.Client(
        base_url=DOLIBARR_URL,
        headers={"DOLAPIKEY": DOLIBARR_API_KEY, "Accept-Encoding": "identity"},
        timeout=15,
    )


# ── Helpers ──────────────────────────────────────────────────────────────────

def _enrich_bom_lines(c, lines):
    result = []
    for line in lines:
        prod_id = line.get("fk_product")
        label = None
        if prod_id:
            pr = c.get(f"/api/index.php/products/{prod_id}")
            if pr.status_code == 200:
                label = pr.json().get("label") or pr.json().get("ref")
        result.append({
            "component_product_id": prod_id,
            "component_name": label,
            "qty_required": line.get("qty"),
        })
    return result


# ── MES tools (Dolibarr) ─────────────────────────────────────────────────────

@mcp.tool()
def mes_list_work_orders() -> list[dict]:
    """List all active manufacturing orders from the MES (Dolibarr).
    Returns order ref, product, quantity, and status."""
    with doli_client() as c:
        resp = c.get("/api/index.php/mos", params={"limit": 50, "sortfield": "t.rowid", "sortorder": "DESC"})
        resp.raise_for_status()
        orders = resp.json()
        if not isinstance(orders, list):
            return []
        result = []
        for mo in orders:
            # Fetch product name
            prod_label = None
            prod_id = mo.get("fk_product")
            if prod_id:
                pr = c.get(f"/api/index.php/products/{prod_id}")
                if pr.status_code == 200:
                    p_data = pr.json()
                    prod_label = p_data.get("label") or p_data.get("ref")
            result.append({
                "id": mo.get("id"),
                "ref": mo.get("ref"),
                "product_id": prod_id,
                "product_label": prod_label,
                "qty_to_produce": mo.get("qty"),
                "status_code": mo.get("status"),
                "status": {0: "Draft", 1: "Validated", 2: "In Progress", 3: "Produced", 9: "Cancelled"}.get(int(mo.get("status") or 0), str(mo.get("status"))),
                "note": mo.get("note_public"),
            })
        return result


@mcp.tool()
def mes_get_work_order_bom(work_order_id: int) -> dict:
    """Get the Bill of Materials (required materials) for a manufacturing order.
    Returns the list of components and quantities needed.

    Args:
        work_order_id: The MO id from mes_list_work_orders
    """
    with doli_client() as c:
        mo_resp = c.get(f"/api/index.php/mos/{work_order_id}")
        mo_resp.raise_for_status()
        mo = mo_resp.json()

        bom_id = mo.get("fk_bom")
        if not bom_id:
            return {"work_order": mo.get("ref"), "bom_lines": [], "note": "No BOM linked to this order"}

        bom_resp = c.get(f"/api/index.php/boms/{bom_id}")
        bom_resp.raise_for_status()
        bom = bom_resp.json()

        lines = bom.get("lines") or []
        return {
            "work_order": mo.get("ref"),
            "product": mo.get("product_label") or mo.get("label"),
            "qty_to_produce": mo.get("qty"),
            "bom_id": bom_id,
            "bom_label": bom.get("label"),
            "bom_lines": _enrich_bom_lines(c, lines),
        }


# ── WMS tools (InvenTree) ────────────────────────────────────────────────────

@mcp.tool()
def wms_list_parts() -> list[dict]:
    """List all parts tracked in the WMS (InvenTree).
    Returns part id, name, description, and minimum stock level."""
    with inv_client() as c:
        resp = c.get("/api/part/", params={"limit": 100, "active": True})
        resp.raise_for_status()
        data = resp.json()
        parts = data if isinstance(data, list) else data.get("results", [])
        return [
            {
                "id": p["pk"],
                "name": p["name"],
                "description": p.get("description"),
                "minimum_stock": p.get("minimum_stock", 0),
                "in_stock": p.get("in_stock", 0),
            }
            for p in parts
        ]


@mcp.tool()
def wms_get_stock_level(part_id: int) -> dict:
    """Get the current stock level for a specific part in the WMS.

    Args:
        part_id: The part id from wms_list_parts
    """
    with inv_client() as c:
        resp = c.get(f"/api/part/{part_id}/")
        resp.raise_for_status()
        p = resp.json()
        return {
            "id": p["pk"],
            "name": p["name"],
            "in_stock": p.get("in_stock", 0),
            "minimum_stock": p.get("minimum_stock", 0),
            "shortage": max(0, p.get("minimum_stock", 0) - p.get("in_stock", 0)),
            "status": "CRITICAL" if p.get("in_stock", 0) == 0
                      else "LOW" if p.get("in_stock", 0) < p.get("minimum_stock", 0)
                      else "OK",
        }


@mcp.tool()
def wms_list_low_stock() -> list[dict]:
    """Find all parts in the WMS that are below their minimum stock threshold.
    Returns parts with their current stock, minimum required, and shortage amount."""
    with inv_client() as c:
        resp = c.get("/api/part/", params={"limit": 100, "active": True, "low_stock": True})
        resp.raise_for_status()
        data = resp.json()
        parts = data if isinstance(data, list) else data.get("results", [])
        result = []
        for p in parts:
            in_stock = p.get("in_stock", 0)
            minimum = p.get("minimum_stock", 0)
            if in_stock < minimum:
                result.append({
                    "id": p["pk"],
                    "name": p["name"],
                    "in_stock": in_stock,
                    "minimum_stock": minimum,
                    "shortage": minimum - in_stock,
                    "status": "CRITICAL" if in_stock == 0 else "LOW",
                })
        return result


@mcp.tool()
def wms_add_stock_note(part_id: int, note: str) -> dict:
    """Attach an alert note to a part in the WMS to notify the inventory team.
    Use this to flag a shortage and request the team to check restock ETA.

    Args:
        part_id: The part id from wms_list_parts
        note: The message to attach (e.g. shortage alert, restock request)
    """
    with inv_client() as c:
        resp = c.patch(f"/api/part/{part_id}/", json={"notes": note})
        resp.raise_for_status()
        p = resp.json()
        return {
            "id": p["pk"],
            "name": p["name"],
            "note_saved": note,
            "status": "Note updated successfully",
        }


@mcp.tool()
def wms_list_suppliers() -> list[dict]:
    """List all suppliers registered in the WMS (InvenTree)."""
    with inv_client() as c:
        resp = c.get("/api/company/", params={"limit": 50, "is_supplier": True})
        resp.raise_for_status()
        data = resp.json()
        companies = data if isinstance(data, list) else data.get("results", [])
        return [
            {
                "id": c_["pk"],
                "name": c_["name"],
                "description": c_.get("description"),
            }
            for c_ in companies
        ]


@mcp.tool()
def wms_create_purchase_order(supplier_id: int, part_id: int, quantity: int, notes: str = "") -> dict:
    """Create a purchase order in the WMS to restock a part from a supplier.
    Automatically creates the supplier-part association if it doesn't exist.

    Args:
        supplier_id: Supplier id from wms_list_suppliers
        part_id: Part id from wms_list_parts
        quantity: Number of units to order
        notes: Optional notes for the purchase order
    """
    with inv_client() as c:
        po_resp = c.post("/api/order/po/", json={
            "supplier": supplier_id,
            "status": 10,
            "notes": notes,
        })
        po_resp.raise_for_status()
        po = po_resp.json()
        po_id = po["pk"]

        sp_resp = c.get("/api/company/part/", params={"part": part_id, "supplier": supplier_id})
        sp_resp.raise_for_status()
        sp_data = sp_resp.json()
        sp_list = sp_data if isinstance(sp_data, list) else sp_data.get("results", [])

        auto_created_sp = False
        if not sp_list:
            part_resp = c.get(f"/api/part/{part_id}/")
            part_name = part_resp.json().get("name", f"PART-{part_id}") if part_resp.status_code == 200 else f"PART-{part_id}"
            create_sp = c.post("/api/company/part/", json={
                "part": part_id,
                "supplier": supplier_id,
                "SKU": f"AUTO-{part_name[:20].replace(' ', '-')}-{supplier_id}",
            })
            if create_sp.status_code in (200, 201):
                sp_list = [create_sp.json()]
                auto_created_sp = True
            else:
                return {"error": f"Failed to create supplier-part link: {create_sp.text[:200]}", "purchase_order_id": po_id}

        sp = sp_list[0]
        line_resp = c.post("/api/order/po-line/", json={
            "order": po_id,
            "part": sp["pk"],
            "quantity": quantity,
            "purchase_price": sp.get("price", "0"),
            "purchase_price_currency": sp.get("price_currency", "USD"),
        })
        line_resp.raise_for_status()

        result = {
            "purchase_order_id": po_id,
            "reference": po.get("reference"),
            "supplier_id": supplier_id,
            "part_id": part_id,
            "quantity": quantity,
            "status": "Purchase order created (Pending)",
            "notes": notes,
        }
        if auto_created_sp:
            result["auto_created_supplier_part"] = True
            result["supplier_part_id"] = sp["pk"]
        return result


@mcp.tool()
def wms_issue_purchase_order(purchase_order_id: int) -> dict:
    """Issue (place) a pending purchase order, changing its status from Pending to Placed.
    This sends the order to the supplier. Only works on POs with status=Pending.

    Args:
        purchase_order_id: The PO id from wms_list_purchase_orders_detail or wms_create_purchase_order
    """
    with inv_client() as c:
        po_resp = c.get(f"/api/order/po/{purchase_order_id}/")
        if po_resp.status_code != 200:
            return {"error": f"Purchase order {purchase_order_id} not found"}
        po = po_resp.json()

        current_status = po.get("status")
        if current_status != 10:
            status_map = {10: "Pending", 20: "Placed", 30: "Complete", 40: "Cancelled"}
            return {
                "error": f"Cannot issue PO {po.get('reference')}: current status is {status_map.get(current_status, current_status)}, only Pending orders can be issued",
                "purchase_order_id": purchase_order_id,
                "current_status": status_map.get(current_status, str(current_status)),
            }

        issue_resp = c.post(f"/api/order/po/{purchase_order_id}/issue/")
        if issue_resp.status_code not in (200, 201):
            return {"error": f"Failed to issue PO: HTTP {issue_resp.status_code}", "detail": issue_resp.text[:200]}

        verify_resp = c.get(f"/api/order/po/{purchase_order_id}/")
        verify = verify_resp.json() if verify_resp.status_code == 200 else {}

        return {
            "purchase_order_id": purchase_order_id,
            "reference": po.get("reference"),
            "supplier_id": po.get("supplier"),
            "previous_status": "Pending",
            "new_status": "Placed",
            "status": "Purchase order issued successfully — sent to supplier",
        }


@mcp.tool()
def wms_create_and_issue_purchase_order(supplier_id: int, part_id: int, quantity: int, notes: str = "") -> dict:
    """Create a purchase order AND immediately issue (place) it in one step.
    The PO will be sent to the supplier right away (status = Placed).
    Automatically creates the supplier-part association if needed.

    Args:
        supplier_id: Supplier id from wms_list_suppliers
        part_id: Part id from wms_list_parts
        quantity: Number of units to order
        notes: Optional notes for the purchase order
    """
    create_result = wms_create_purchase_order(supplier_id, part_id, quantity, notes)
    if "error" in create_result:
        return create_result

    po_id = create_result["purchase_order_id"]
    issue_result = wms_issue_purchase_order(po_id)
    if "error" in issue_result:
        create_result["issue_error"] = issue_result["error"]
        return create_result

    create_result["status"] = "Purchase order created and issued (Placed)"
    return create_result


# ── WMS extended tools ────────────────────────────────────────────────────────

@mcp.tool()
def wms_list_purchase_orders_detail() -> list[dict]:
    """List all purchase orders with line items, received quantities, and supplier info.
    Returns PO reference, supplier, status, line count, and received progress."""
    with inv_client() as c:
        po_resp = c.get("/api/order/po/", params={"limit": 100, "ordering": "-creation_date"})
        po_resp.raise_for_status()
        po_data = po_resp.json()
        pos = po_data if isinstance(po_data, list) else po_data.get("results", [])

        result = []
        for po in pos:
            lines_resp = c.get("/api/order/po-line/", params={"order": po["pk"], "limit": 50})
            lines = []
            total_ordered = 0
            total_received = 0
            if lines_resp.status_code == 200:
                l_data = lines_resp.json()
                l_list = l_data if isinstance(l_data, list) else l_data.get("results", [])
                for ln in l_list:
                    qty = float(ln.get("quantity", 0))
                    recv = float(ln.get("received", 0))
                    total_ordered += qty
                    total_received += recv
                    lines.append({
                        "part_id": ln.get("part"),
                        "quantity": qty,
                        "received": recv,
                        "purchase_price": ln.get("purchase_price"),
                    })

            status_map = {10: "Pending", 20: "Placed", 30: "Complete", 40: "Cancelled"}
            result.append({
                "id": po["pk"],
                "reference": po.get("reference"),
                "supplier_id": po.get("supplier"),
                "supplier_name": po.get("supplier_detail", {}).get("name") if isinstance(po.get("supplier_detail"), dict) else None,
                "status_code": po.get("status"),
                "status": status_map.get(po.get("status"), str(po.get("status"))),
                "description": po.get("description", ""),
                "creation_date": po.get("creation_date"),
                "target_date": po.get("target_date"),
                "line_count": len(lines),
                "total_ordered": total_ordered,
                "total_received": total_received,
                "lines": lines,
            })
        return result


@mcp.tool()
def wms_list_build_orders() -> list[dict]:
    """List all build orders (production/assembly orders) from the WMS (InvenTree).
    Returns build reference, part being built, quantity, status, and completion progress."""
    with inv_client() as c:
        resp = c.get("/api/build/", params={"limit": 50, "ordering": "-pk"})
        resp.raise_for_status()
        data = resp.json()
        builds = data if isinstance(data, list) else data.get("results", [])

        status_map = {10: "Pending", 20: "Production", 30: "Cancelled", 40: "Complete"}
        result = []
        for b in builds:
            part_name = None
            part_id = b.get("part")
            if part_id:
                pr = c.get(f"/api/part/{part_id}/")
                if pr.status_code == 200:
                    part_name = pr.json().get("name")

            result.append({
                "id": b["pk"],
                "reference": b.get("reference"),
                "part_id": part_id,
                "part_name": part_name,
                "quantity": b.get("quantity"),
                "completed": b.get("completed", 0),
                "status_code": b.get("status"),
                "status": status_map.get(b.get("status"), str(b.get("status"))),
                "creation_date": b.get("creation_date"),
                "target_date": b.get("target_date"),
                "notes": b.get("notes", ""),
            })
        return result


@mcp.tool()
def wms_list_stock_locations() -> list[dict]:
    """List all stock locations (warehouses, shelves, bins) in the WMS.
    Returns location name, description, and item count."""
    with inv_client() as c:
        resp = c.get("/api/stock/location/", params={"limit": 100})
        resp.raise_for_status()
        data = resp.json()
        locs = data if isinstance(data, list) else data.get("results", [])
        return [
            {
                "id": loc.get("pk"),
                "name": loc.get("name"),
                "description": loc.get("description"),
                "parent": loc.get("parent"),
                "items": loc.get("items", 0),
            }
            for loc in locs
        ]


@mcp.tool()
def wms_list_stock_tracking(limit: int = 50) -> list[dict]:
    """List recent stock tracking entries (stock movements, adjustments, builds).
    Returns the most recent stock changes with quantities and timestamps.

    Args:
        limit: Number of recent entries to return (default 50, max 200)
    """
    with inv_client() as c:
        resp = c.get("/api/stock/track/", params={"limit": min(limit, 200), "ordering": "-date"})
        resp.raise_for_status()
        data = resp.json()
        tracks = data if isinstance(data, list) else data.get("results", [])
        return [
            {
                "id": t.get("pk"),
                "item_id": t.get("item"),
                "date": t.get("date"),
                "label": t.get("label"),
                "quantity_delta": t.get("deltas", {}).get("quantity"),
                "notes": t.get("notes", ""),
            }
            for t in tracks
        ]


@mcp.tool()
def wms_list_sales_orders() -> list[dict]:
    """List all sales orders from the WMS (InvenTree).
    Returns order reference, customer, status, and line items."""
    with inv_client() as c:
        resp = c.get("/api/order/so/", params={"limit": 50, "ordering": "-pk"})
        resp.raise_for_status()
        data = resp.json()
        orders = data if isinstance(data, list) else data.get("results", [])
        status_map = {10: "Pending", 20: "Shipped", 30: "Cancelled"}
        return [
            {
                "id": o.get("pk"),
                "reference": o.get("reference"),
                "customer_id": o.get("customer"),
                "status_code": o.get("status"),
                "status": status_map.get(o.get("status"), str(o.get("status"))),
                "description": o.get("description", ""),
                "creation_date": o.get("creation_date"),
                "target_date": o.get("target_date"),
            }
            for o in orders
        ]


# ── MES extended tools ────────────────────────────────────────────────────────

@mcp.tool()
def mes_list_products() -> list[dict]:
    """List all products from the MES (Dolibarr) product catalog.
    Returns product ref, label, type, price, and stock info."""
    with doli_client() as c:
        resp = c.get("/api/index.php/products", params={"limit": 100, "sortfield": "t.rowid", "sortorder": "ASC"})
        resp.raise_for_status()
        products = resp.json()
        if not isinstance(products, list):
            return []
        return [
            {
                "id": p.get("id"),
                "ref": p.get("ref"),
                "label": p.get("label"),
                "type": {0: "Product", 1: "Service"}.get(int(p.get("type") or 0), str(p.get("type"))),
                "description": (p.get("description") or "")[:120],
                "price": p.get("price"),
                "stock_reel": p.get("stock_reel"),
                "desiredstock": p.get("desiredstock"),
            }
            for p in products
        ]


@mcp.tool()
def mes_list_boms() -> list[dict]:
    """List all Bills of Materials from the MES (Dolibarr).
    Returns BOM ref, label, product, and quantity."""
    with doli_client() as c:
        resp = c.get("/api/index.php/boms", params={"limit": 50, "sortfield": "t.rowid", "sortorder": "DESC"})
        resp.raise_for_status()
        boms = resp.json()
        if not isinstance(boms, list):
            return []
        return [
            {
                "id": b.get("id"),
                "ref": b.get("ref"),
                "label": b.get("label"),
                "fk_product": b.get("fk_product"),
                "qty": b.get("qty"),
                "status": b.get("status"),
            }
            for b in boms
        ]


@mcp.tool()
def mes_list_warehouses() -> list[dict]:
    """List all warehouses from the MES (Dolibarr).
    Returns warehouse ref, label, and location."""
    with doli_client() as c:
        resp = c.get("/api/index.php/warehouses", params={"limit": 50})
        resp.raise_for_status()
        warehouses = resp.json()
        if not isinstance(warehouses, list):
            return []
        return [
            {
                "id": w.get("id"),
                "ref": w.get("ref"),
                "label": w.get("label"),
                "location": w.get("lieu"),
                "description": w.get("description"),
            }
            for w in warehouses
        ]


# ── Sales tools ───────────────────────────────────────────────────────────────

@mcp.tool()
def wms_list_customers() -> list[dict]:
    """List all customers registered in the WMS (InvenTree)."""
    with inv_client() as c:
        resp = c.get("/api/company/", params={"limit": 50, "is_customer": True})
        resp.raise_for_status()
        data = resp.json()
        companies = data if isinstance(data, list) else data.get("results", [])
        return [{"id": c_["pk"], "name": c_["name"], "description": c_.get("description")} for c_ in companies]


@mcp.tool()
def wms_get_sales_order(order_id: int) -> dict:
    """Get details of a specific sales order including its line items.

    Args:
        order_id: The sales order id
    """
    with inv_client() as c:
        resp = c.get(f"/api/order/so/{order_id}/")
        if resp.status_code != 200:
            return {"error": f"Sales order {order_id} not found"}
        so = resp.json()
        lines_resp = c.get("/api/order/so-line/", params={"order": order_id, "limit": 50})
        lines = []
        if lines_resp.status_code == 200:
            l_data = lines_resp.json()
            l_list = l_data if isinstance(l_data, list) else l_data.get("results", [])
            for ln in l_list:
                lines.append({"pk": ln.get("pk"), "part": ln.get("part"), "quantity": ln.get("quantity"), "sale_price": ln.get("sale_price"), "shipped": ln.get("shipped", 0)})
        status_map = {10: "Pending", 20: "In Progress", 30: "Shipped", 40: "Cancelled"}
        return {
            "id": so["pk"], "reference": so.get("reference"),
            "customer_id": so.get("customer"),
            "status_code": so.get("status"),
            "status": status_map.get(so.get("status"), str(so.get("status"))),
            "description": so.get("description", ""),
            "creation_date": so.get("creation_date"),
            "target_date": so.get("target_date"),
            "lines": lines,
        }


@mcp.tool()
def wms_create_sales_order(customer_id: int, description: str = "") -> dict:
    """Create a new sales order for a customer.

    Args:
        customer_id: Customer company id from wms_list_customers
        description: Optional description/notes
    """
    with inv_client() as c:
        resp = c.post("/api/order/so/", json={"customer": customer_id, "description": description})
        resp.raise_for_status()
        so = resp.json()
        return {"sales_order_id": so["pk"], "reference": so.get("reference"),
                "customer_id": customer_id, "status": "Pending"}


@mcp.tool()
def wms_add_sales_order_line(order_id: int, part_id: int, quantity: int,
                              sale_price: float = 0) -> dict:
    """Add a line item to a sales order.

    Args:
        order_id: Sales order id from wms_create_sales_order
        part_id: Part id from wms_list_parts
        quantity: Number of units to sell
        sale_price: Sale price per unit (optional)
    """
    with inv_client() as c:
        resp = c.post("/api/order/so-line/", json={
            "order": order_id, "part": part_id,
            "quantity": quantity, "sale_price": sale_price,
        })
        resp.raise_for_status()
        ln = resp.json()
        return {"line_id": ln["pk"], "order_id": order_id,
                "part_id": part_id, "quantity": quantity, "status": "added"}


@mcp.tool()
def wms_issue_sales_order(order_id: int) -> dict:
    """Issue (confirm) a pending sales order, marking it as In Progress.

    Args:
        order_id: Sales order id
    """
    with inv_client() as c:
        so_resp = c.get(f"/api/order/so/{order_id}/")
        if so_resp.status_code != 200:
            return {"error": f"Sales order {order_id} not found"}
        so = so_resp.json()
        if so.get("status") != 10:
            return {"error": f"Cannot issue: status is {so.get('status')}, need Pending(10)"}
        issue_resp = c.post(f"/api/order/so/{order_id}/issue/")
        if issue_resp.status_code not in (200, 201):
            return {"error": f"Issue failed: HTTP {issue_resp.status_code}"}
        return {"sales_order_id": order_id, "reference": so.get("reference"),
                "previous_status": "Pending", "new_status": "In Progress",
                "status": "Sales order issued successfully"}


@mcp.tool()
def wms_cancel_sales_order(order_id: int) -> dict:
    """Cancel a sales order.

    Args:
        order_id: Sales order id
    """
    with inv_client() as c:
        resp = c.post(f"/api/order/so/{order_id}/cancel/")
        if resp.status_code not in (200, 201):
            return {"error": f"Cancel failed: HTTP {resp.status_code}"}
        return {"sales_order_id": order_id, "status": "Cancelled"}


# ── Procurement tools ─────────────────────────────────────────────────────────

@mcp.tool()
def wms_create_supplier_part(supplier_id: int, part_id: int, sku: str,
                              price: float = 0, notes: str = "") -> dict:
    """Register a supplier-part association (which supplier can supply which part).

    Args:
        supplier_id: Supplier id from wms_list_suppliers
        part_id: Part id from wms_list_parts
        sku: Supplier's SKU/part number for this item
        price: Unit price (optional)
        notes: Optional notes
    """
    with inv_client() as c:
        resp = c.post("/api/company/part/", json={
            "supplier": supplier_id, "part": part_id,
            "SKU": sku, "price": str(price), "note": notes,
        })
        if resp.status_code in (200, 201):
            sp = resp.json()
            return {"supplier_part_id": sp["pk"], "supplier_id": supplier_id,
                    "part_id": part_id, "SKU": sku, "status": "created"}
        return {"error": f"Failed: HTTP {resp.status_code} {resp.text[:200]}"}


@mcp.tool()
def wms_cancel_purchase_order(purchase_order_id: int) -> dict:
    """Cancel a purchase order.

    Args:
        purchase_order_id: PO id
    """
    with inv_client() as c:
        resp = c.post(f"/api/order/po/{purchase_order_id}/cancel/")
        if resp.status_code not in (200, 201):
            return {"error": f"Cancel failed: HTTP {resp.status_code}"}
        return {"purchase_order_id": purchase_order_id, "status": "Cancelled"}


# ── Production Line Tools ─────────────────────────────────────────────────────

@mcp.tool()
def wms_add_stock(part_id: int, quantity: int, notes: str = "") -> dict:
    """Add stock for a part (purchase arrival or production output).

    Args:
        part_id: Part id
        quantity: Quantity to add
        notes: Optional notes (e.g. "PO arrival" or "production output")
    """
    with inv_client() as c:
        resp = c.post("/api/stock/", json={
            "part": part_id,
            "quantity": quantity,
            "notes": notes or f"Stock added: +{quantity}",
        })
        if resp.status_code not in (200, 201):
            return {"error": f"Add stock failed: HTTP {resp.status_code} {resp.text[:200]}"}
        data = resp.json()
        if isinstance(data, list):
            data = data[0]
        return {"stock_item_id": data.get("pk"), "part_id": part_id, "quantity_added": quantity, "status": "Stock added"}


@mcp.tool()
def wms_remove_stock(stock_item_id: int, quantity: float, notes: str = "") -> dict:
    """Remove stock from a stock item (material consumption or shipment).

    Args:
        stock_item_id: Stock item id (from stock list)
        quantity: Quantity to remove
        notes: Reason for removal
    """
    with inv_client() as c:
        resp = c.get(f"/api/stock/{stock_item_id}/")
        if resp.status_code != 200:
            return {"error": f"Stock item {stock_item_id} not found"}
        current = resp.json()
        current_qty = current.get("quantity", 0)
        new_qty = max(0, current_qty - quantity)
        update_resp = c.patch(f"/api/stock/{stock_item_id}/", json={
            "quantity": new_qty,
            "notes": notes or f"Consumed {quantity} units",
        })
        if update_resp.status_code not in (200, 201):
            return {"error": f"Remove failed: HTTP {update_resp.status_code}"}
        return {
            "stock_item_id": stock_item_id,
            "part_id": current.get("part"),
            "previous_qty": current_qty,
            "removed": quantity,
            "new_qty": new_qty,
            "status": "Stock consumed",
        }


@mcp.tool()
def wms_complete_build_order(build_order_id: int, quantity: int = 0) -> dict:
    """Mark a build order as complete and add finished product to stock.

    Args:
        build_order_id: Build order id
        quantity: Quantity produced (0 = use build order quantity)
    """
    with inv_client() as c:
        resp = c.get(f"/api/build/{build_order_id}/")
        if resp.status_code != 200:
            return {"error": f"Build order {build_order_id} not found"}
        bo = resp.json()
        part_id = bo.get("part")
        qty = quantity or int(bo.get("quantity", 0))

        # Add finished goods to stock
        stock_resp = c.post("/api/stock/", json={
            "part": part_id,
            "quantity": qty,
            "notes": f"Production output from Build #{build_order_id} ({bo.get('reference','')})",
            "build": build_order_id,
        })
        stock_ok = stock_resp.status_code in (200, 201)

        return {
            "build_order_id": build_order_id,
            "reference": bo.get("reference"),
            "part_id": part_id,
            "quantity_produced": qty,
            "stock_added": stock_ok,
            "status": "Build completed, product in stock" if stock_ok else "Build noted, stock add failed",
        }


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"Starting MES/WMS MCP server on http://{MCP_HOST}:{MCP_PORT}/sse")
    mcp.run(transport="sse", host=MCP_HOST, port=MCP_PORT)
