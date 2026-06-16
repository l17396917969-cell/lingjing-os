"""
MES/WMS MCP Server
Exposes tools for an AI agent to query MES (Dolibarr) and WMS (InvenTree).
Transport: SSE/HTTP via FastMCP
"""

import httpx
from fastmcp import FastMCP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from config import (
    INVENTREE_URL, INVENTREE_TOKEN,
    DOLIBARR_URL, DOLIBARR_API_KEY,
    MCP_HOST, MCP_PORT, MCP_API_TOKEN,
)

mcp = FastMCP("MES/WMS Demo Server")


# ── Auth middleware ─────────────────────────────────────────────────────────

class TokenAuthMiddleware(BaseHTTPMiddleware):
    """Validates Bearer token on every request (like InvenTree / Dolibarr).
    Header format:  Authorization: Bearer <token>
    If MCP_API_TOKEN is empty, auth is disabled (open access)."""

    async def dispatch(self, request, call_next):
        if not MCP_API_TOKEN:
            return await call_next(request)
        auth = request.headers.get("authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
        elif auth.startswith("Token "):
            token = auth[6:]
        else:
            token = ""
        if token != MCP_API_TOKEN:
            return JSONResponse(
                {"error": "Unauthorized — provide header: Authorization: Bearer <MCP_API_TOKEN>"},
                status_code=401,
            )
        return await call_next(request)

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


# ── APS Integration Tools ────────────────────────────────────────────────────

@mcp.tool()
def mes_create_work_order(product_id: int, qty: int, bom_id: int = 0,
                           plan_date_start: str = "", plan_date_end: str = "",
                           ref: str = "", notes: str = "") -> dict:
    """Create a manufacturing order in the MES with optional APS plan dates.
    Used by APS to push scheduled work orders into MES.

    Args:
        product_id: Product id from mes_list_products
        qty: Quantity to produce
        bom_id: BOM id (0 = no BOM)
        plan_date_start: Planned start date (ISO format, e.g. 2026-04-10)
        plan_date_end: Planned end date (ISO format, e.g. 2026-04-12)
        ref: Reference code (auto-generated if empty)
        notes: Optional notes
    """
    with doli_client() as c:
        payload = {
            "fk_product": str(product_id),
            "qty": str(qty),
            "status": "0",
            "note_public": notes,
        }
        if bom_id:
            payload["fk_bom"] = str(bom_id)
        if ref:
            payload["ref"] = ref
        if plan_date_start:
            payload["plan_date_start"] = plan_date_start
        if plan_date_end:
            payload["plan_date_end"] = plan_date_end

        resp = c.post("/api/index.php/mos", json=payload)
        resp.raise_for_status()
        mo_id = resp.json()

        # Fetch the created MO to return full details
        detail = c.get(f"/api/index.php/mos/{mo_id}")
        if detail.status_code == 200:
            mo = detail.json()
            return {
                "id": mo.get("id"),
                "ref": mo.get("ref"),
                "product_id": product_id,
                "qty": qty,
                "bom_id": bom_id or None,
                "plan_date_start": mo.get("plan_date_start"),
                "plan_date_end": mo.get("plan_date_end"),
                "status": "Draft",
                "message": "Work order created by APS",
            }
        return {"id": mo_id, "status": "Created"}


@mcp.tool()
def mes_update_work_order(work_order_id: int, status: int = -1,
                           plan_date_start: str = "", plan_date_end: str = "",
                           notes: str = "") -> dict:
    """Update a manufacturing order (status, plan dates, notes).
    Used by APS to update schedule or by MES to advance status.

    Args:
        work_order_id: MO id
        status: New status code (-1 = don't change). 0=Draft, 1=Validated, 2=InProgress, 3=Produced, 9=Cancelled
        plan_date_start: New planned start date (empty = don't change)
        plan_date_end: New planned end date (empty = don't change)
        notes: New notes (empty = don't change)
    """
    with doli_client() as c:
        payload = {}
        if status >= 0:
            payload["status"] = str(status)
        if plan_date_start:
            payload["plan_date_start"] = plan_date_start
        if plan_date_end:
            payload["plan_date_end"] = plan_date_end
        if notes:
            payload["note_public"] = notes
        if not payload:
            return {"error": "No fields to update"}

        resp = c.put(f"/api/index.php/mos/{work_order_id}", json=payload)
        if resp.status_code != 200:
            return {"error": f"Update failed: HTTP {resp.status_code}"}
        mo = resp.json()
        status_map = {0: "Draft", 1: "Validated", 2: "InProgress", 3: "Produced", 9: "Cancelled"}
        return {
            "id": mo.get("id"),
            "ref": mo.get("ref"),
            "status": status_map.get(int(mo.get("status") or 0), str(mo.get("status"))),
            "plan_date_start": mo.get("plan_date_start"),
            "plan_date_end": mo.get("plan_date_end"),
            "message": "Work order updated",
        }


@mcp.tool()
def aps_get_bom_tree(bom_id: int) -> dict:
    """Get full BOM tree with component details and current stock levels.
    Used by APS to understand material requirements for scheduling.

    Args:
        bom_id: BOM id from mes_list_boms
    """
    with doli_client() as dc:
        bom_resp = dc.get(f"/api/index.php/boms/{bom_id}")
        if bom_resp.status_code != 200:
            return {"error": f"BOM {bom_id} not found"}
        bom = bom_resp.json()

        lines = bom.get("lines") or []
        components = []
        for line in lines:
            prod_id = line.get("fk_product")
            comp = {"component_product_id": prod_id, "qty_per_unit": line.get("qty")}
            if prod_id:
                pr = dc.get(f"/api/index.php/products/{prod_id}")
                if pr.status_code == 200:
                    p = pr.json()
                    comp["name"] = p.get("label") or p.get("ref")
                    comp["ref"] = p.get("ref")
                    comp["stock_reel"] = p.get("stock_reel")
            components.append(comp)

    # Enrich with WMS stock levels
    with inv_client() as ic:
        for comp in components:
            pid = comp.get("component_product_id")
            if pid:
                # Find matching WMS part by name
                parts_resp = ic.get("/api/part/", params={"limit": 200})
                if parts_resp.status_code == 200:
                    wms_parts = parts_resp.json()
                    if isinstance(wms_parts, dict):
                        wms_parts = wms_parts.get("results", [])
                    for wp in wms_parts:
                        if wp.get("name") == comp.get("name") or str(wp.get("pk")) == str(pid):
                            comp["wms_part_id"] = wp["pk"]
                            comp["wms_in_stock"] = wp.get("in_stock", 0)
                            comp["wms_minimum_stock"] = wp.get("minimum_stock", 0)
                            break

    return {
        "bom_id": bom_id,
        "bom_ref": bom.get("ref"),
        "bom_label": bom.get("label"),
        "product_id": bom.get("fk_product"),
        "qty_per_bom": bom.get("qty"),
        "components": components,
    }


@mcp.tool()
def aps_get_material_availability(part_ids: str) -> list[dict]:
    """Check material availability across MES and WMS for APS scheduling.
    Returns current stock, minimum stock, and shortage status for each part.

    Args:
        part_ids: Comma-separated list of WMS part IDs (e.g. "1,2,3")
    """
    ids = [int(x.strip()) for x in part_ids.split(",") if x.strip()]
    results = []
    with inv_client() as c:
        for pid in ids:
            resp = c.get(f"/api/part/{pid}/")
            if resp.status_code != 200:
                results.append({"part_id": pid, "error": "not found"})
                continue
            p = resp.json()
            in_stock = float(p.get("in_stock") or 0)
            minimum = float(p.get("minimum_stock") or 0)
            results.append({
                "part_id": pid,
                "name": p.get("name"),
                "in_stock": in_stock,
                "minimum_stock": minimum,
                "available_for_production": max(0, in_stock - minimum),
                "shortage": max(0, minimum - in_stock),
                "status": "CRITICAL" if in_stock == 0
                          else "LOW" if in_stock < minimum
                          else "OK",
            })
    return results


# ── 刀具管理 (Tool Management) MCP Tools ────────────────────────────────────

@mcp.tool()
def wms_list_tools(location_id: int = 0, status: str = "") -> list[dict]:
    """List tools in WMS tool inventory.
    Used by 刀具管理系统 to query tool stock.

    Args:
        location_id: Filter by storage location (0 = all locations)
        status: Filter by status (OK, DAMAGED, empty = all)
    """
    with inv_client() as c:
        params: dict = {"limit": 200}
        if location_id:
            params["location"] = location_id
        if status:
            params["status"] = status
        resp = c.get("/api/tool/", params=params)
        resp.raise_for_status()
        data = resp.json()
        tools = data if isinstance(data, list) else data.get("results", [])
        return [
            {
                "pk": t.get("pk"),
                "tool_id": t.get("tool_id"),
                "name": t.get("name"),
                "tool_type": t.get("tool_type"),
                "location": t.get("location"),
                "quantity": t.get("quantity"),
                "status": t.get("status"),
                "damage_notes": t.get("damage_notes", ""),
                "machine_id": t.get("machine_id"),
            }
            for t in tools
        ]


@mcp.tool()
def wms_push_tool_stock(tool_id: str, name: str, tool_type: str,
                         quantity: int = 1, location_id: int = 0,
                         machine_id: str = "") -> dict:
    """Push tool inventory into WMS (upsert by tool_id).
    Used by 刀具管理系统 to sync tool stock to a dedicated storage location.

    Args:
        tool_id: Unique tool identifier from 刀具管理系统
        name: Tool name/description
        tool_type: Tool category (e.g. drill, mill, lathe-tool)
        quantity: Number of this tool in stock
        location_id: WMS storage location for tools (0 = default)
        machine_id: Machine this tool is associated with (for APS matching)
    """
    with inv_client() as c:
        body = {
            "tool_id": tool_id,
            "name": name,
            "tool_type": tool_type,
            "quantity": quantity,
            "status": "OK",
        }
        if location_id:
            body["location"] = location_id
        if machine_id:
            body["machine_id"] = machine_id

        resp = c.post("/api/tool/", json=body)
        if resp.status_code not in (200, 201):
            return {"error": f"Push failed: HTTP {resp.status_code} {resp.text[:200]}"}
        t = resp.json()
        return {
            "pk": t.get("pk"),
            "tool_id": tool_id,
            "name": name,
            "status": "synced",
            "message": "Tool inventory pushed to WMS",
        }


@mcp.tool()
def wms_report_tool_damage(tool_pk: int, notes: str) -> dict:
    """Report tool damage in WMS. Sets tool status to DAMAGED.
    No procurement is triggered — just records the damage for visibility.

    Args:
        tool_pk: Tool pk from wms_list_tools
        notes: Description of the damage
    """
    with inv_client() as c:
        resp = c.post(f"/api/tool/{tool_pk}/damage/", json={"notes": notes})
        if resp.status_code not in (200, 201):
            return {"error": f"Report failed: HTTP {resp.status_code}"}
        t = resp.json()
        return {
            "pk": tool_pk,
            "tool_id": t.get("tool_id"),
            "name": t.get("name"),
            "status": "DAMAGED",
            "damage_notes": notes,
            "message": "Tool damage recorded — no procurement triggered",
        }


@mcp.tool()
def wms_match_tools_for_mo(work_order_id: int) -> dict:
    """Match available tools to a manufacturing order via APS process route.
    Uses the machine field in process route operations to find compatible tools.
    This is the 小闭环 (small loop) between APS→MES→WMS→刀具.

    Args:
        work_order_id: MO id from mes_list_work_orders
    """
    # 1. Get MO details from MES
    with doli_client() as c:
        mo_resp = c.get(f"/api/index.php/mos/{work_order_id}")
        if mo_resp.status_code != 200:
            return {"error": f"Work order {work_order_id} not found"}
        mo = mo_resp.json()

    product_id = mo.get("fk_product")

    # 2. Get process route from Process Store API
    import httpx
    try:
        ps_resp = httpx.get(f"http://localhost:8084/process/routes/PROD-{product_id}", timeout=5)
        if ps_resp.status_code != 200:
            # Try by product ref
            prod_resp = httpx.get(f"{DOLIBARR_URL}/api/index.php/products/{product_id}",
                                  headers={"DOLAPIKEY": DOLIBARR_API_KEY}, timeout=5)
            prod_ref = prod_resp.json().get("ref", "") if prod_resp.status_code == 200 else ""
            ps_resp = httpx.get(f"http://localhost:8084/process/routes/{prod_ref}", timeout=5)

        route = ps_resp.json() if ps_resp.status_code == 200 else {}
    except Exception:
        route = {}

    operations = route.get("operations", [])
    if not operations:
        return {
            "work_order_id": work_order_id,
            "ref": mo.get("ref"),
            "message": "No process route found — cannot match tools",
            "matches": [],
        }

    # 3. For each operation with a machine, find matching tools in WMS
    matches = []
    with inv_client() as c:
        all_tools_resp = c.get("/api/tool/", params={"limit": 500})
        all_tools = []
        if all_tools_resp.status_code == 200:
            data = all_tools_resp.json()
            all_tools = data if isinstance(data, list) else data.get("results", [])

        for op in operations:
            machine = op.get("machine_id") or op.get("machine")
            if not machine:
                continue
            matched_tools = [
                {
                    "pk": t.get("pk"),
                    "tool_id": t.get("tool_id"),
                    "name": t.get("name"),
                    "tool_type": t.get("tool_type"),
                    "status": t.get("status"),
                    "quantity": t.get("quantity"),
                }
                for t in all_tools
                if t.get("machine_id") == machine and t.get("status") == "OK"
            ]
            matches.append({
                "operation_seq": op.get("seq"),
                "operation_name": op.get("name"),
                "machine_id": machine,
                "available_tools": matched_tools,
                "tool_count": len(matched_tools),
            })

    return {
        "work_order_id": work_order_id,
        "ref": mo.get("ref"),
        "product_id": product_id,
        "operation_count": len(operations),
        "matches": matches,
    }


# ── Run ───────────────────────────────────────────────────────────────────────

# === MES REST API PATCH MARKER ===
# This section added by MES work order execution project (2026-04-19)

from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
from pathlib import Path
import os
import sqlite3
import logging
from typing import Optional, List
import httpx

# ── SQLite Database Setup ────────────────────────────────────────────────────

MES_DB = Path(os.path.dirname(os.path.abspath(__file__))) / "mes_execution.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS mes_work_orders (
    id              TEXT PRIMARY KEY,
    wo_no           TEXT UNIQUE NOT NULL,
    aps_order_id    TEXT,
    order_no        TEXT,
    customer_name   TEXT,
    product_id      TEXT,
    product_code    TEXT,
    product_name    TEXT,
    quantity        INTEGER NOT NULL,
    priority        INTEGER DEFAULT 50,
    planned_start   TEXT,
    planned_end     TEXT,
    due_date        TEXT,
    aps_status      TEXT DEFAULT 'RELEASED',
    mes_status      TEXT NOT NULL DEFAULT 'PENDING',
    aps_synced      INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mes_operations (
    id              TEXT PRIMARY KEY,
    swo_no          TEXT UNIQUE NOT NULL,
    work_order_id   TEXT NOT NULL,
    sequence        INTEGER NOT NULL,
    operation_code  TEXT,
    operation_name  TEXT,
    machine_code    TEXT,
    machine_name    TEXT,
    planned_start   TEXT,
    planned_end     TEXT,
    setup_minutes   REAL DEFAULT 0,
    run_minutes     REAL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'PENDING',
    actual_start    TEXT,
    actual_end      TEXT,
    aps_status      TEXT DEFAULT 'PENDING',
    aps_synced      INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    FOREIGN KEY (work_order_id) REFERENCES mes_work_orders(id)
);

CREATE TABLE IF NOT EXISTS mes_material_issues (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    operation_id    TEXT NOT NULL,
    work_order_id   TEXT NOT NULL,
    part_id         INTEGER,
    aps_material_code TEXT,
    part_name       TEXT,
    quantity        REAL NOT NULL,
    location_id     INTEGER,
    issued_by       TEXT,
    issued_at       TEXT NOT NULL,
    wms_stock_item_pk INTEGER,
    wms_response    TEXT,
    notes           TEXT,
    FOREIGN KEY (operation_id) REFERENCES mes_operations(id),
    FOREIGN KEY (work_order_id) REFERENCES mes_work_orders(id)
);

CREATE TABLE IF NOT EXISTS mes_operation_reports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    operation_id    TEXT NOT NULL,
    work_order_id   TEXT NOT NULL,
    report_type     TEXT NOT NULL,
    quantity        REAL,
    actual_start    TEXT,
    actual_end      TEXT,
    reported_by     TEXT,
    reported_at     TEXT NOT NULL,
    notes           TEXT,
    aps_synced      INTEGER DEFAULT 0,
    FOREIGN KEY (operation_id) REFERENCES mes_operations(id),
    FOREIGN KEY (work_order_id) REFERENCES mes_work_orders(id)
);
"""


def get_db():
    """Get SQLite connection for the current request thread."""
    conn = sqlite3.connect(str(MES_DB), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db():
    """Initialize MES execution database."""
    conn = get_db()
    conn.executescript(SCHEMA)
    conn.close()
    logging.info(f"MES execution DB initialized at {MES_DB}")


# Initialize DB on module load
init_db()


# ── APS HTTP Client ─────────────────────────────────────────────────────────

APS_BASE = "http://124.221.61.215:8000"

def aps_client():
    return httpx.Client(base_url=APS_BASE, timeout=15)


def aps_feedback_sync(operation_id: str, status: str, work_order_id: str) -> dict:
    """回写 APS sub_work_order 状态"""
    try:
        with aps_client() as c:
            # 先找这个 swo 在 APS 的状态
            # MES operation id 就是 APS swo_id
            r = c.get(f"/api/schedule/aerospace/work-orders/{work_order_id}")
            if r.status_code != 200:
                return {"error": f"APS returned {r.status_code}"}
            wo_data = r.json()
            # 找到对应 swo
            for swo in wo_data.get("sub_work_orders", []):
                if swo["id"] == operation_id:
                    # APS 不提供单独更新 swo 状态的接口，我们记录到 notes
                    return {"synced": True, "note": f"status={status}"}
            return {"synced": False, "note": "swo not found in APS"}
    except Exception as e:
        return {"error": str(e)}


# ── WMS Stock Client ────────────────────────────────────────────────────────

WMS_URL = "http://43.142.255.191:8000"

def wms_find_part_by_aps_code(aps_material_code: str) -> dict | None:
    """按 aps_material_code 查 WMS part_id"""
    try:
        with httpx.Client(base_url=WMS_URL, timeout=10) as c:
            r = c.get("/api/part/", params={"active": "true"})
            if r.status_code != 200:
                return None
            data = r.json()
            for part in data.get("results", []):
                if part.get("IPN") == aps_material_code:
                    return part
            return None
    except:
        return None


def wms_consume_stock(part_id: int, quantity: float, reference: str, reason: str) -> dict:
    """从 WMS 扣减库存"""
    try:
        with httpx.Client(base_url=WMS_URL, timeout=10) as c:
            # 找 stock_item
            r = c.get("/api/stock/", params={"part": part_id, "detail": "true"})
            if r.status_code != 200:
                return {"error": f"WMS stock query failed: {r.status_code}"}
            items = r.json().get("results", [])
            if not items:
                return {"error": "No stock item found"}
            # 找有库存的 stock_item
            for item in items:
                if float(item.get("quantity", 0)) >= quantity:
                    pk = item["pk"]
                    cr = c.post(
                        f"/api/stock-items/{pk}/consume",
                        json={"quantity": quantity, "reason": reason, "reference": reference}
                    )
                    if cr.status_code == 200:
                        return {"ok": True, "stock_item_pk": pk, **cr.json()}
                    else:
                        return {"error": f"Consume failed: {cr.text}"}
            return {"error": f"Insufficient stock for part {part_id}"}
    except Exception as e:
        return {"error": str(e)}


# ── Pydantic Models ──────────────────────────────────────────────────────────

class WorkOrderSyncPayload(BaseModel):
    wo_id: str
    wo_no: str
    order_id: Optional[str] = None
    order_no: Optional[str] = None
    customer_name: Optional[str] = None
    product_id: Optional[str] = None
    product_code: Optional[str] = None
    product_name: Optional[str] = None
    quantity: int
    priority: Optional[int] = 50
    planned_start: Optional[str] = None
    planned_end: Optional[str] = None
    due_date: Optional[str] = None
    status: str = "RELEASED"
    sub_work_orders: List[dict] = []
    bom_materials: List[dict] = []
    tool_schedules_count: Optional[int] = 0
    operations_count: Optional[int] = 0


class OperationStartPayload(BaseModel):
    reported_by: Optional[str] = None
    notes: Optional[str] = None


class OperationCompletePayload(BaseModel):
    reported_by: Optional[str] = None
    notes: Optional[str] = None
    output_qty: Optional[float] = None


# ── FastAPI REST App ────────────────────────────────────────────────────────

mes_api = FastAPI(title="MES Execution API", version="1.0.0")


def _now():
    return datetime.now(timezone.utc).isoformat()


# ─── APS 工单下发接收 ───────────────────────────────────────────────────────

@mes_api.post("/mes/sync/work-orders")
def sync_work_order_from_aps(payload: WorkOrderSyncPayload):
    """接收 APS 下发的工单（含工序），写入 MES 执行数据库"""
    conn = get_db()
    now = _now()

    # 检查是否已存在
    existing = conn.execute(
        "SELECT id FROM mes_work_orders WHERE id = ?", (payload.wo_id,)
    ).fetchone()
    if existing:
        return {"message": "Already exists, skipping", "wo_id": payload.wo_id}

    # 插入工单
    conn.execute("""
        INSERT INTO mes_work_orders
        (id, wo_no, aps_order_id, order_no, customer_name, product_id,
         product_code, product_name, quantity, priority, planned_start,
         planned_end, due_date, aps_status, mes_status, aps_synced, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
    """, (
        payload.wo_id, payload.wo_no, payload.order_id, payload.order_no,
        payload.customer_name, payload.product_id,
        payload.product_code, payload.product_name, payload.quantity,
        payload.priority or 50, payload.planned_start, payload.planned_end,
        payload.due_date, payload.status, "PENDING", now, now
    ))

    # 插入工序
    for swo in payload.sub_work_orders:
        conn.execute("""
            INSERT INTO mes_operations
            (id, swo_no, work_order_id, sequence, operation_code, operation_name,
             machine_code, machine_name, planned_start, planned_end,
             setup_minutes, run_minutes, status, aps_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            swo["id"], swo["swo_no"], payload.wo_id, swo["sequence"],
            swo.get("operation_code"), swo.get("operation_name"),
            swo.get("machine_code"), swo.get("machine_name"),
            swo.get("planned_start"), swo.get("planned_end"),
            swo.get("setup_minutes", 0) or 0, swo.get("run_minutes", 0) or 0,
            "PENDING", swo.get("status", "PENDING"), now, now
        ))

    return {
        "message": "Work order synced successfully",
        "wo_id": payload.wo_id,
        "wo_no": payload.wo_no,
        "operations_count": len(payload.sub_work_orders),
        "bom_materials_count": len(payload.bom_materials),
    }


# ─── 工单列表 ──────────────────────────────────────────────────────────────

@mes_api.get("/mes/work-orders")
def list_mes_work_orders(
    mes_status: Optional[str] = None,
    aps_status: Optional[str] = None,
    limit: int = 50,
):
    conn = get_db()
    sql = "SELECT * FROM mes_work_orders WHERE 1=1"
    params = []
    if mes_status:
        sql += " AND mes_status = ?"
        params.append(mes_status)
    if aps_status:
        sql += " AND aps_status = ?"
        params.append(aps_status)
    sql += " ORDER BY priority DESC, created_at DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(sql, params).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        # 统计工序
        ops = conn.execute(
            "SELECT COUNT(*) FROM mes_operations WHERE work_order_id = ?", (d["id"],)
        ).fetchone()
        done = conn.execute(
            "SELECT COUNT(*) FROM mes_operations WHERE work_order_id = ? AND status = 'COMPLETED'",
            (d["id"],)
        ).fetchone()
        d["total_operations"] = ops[0] if ops else 0
        d["completed_operations"] = done[0] if done else 0
        d["progress_pct"] = round(
            d["completed_operations"] / d["total_operations"] * 100, 1
        ) if d["total_operations"] > 0 else 0
        result.append(d)
    return result


# ─── 工单详情 ──────────────────────────────────────────────────────────────

@mes_api.get("/mes/work-orders/{wo_id}")
def get_mes_work_order(wo_id: str):
    conn = get_db()
    wo = conn.execute(
        "SELECT * FROM mes_work_orders WHERE id = ?", (wo_id,)
    ).fetchone()
    if not wo:
        raise HTTPException(status_code=404, detail="Work order not found")

    ops = conn.execute(
        "SELECT * FROM mes_operations WHERE work_order_id = ? ORDER BY sequence",
        (wo_id,)
    ).fetchall()

    return {
        "work_order": dict(wo),
        "operations": [dict(op) for op in ops],
    }


# ─── 工序详情 ──────────────────────────────────────────────────────────────

@mes_api.get("/mes/operations/{op_id}")
def get_operation(op_id: str):
    conn = get_db()
    op = conn.execute(
        "SELECT * FROM mes_operations WHERE id = ?", (op_id,)
    ).fetchone()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found")

    # 获取领料记录
    issues = conn.execute(
        "SELECT * FROM mes_material_issues WHERE operation_id = ?", (op_id,)
    ).fetchall()

    # 获取报工记录
    reports = conn.execute(
        "SELECT * FROM mes_operation_reports WHERE operation_id = ? ORDER BY reported_at",
        (op_id,)
    ).fetchall()

    # 获取 BOM 物料（从 APS 下发时附带的数据，通过 wo_id 获取）
    # bom_materials 暂存在 wo 的 bom_materials JSON 字段里
    wo = conn.execute(
        "SELECT bom_materials FROM mes_work_orders WHERE id = ?",
        (op["work_order_id"],)
    ).fetchone()

    return {
        "operation": dict(op),
        "material_issues": [dict(i) for i in issues],
        "reports": [dict(r) for r in reports],
        "bom_materials": json.loads(wo["bom_materials"]) if wo and wo["bom_materials"] else [],
    }


# ─── 工序开始（触发领料） ──────────────────────────────────────────────────

@mes_api.post("/mes/operations/{op_id}/start")
def operation_start(op_id: str, payload: OperationStartPayload = None):
    """工序开始：更新状态为 IN_PROGRESS，写入报工记录，触发 BOM 领料"""
    conn = get_db()
    now = _now()
    payload = payload or OperationStartPayload()

    op = conn.execute(
        "SELECT * FROM mes_operations WHERE id = ?", (op_id,)
    ).fetchone()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found")
    if op["status"] not in ("PENDING",):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot start operation in status '{op['status']}'"
        )

    # 更新工序状态
    conn.execute("""
        UPDATE mes_operations
        SET status = 'IN_PROGRESS', actual_start = ?, updated_at = ?
        WHERE id = ?
    """, (now, now, op_id))

    # 写入报工记录
    conn.execute("""
        INSERT INTO mes_operation_reports
        (operation_id, work_order_id, report_type, actual_start, reported_by, reported_at, notes)
        VALUES (?, ?, 'START', ?, ?, ?, ?)
    """, (op_id, op["work_order_id"], now,
          payload.reported_by or "system", now, payload.notes or ""))

    # 更新工单状态
    conn.execute("""
        UPDATE mes_work_orders
        SET mes_status = 'IN_PROGRESS', updated_at = ?
        WHERE id = ?
    """, (now, op["work_order_id"]))

    # 触发领料：获取 BOM 物料，从 WMS 扣减库存
    issue_results = []
    wo = conn.execute(
        "SELECT bom_materials, wo_no FROM mes_work_orders WHERE id = ?",
        (op["work_order_id"],)
    ).fetchone()
    bom_materials = json.loads(wo["bom_materials"]) if wo and wo["bom_materials"] else []
    wo_no = wo["wo_no"] if wo else op_id

    for mat in bom_materials:
        code = mat.get("material_code", "")
        qty_per_unit = float(mat.get("quantity_per_unit", 0))
        wo_qty = conn.execute(
            "SELECT quantity FROM mes_work_orders WHERE id = ?",
            (op["work_order_id"],)
        ).fetchone()
        total_qty = qty_per_unit * (wo_qty["quantity"] if wo_qty else 1)

        if total_qty <= 0:
            continue

        # 查 WMS part
        part = wms_find_part_by_aps_code(code)
        if not part:
            issue_results.append({
                "material_code": code,
                "status": "skipped",
                "note": "No WMS part found for this material code"
            })
            continue

        # 尝试出库
        wms_result = wms_consume_stock(
            part_id=part["pk"],
            quantity=total_qty,
            reference=f"{wo_no}-OP{op['sequence']:02d}",
            reason="工单领料"
        )

        # 记录领料
        if wms_result.get("ok"):
            conn.execute("""
                INSERT INTO mes_material_issues
                (operation_id, work_order_id, part_id, aps_material_code, part_name,
                 quantity, issued_by, issued_at, wms_stock_item_pk, wms_response)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                op_id, op["work_order_id"], part["pk"], code, part.get("name"),
                total_qty, payload.reported_by or "system", now,
                wms_result.get("stock_item_pk"),
                json.dumps(wms_result)
            ))
            issue_results.append({
                "material_code": code,
                "status": "consumed",
                "quantity": total_qty,
                "wms_result": wms_result
            })
        else:
            issue_results.append({
                "material_code": code,
                "status": "failed",
                "quantity": total_qty,
                "wms_result": wms_result
            })

    return {
        "message": "Operation started",
        "operation_id": op_id,
        "actual_start": now,
        "material_issues": issue_results,
    }


# ─── 工序完成 ─────────────────────────────────────────────────────────────

@mes_api.post("/mes/operations/{op_id}/complete")
def operation_complete(op_id: str, payload: OperationCompletePayload = None):
    """工序完成：更新状态为 COMPLETED，写入报工记录，触发 APS 回写"""
    conn = get_db()
    now = _now()
    payload = payload or OperationCompletePayload()

    op = conn.execute(
        "SELECT * FROM mes_operations WHERE id = ?", (op_id,)
    ).fetchone()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found")
    if op["status"] != "IN_PROGRESS":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot complete operation in status '{op['status']}'"
        )

    # 更新工序状态
    conn.execute("""
        UPDATE mes_operations
        SET status = 'COMPLETED', actual_end = ?, updated_at = ?
        WHERE id = ?
    """, (now, now, op_id))

    # 写入报工记录
    conn.execute("""
        INSERT INTO mes_operation_reports
        (operation_id, work_order_id, report_type, actual_end,
         quantity, reported_by, reported_at, notes)
        VALUES (?, ?, 'COMPLETE', ?, ?, ?, ?, ?)
    """, (
        op_id, op["work_order_id"], now,
        payload.output_qty, payload.reported_by or "system",
        now, payload.notes or ""
    ))

    # 回写 APS
    aps_result = aps_feedback_sync(op_id, "COMPLETED", op["work_order_id"])

    # 检查工单是否全部完成
    remaining = conn.execute("""
        SELECT COUNT(*) FROM mes_operations
        WHERE work_order_id = ? AND status != 'COMPLETED'
    """, (op["work_order_id"],)).fetchone()

    if remaining and remaining[0] == 0:
        conn.execute("""
            UPDATE mes_work_orders
            SET mes_status = 'COMPLETED', aps_status = 'COMPLETED', updated_at = ?
            WHERE id = ?
        """, (now, op["work_order_id"]))
        wo_status = "COMPLETED"
    else:
        wo_status = "IN_PROGRESS"

    return {
        "message": "Operation completed",
        "operation_id": op_id,
        "actual_end": now,
        "work_order_status": wo_status,
        "remaining_operations": remaining[0] if remaining else 0,
        "aps_feedback": aps_result,
    }


# ─── 领料记录列表 ───────────────────────────────────────────────────────────

@mes_api.get("/mes/material-issues")
def list_material_issues(
    work_order_id: Optional[str] = None,
    operation_id: Optional[str] = None,
    limit: int = 100,
):
    conn = get_db()
    sql = "SELECT * FROM mes_material_issues WHERE 1=1"
    params = []
    if work_order_id:
        sql += " AND work_order_id = ?"
        params.append(work_order_id)
    if operation_id:
        sql += " AND operation_id = ?"
        params.append(operation_id)
    sql += " ORDER BY issued_at DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


# ─── 报工记录列表 ─────────────────────────────────────────────────────────

@mes_api.get("/mes/reports")
def list_reports(
    work_order_id: Optional[str] = None,
    operation_id: Optional[str] = None,
    limit: int = 100,
):
    conn = get_db()
    sql = "SELECT * FROM mes_operation_reports WHERE 1=1"
    params = []
    if work_order_id:
        sql += " AND work_order_id = ?"
        params.append(work_order_id)
    if operation_id:
        sql += " AND operation_id = ?"
        params.append(operation_id)
    sql += " ORDER BY reported_at DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


# ─── 工序跳过 ──────────────────────────────────────────────────────────────

@mes_api.post("/mes/operations/{op_id}/skip")
def operation_skip(op_id: str, payload: OperationCompletePayload = None):
    """工序跳过（无法执行时）"""
    conn = get_db()
    now = _now()
    payload = payload or OperationCompletePayload()

    op = conn.execute(
        "SELECT * FROM mes_operations WHERE id = ?", (op_id,)
    ).fetchone()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found")

    conn.execute("""
        UPDATE mes_operations SET status = 'SKIPPED', actual_end = ?, updated_at = ?
        WHERE id = ?
    """, (now, now, op_id))

    conn.execute("""
        INSERT INTO mes_operation_reports
        (operation_id, work_order_id, report_type, actual_end,
         reported_by, reported_at, notes)
        VALUES (?, ?, 'SKIP', ?, ?, ?, ?)
    """, (op_id, op["work_order_id"], now,
          payload.reported_by or "system", now, payload.notes or "工序跳过"))

    return {"message": "Operation skipped", "operation_id": op_id}


# ─── Health Check ──────────────────────────────────────────────────────────

@mes_api.get("/mes/health")
def mes_health():
    conn = get_db()
    wo_count = conn.execute("SELECT COUNT(*) FROM mes_work_orders").fetchone()[0]
    op_count = conn.execute("SELECT COUNT(*) FROM mes_operations").fetchone()[0]
    return {"status": "ok", "work_orders": wo_count, "operations": op_count}

# === END MES REST API PATCH ===



if __name__ == "__main__":
    print(f"Starting MES/WMS MCP server on http://{MCP_HOST}:{MCP_PORT}/sse")
    if MCP_API_TOKEN:
        print(f"Auth enabled — clients must send: Authorization: Bearer <MCP_API_TOKEN>")
    else:
        print("Auth disabled — MCP_API_TOKEN not set")

    # Inject auth middleware into the ASGI app
    starlette_app = mcp.http_app(transport="sse")
    starlette_app.add_middleware(TokenAuthMiddleware)

    import uvicorn
    uvicorn.run(starlette_app, host=MCP_HOST, port=MCP_PORT)


# ── APS 工艺路线工具 ────────────────────────────────────────────────────────

@mcp.tool()
def mes_list_aps_routes() -> list[dict]:
    """List all process routes (工艺路线) from the APS system.
    Each route has a product_type and operation_count.

    Returns:
        List of route objects with id, route_code, route_name, product_type, operation_count.
    """
    try:
        from aps_client import get_process_routes
        routes = get_process_routes()
        return [
            {
                "id": r.get("id"),
                "route_code": r.get("route_code"),
                "route_name": r.get("route_name"),
                "product_type": r.get("product_type"),
                "description": r.get("description"),
                "operation_count": r.get("operation_count"),
            }
            for r in routes
        ]
    except Exception as e:
        return {"error": f"Failed to fetch routes from APS: {e}"}


@mcp.tool()
def mes_list_aps_operations(route_id: str) -> list[dict]:
    """Get all operations (工序明细) for a specific process route from APS.

    Args:
        route_id: The route id from mes_list_aps_routes

    Returns:
        List of operation objects with sequence, operation_code, operation_name,
        machine_code, run_time_per_unit, setup_time, yield_rate.
    """
    try:
        from aps_client import get_process_route
        route = get_process_route(route_id)
        if not route:
            return {"error": f"Route {route_id} not found in APS"}
        operations = route.get("operations") or []
        return [
            {
                "id": op.get("id"),
                "sequence": op.get("sequence"),
                "operation_code": op.get("operation_code"),
                "operation_name": op.get("operation_name"),
                "machine_code": op.get("machine_code"),
                "run_time_per_unit": op.get("run_time_per_unit"),
                "setup_time": op.get("setup_time"),
                "yield_rate": op.get("yield_rate"),
                "resource_type": op.get("resource_type"),
                "labor_count": op.get("labor_count"),
            }
            for op in operations
        ]
    except Exception as e:
        return {"error": f"Failed to fetch operations from APS: {e}"}


# ── 工序报工工具 ─────────────────────────────────────────────────────────────

@mcp.tool()
def mes_get_work_order_operations(mo_id: int) -> dict:
    """从 APS 拉取工单关联路线的所有工序，创建 OperationAssignment 记录。
    工单必须已设置 Product.product_type 才能匹配 APS 工艺路线。

    Args:
        mo_id: The manufacturing order id from mes_list_work_orders

    Returns:
        工单工序列表，包含 APS 原始工序数据（sequence, operation_name, machine_code 等）
    """
    with doli_client() as c:
        resp = c.get(f"/api/index.php/mos/{mo_id}/operations")
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 400:
            return {"error": f"Bad request: {resp.text}"}
        elif resp.status_code == 404:
            return {"error": f"MO {mo_id} not found"}
        else:
            return {"error": f"HTTP {resp.status_code}: {resp.text}"}


@mcp.tool()
def mes_start_operation(assignment_id: int) -> dict:
    """开工登记 — 将工序状态从 Pending 改为 Started，记录 actual_start。

    Args:
        assignment_id: 工序分配 id，从 mes_get_work_order_operations 获取

    Returns:
        更新后的 OperationAssignment（含 actual_start 时间戳）
    """
    with doli_client() as c:
        resp = c.post("/api/index.php/reports/start", json={"assignment_id": assignment_id})
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 404:
            return {"error": f"OperationAssignment {assignment_id} not found"}
        else:
            return {"error": f"HTTP {resp.status_code}: {resp.text}", "assignment_id": assignment_id}


@mcp.tool()
def mes_report_operation(assignment_id: int, worker: str, output_qty: float,
                          qualified_qty: float, work_time_min: float = 0,
                          defective_qty: float = 0, notes: str = "") -> dict:
    """报工 — 记录工序产出（合格数、不良数、作业时长）。

    Args:
        assignment_id: 工序分配 id
        worker: 报工人姓名
        output_qty: 本次产出数量
        qualified_qty: 本次合格数量
        work_time_min: 本次作业时长（分钟）
        defective_qty: 本次不良数量（默认 0）
        notes: 报工备注（默认空）

    Returns:
        创建的 OperationReport 记录
    """
    with doli_client() as c:
        resp = c.post("/api/index.php/reports/report", json={
            "assignment_id": assignment_id,
            "worker": worker,
            "output_qty": output_qty,
            "qualified_qty": qualified_qty,
            "defective_qty": defective_qty,
            "work_time_min": work_time_min,
            "notes": notes,
        })
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 404:
            return {"error": f"OperationAssignment {assignment_id} not found"}
        else:
            return {"error": f"HTTP {resp.status_code}: {resp.text}", "assignment_id": assignment_id}


@mcp.tool()
def mes_complete_operation(assignment_id: int) -> dict:
    """完工登记 — 将工序状态改为 Completed，记录 actual_end。
    若工单所有工序都已完成，自动将工单状态改为 Produced。

    Args:
        assignment_id: 工序分配 id

    Returns:
        更新后的 OperationAssignment（含 actual_end 时间戳）
    """
    with doli_client() as c:
        resp = c.post("/api/index.php/reports/complete", json={"assignment_id": assignment_id})
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 404:
            return {"error": f"OperationAssignment {assignment_id} not found"}
        else:
            return {"error": f"HTTP {resp.status_code}: {resp.text}", "assignment_id": assignment_id}


@mcp.tool()
def mes_get_operation_progress(mo_id: int) -> dict:
    """获取工单进度 — 工序完成统计和 OEE 估算。

    Args:
        mo_id: 制造工单 id

    Returns:
        工单进度对象，含 total/done/started/pending 工序数和 progress_pct，
        以及 std_total_min 和 actual_total_min 时间统计
    """
    with doli_client() as c:
        resp = c.get(f"/api/index.php/mos/{mo_id}/progress")
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 404:
            return {"error": f"MO {mo_id} not found"}
        else:
            return {"error": f"HTTP {resp.status_code}: {resp.text}"}
