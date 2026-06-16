"""
Seed demo data into InvenTree (WMS) and Dolibarr (MES).

Story: Work Order "PCB Assembly - Batch 42" needs 3 materials.
- Resistor 10kΩ  : needs 500, stock = 12  → CRITICAL
- Capacitor 100μF: needs 200, stock = 340 → OK
- IC ATmega328P  : needs 100, stock = 8   → LOW

Idempotent: safe to run multiple times.
"""

import httpx
import sys
from config import INVENTREE_URL, INVENTREE_TOKEN, DOLIBARR_URL, DOLIBARR_API_KEY

inv = httpx.Client(
    base_url=INVENTREE_URL,
    headers={"Authorization": f"Token {INVENTREE_TOKEN}"},
    timeout=30,
)
doli = httpx.Client(
    base_url=DOLIBARR_URL,
    headers={"DOLAPIKEY": DOLIBARR_API_KEY, "Accept-Encoding": "identity"},
    timeout=30,
)


def inv_list(path, **params):
    r = inv.get(path, params=params)
    r.raise_for_status()
    data = r.json()
    return data if isinstance(data, list) else data.get("results", [])


def inv_post(label, path, payload):
    r = inv.post(path, json=payload)
    if r.status_code not in (200, 201):
        print(f"  ✗ {label}: {r.status_code} {r.text[:200]}")
        sys.exit(1)
    data = r.json()
    if isinstance(data, list):
        data = data[0]
    rid = data.get("pk") or data.get("id")
    print(f"  ✓ {label} (id={rid})")
    return rid


def doli_post(label, path, payload):
    r = doli.post(path, json=payload)
    if r.status_code not in (200, 201):
        print(f"  ✗ {label}: {r.status_code} {r.text[:200]}")
        sys.exit(1)
    rid = r.json()
    if isinstance(rid, dict):
        rid = rid.get("id") or rid.get("pk")
    print(f"  ✓ {label} (id={rid})")
    return int(rid)


def find_by_name(items, name, key="name"):
    for item in items:
        if item.get(key) == name:
            return item.get("pk") or item.get("id")
    return None


# ── InvenTree ────────────────────────────────────────────────────────────────

print("\n=== InvenTree (WMS) ===")

# 1. Part category
cats = inv_list("/api/part/category/")
cat_id = find_by_name(cats, "Electronic Components")
if cat_id:
    print(f"  ~ Exists  Category: Electronic Components (id={cat_id})")
else:
    cat_id = inv_post("Category: Electronic Components", "/api/part/category/", {
        "name": "Electronic Components", "description": "Demo components for PCB assembly",
    })

# 2. Parts
all_parts = inv_list("/api/part/", active=True)
parts_meta = [
    {"name": "Resistor 10kΩ",   "description": "10kΩ 1/4W SMD resistor (0402)",          "minimum_stock": 100, "stock_qty": 12},
    {"name": "Capacitor 100μF", "description": "100μF 16V electrolytic capacitor",        "minimum_stock": 100, "stock_qty": 340},
    {"name": "IC ATmega328P",   "description": "ATmega328P-PU 8-bit AVR microcontroller", "minimum_stock": 50,  "stock_qty": 8},
]
part_ids = []
for pm in parts_meta:
    pid = find_by_name(all_parts, pm["name"])
    if pid:
        print(f"  ~ Exists  Part: {pm['name']} (id={pid})")
    else:
        pid = inv_post(f"Part: {pm['name']}", "/api/part/", {
            "name": pm["name"], "description": pm["description"],
            "category": cat_id, "minimum_stock": pm["minimum_stock"],
            "active": True, "purchaseable": True, "trackable": False,
        })
    part_ids.append(pid)

# 3. Stock items
stock_qtys = [12, 340, 8]
for pid, qty in zip(part_ids, stock_qtys):
    existing = inv_list("/api/stock/", part=pid)
    if existing:
        print(f"  ~ Exists  Stock for part {pid}")
    else:
        inv_post(f"Stock part {pid} qty={qty}", "/api/stock/", {"part": pid, "quantity": qty})

# 4. Supplier
all_companies = inv_list("/api/company/", is_supplier=True)
supplier_id = find_by_name(all_companies, "Shenzhen Electronics Co.")
if supplier_id:
    print(f"  ~ Exists  Supplier: Shenzhen Electronics Co. (id={supplier_id})")
else:
    supplier_id = inv_post("Supplier: Shenzhen Electronics Co.", "/api/company/", {
        "name": "Shenzhen Electronics Co.", "description": "Primary electronic components supplier",
        "is_supplier": True, "is_customer": False,
    })

# 5. Supplier parts
sku_map = [("SE-R10K-0402", 0.02), ("SE-C100U-16V", 0.15), ("SE-ATMEGA328P", 3.50)]
for pid, (sku, price) in zip(part_ids, sku_map):
    existing = inv_list("/api/company/part/", part=pid, supplier=supplier_id)
    if existing:
        print(f"  ~ Exists  SupplierPart {sku}")
    else:
        inv_post(f"SupplierPart {sku}", "/api/company/part/", {
            "part": pid, "supplier": supplier_id, "SKU": sku,
            "price": str(price), "price_currency": "USD",
        })

print(f"\n  InvenTree part IDs: {part_ids}, supplier ID: {supplier_id}")


# ── Dolibarr ─────────────────────────────────────────────────────────────────

print("\n=== Dolibarr (MES) ===")

def doli_search(path, match_fn, limit=100):
    """Fetch list from Dolibarr and find first item matching match_fn."""
    r = doli.get(path, params={"limit": limit})
    if r.status_code != 200:
        return None
    data = r.json()
    if not isinstance(data, list):
        return None
    for item in data:
        if match_fn(item):
            return int(item.get("id") or 0) or None
    return None

def find_doli_product(ref):
    return doli_search("/api/index.php/products", lambda x: x.get("ref") == ref)

def find_doli_bom(product_id):
    return doli_search("/api/index.php/boms", lambda x: str(x.get("fk_product")) == str(product_id))

def find_doli_mo(product_id):
    return doli_search("/api/index.php/mos", lambda x: str(x.get("fk_product")) == str(product_id))

# Component products
doli_specs = [
    ("COMP-R10K",   "Resistor 10kΩ"),
    ("COMP-C100U",  "Capacitor 100μF"),
    ("COMP-ATMEGA", "IC ATmega328P"),
]
doli_part_ids = []
for ref, label in doli_specs:
    pid = find_doli_product(ref)
    if pid:
        print(f"  ~ Exists  Product: {ref} (id={pid})")
    else:
        pid = doli_post(f"Product: {ref}", "/api/index.php/products", {
            "ref": ref, "label": label, "type": 1, "status": 1, "status_buy": 1,
        })
    doli_part_ids.append(pid)

# Finished product
finished_id = find_doli_product("PCB-X100")
if finished_id:
    print(f"  ~ Exists  Product: PCB-X100 (id={finished_id})")
else:
    finished_id = doli_post("Product: PCB-X100", "/api/index.php/products", {
        "ref": "PCB-X100", "label": "PCB Board X100", "type": 1,
        "status": 1, "status_buy": 0,
        "description": "Main controller PCB board, batch production unit",
    })

# BOM
bom_id = find_doli_bom(finished_id)
if bom_id:
    print(f"  ~ Exists  BOM for PCB-X100 (id={bom_id})")
else:
    # Create BOM header first, then add lines separately
    bom_id = doli_post("BOM: PCB-X100", "/api/index.php/boms", {
        "ref": "auto",
        "bomtype": 0,
        "fk_product": finished_id,
        "qty": 1,
        "label": "PCB-X100 Standard BOM",
        "status": 0,  # Draft - required to add lines
    })
    bom_lines = [
        (doli_part_ids[0], 500),   # Resistor: 500 pcs
        (doli_part_ids[1], 200),   # Capacitor: 200 pcs
        (doli_part_ids[2], 100),   # IC: 100 pcs
    ]
    for prod_id, qty in bom_lines:
        doli_post(f"  BOM line product={prod_id} qty={qty}", f"/api/index.php/boms/{bom_id}/lines", {
            "fk_product": prod_id,
            "qty": qty,
        })
    # Validate BOM so it can be linked to MOs (status must be 1)
    doli.post(f"/api/index.php/boms/{bom_id}/validate")
    print(f"  ✓ BOM {bom_id} validated (status=Enabled)")

# Manufacturing Order
mo_id = find_doli_mo(finished_id)
if mo_id:
    print(f"  ~ Exists  MO for PCB-X100 (id={mo_id})")
else:
    doli_post("MO: Batch 42 - PCB Assembly", "/api/index.php/mos", {
        "ref": "auto",
        "mrptype": 0,
        "fk_product": finished_id,
        "qty": 50,
        "fk_bom": bom_id,
        "note_public": "Batch 42 production run. Delivery target: 2026-04-01.",
        "status": 1,  # In progress
        "date_start_planned": "2026-03-25 08:00:00",
        "date_end_planned": "2026-04-01 17:00:00",
    })

print("\n=== Seed complete ===")
inv.close()
doli.close()
