"""
Seed Neo4j with the factory ontology following the proto OntologyRegistry schema.

Maps real WMS (InvenTree) and MES (Dolibarr) API fields into
ObjectTypeDefinition / LinkTypeDefinition / PropertyTypeDefinition /
InterfaceTypeDefinition / ActionTypeDefinition nodes and relationships.

Usage (on the MES/WMS server or via SSH tunnel):
    python3 ontology/seed_neo4j.py
"""

import json, os
from neo4j import GraphDatabase

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_AUTH = (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASS", "ontology_pass_2026"))

# ── Ontology data following proto schema ──────────────────────────────────────

SHARED_PROPERTY_TYPES = [
    {"rid": "sp:id", "api_name": "id", "display_name": "唯一标识", "data_type": "DT_STRING", "description": "实体唯一标识符"},
    {"rid": "sp:name", "api_name": "name", "display_name": "名称", "data_type": "DT_STRING", "description": "实体名称"},
    {"rid": "sp:description", "api_name": "description", "display_name": "描述", "data_type": "DT_STRING", "description": "文字描述"},
    {"rid": "sp:status", "api_name": "status", "display_name": "状态", "data_type": "DT_INTEGER", "description": "状态码"},
    {"rid": "sp:createdAt", "api_name": "created_at", "display_name": "创建时间", "data_type": "DT_TIMESTAMP", "description": "创建时间戳"},
    {"rid": "sp:updatedAt", "api_name": "updated_at", "display_name": "更新时间", "data_type": "DT_TIMESTAMP", "description": "更新时间戳"},
    {"rid": "sp:notes", "api_name": "notes", "display_name": "备注", "data_type": "DT_STRING", "description": "文本备注"},
    {"rid": "sp:quantity", "api_name": "quantity", "display_name": "数量", "data_type": "DT_DOUBLE", "description": "数值数量"},
    {"rid": "sp:ref", "api_name": "ref", "display_name": "引用编号", "data_type": "DT_STRING", "description": "业务引用编号"},
    {"rid": "sp:label", "api_name": "label", "display_name": "标签", "data_type": "DT_STRING", "description": "显示标签"},
    {"rid": "sp:active", "api_name": "active", "display_name": "是否启用", "data_type": "DT_BOOLEAN", "description": "启用/禁用状态"},
    {"rid": "sp:price", "api_name": "price", "display_name": "价格", "data_type": "DT_DOUBLE", "description": "价格金额"},
    {"rid": "sp:currency", "api_name": "currency", "display_name": "币种", "data_type": "DT_STRING", "description": "货币代码"},
]

INTERFACE_TYPES = [
    {
        "rid": "iface:Trackable",
        "api_name": "Trackable",
        "display_name": "可追溯",
        "description": "支持追溯的实体，需具备 id 和时间戳",
        "category": "OBJECT_INTERFACE",
        "required_shared_property_type_rids": ["sp:id", "sp:createdAt", "sp:updatedAt"],
    },
    {
        "rid": "iface:Nameable",
        "api_name": "Nameable",
        "display_name": "可命名",
        "description": "具备名称和描述属性",
        "category": "OBJECT_INTERFACE",
        "required_shared_property_type_rids": ["sp:name", "sp:description"],
    },
    {
        "rid": "iface:Statusable",
        "api_name": "Statusable",
        "display_name": "有状态",
        "description": "具备生命周期状态",
        "category": "OBJECT_INTERFACE",
        "required_shared_property_type_rids": ["sp:status"],
    },
    {
        "rid": "iface:Referable",
        "api_name": "Referable",
        "display_name": "有引用号",
        "description": "具备业务引用编号 (ref)",
        "category": "OBJECT_INTERFACE",
        "required_shared_property_type_rids": ["sp:ref"],
    },
    {
        "rid": "iface:Quantifiable",
        "api_name": "Quantifiable",
        "display_name": "可计量",
        "description": "具备数量属性",
        "category": "LINK_INTERFACE",
        "required_shared_property_type_rids": ["sp:quantity"],
    },
    {
        "rid": "iface:Priceable",
        "api_name": "Priceable",
        "display_name": "可定价",
        "description": "具备价格和币种",
        "category": "LINK_INTERFACE",
        "required_shared_property_type_rids": ["sp:price", "sp:currency"],
    },
]

OBJECT_TYPES = [
    {
        "rid": "obj:Part",
        "api_name": "Part",
        "display_name": "零件",
        "description": "WMS (InvenTree) 中的零件/物料。对应 InvenTree Part API。",
        "group": "supply_chain",
        "system": "WMS",
        "mcp_tool": "wms_list_parts",
        "mcp_detail_tool": "wms_get_stock_level",
        "implements_interface_type_rids": ["iface:Trackable", "iface:Nameable"],
        "properties": [
            {"rid": "prop:part:pk", "api_name": "pk", "display_name": "零件ID", "data_type": "DT_INTEGER", "physical_column": "pk"},
            {"rid": "prop:part:name", "api_name": "name", "display_name": "名称", "data_type": "DT_STRING", "inherit_from": "sp:name"},
            {"rid": "prop:part:description", "api_name": "description", "display_name": "描述", "data_type": "DT_STRING", "inherit_from": "sp:description"},
            {"rid": "prop:part:in_stock", "api_name": "in_stock", "display_name": "库存量", "data_type": "DT_DOUBLE", "physical_column": "in_stock"},
            {"rid": "prop:part:minimum_stock", "api_name": "minimum_stock", "display_name": "最低库存", "data_type": "DT_DOUBLE", "physical_column": "minimum_stock"},
            {"rid": "prop:part:active", "api_name": "active", "display_name": "是否启用", "data_type": "DT_BOOLEAN", "inherit_from": "sp:active"},
            {"rid": "prop:part:purchaseable", "api_name": "purchaseable", "display_name": "可采购", "data_type": "DT_BOOLEAN", "physical_column": "purchaseable"},
            {"rid": "prop:part:trackable", "api_name": "trackable", "display_name": "可追踪", "data_type": "DT_BOOLEAN", "physical_column": "trackable"},
            {"rid": "prop:part:notes", "api_name": "notes", "display_name": "备注", "data_type": "DT_STRING", "inherit_from": "sp:notes"},
            {"rid": "prop:part:category", "api_name": "category", "display_name": "分类ID", "data_type": "DT_INTEGER", "physical_column": "category"},
        ],
    },
    {
        "rid": "obj:PartCategory",
        "api_name": "PartCategory",
        "display_name": "零件分类",
        "description": "WMS 零件分类。对应 InvenTree PartCategory API。",
        "group": "supply_chain",
        "system": "WMS",
        "mcp_tool": "wms_list_part_categories",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Nameable"],
        "properties": [
            {"rid": "prop:partcat:pk", "api_name": "pk", "display_name": "分类ID", "data_type": "DT_INTEGER", "physical_column": "pk"},
            {"rid": "prop:partcat:name", "api_name": "name", "display_name": "分类名", "data_type": "DT_STRING", "inherit_from": "sp:name"},
            {"rid": "prop:partcat:description", "api_name": "description", "display_name": "描述", "data_type": "DT_STRING", "inherit_from": "sp:description"},
        ],
    },
    {
        "rid": "obj:Supplier",
        "api_name": "Supplier",
        "display_name": "供应商",
        "description": "WMS (InvenTree) 中的供应商。对应 InvenTree Company API (is_supplier=True)。",
        "group": "supply_chain",
        "system": "WMS",
        "mcp_tool": "wms_list_suppliers",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Trackable", "iface:Nameable"],
        "properties": [
            {"rid": "prop:sup:pk", "api_name": "pk", "display_name": "供应商ID", "data_type": "DT_INTEGER", "physical_column": "pk"},
            {"rid": "prop:sup:name", "api_name": "name", "display_name": "名称", "data_type": "DT_STRING", "inherit_from": "sp:name"},
            {"rid": "prop:sup:description", "api_name": "description", "display_name": "描述", "data_type": "DT_STRING", "inherit_from": "sp:description"},
            {"rid": "prop:sup:is_supplier", "api_name": "is_supplier", "display_name": "是供应商", "data_type": "DT_BOOLEAN", "physical_column": "is_supplier"},
            {"rid": "prop:sup:is_customer", "api_name": "is_customer", "display_name": "是客户", "data_type": "DT_BOOLEAN", "physical_column": "is_customer"},
        ],
    },
    {
        "rid": "obj:SupplierPart",
        "api_name": "SupplierPart",
        "display_name": "供应商零件",
        "description": "WMS 供应商与零件的关联，包含 SKU、价格。对应 InvenTree SupplierPart API。",
        "group": "supply_chain",
        "system": "WMS",
        "mcp_tool": "wms_list_supplier_parts",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Priceable"],
        "properties": [
            {"rid": "prop:sp:pk", "api_name": "pk", "display_name": "ID", "data_type": "DT_INTEGER", "physical_column": "pk"},
            {"rid": "prop:sp:sku", "api_name": "SKU", "display_name": "SKU", "data_type": "DT_STRING", "physical_column": "SKU"},
            {"rid": "prop:sp:price", "api_name": "price", "display_name": "单价", "data_type": "DT_DOUBLE", "inherit_from": "sp:price"},
            {"rid": "prop:sp:price_currency", "api_name": "price_currency", "display_name": "币种", "data_type": "DT_STRING", "inherit_from": "sp:currency"},
            {"rid": "prop:sp:part", "api_name": "part", "display_name": "零件ID", "data_type": "DT_INTEGER", "physical_column": "part"},
            {"rid": "prop:sp:supplier", "api_name": "supplier", "display_name": "供应商ID", "data_type": "DT_INTEGER", "physical_column": "supplier"},
        ],
    },
    {
        "rid": "obj:PurchaseOrder",
        "api_name": "PurchaseOrder",
        "display_name": "采购订单",
        "description": "WMS (InvenTree) 采购订单。对应 InvenTree PurchaseOrder API。",
        "group": "supply_chain",
        "system": "WMS",
        "mcp_tool": "wms_list_purchase_orders",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Trackable", "iface:Statusable"],
        "properties": [
            {"rid": "prop:po:pk", "api_name": "pk", "display_name": "采购单ID", "data_type": "DT_INTEGER", "physical_column": "pk"},
            {"rid": "prop:po:reference", "api_name": "reference", "display_name": "引用号", "data_type": "DT_STRING", "physical_column": "reference"},
            {"rid": "prop:po:supplier", "api_name": "supplier", "display_name": "供应商ID", "data_type": "DT_INTEGER", "physical_column": "supplier"},
            {"rid": "prop:po:status", "api_name": "status", "display_name": "状态", "data_type": "DT_INTEGER", "inherit_from": "sp:status"},
            {"rid": "prop:po:notes", "api_name": "notes", "display_name": "备注", "data_type": "DT_STRING", "inherit_from": "sp:notes"},
            {"rid": "prop:po:target_date", "api_name": "target_date", "display_name": "目标日期", "data_type": "DT_STRING", "physical_column": "target_date"},
        ],
    },
    {
        "rid": "obj:PurchaseOrderLine",
        "api_name": "PurchaseOrderLine",
        "display_name": "采购订单行",
        "description": "采购订单中的行项目。对应 InvenTree PO Line API。",
        "group": "supply_chain",
        "system": "WMS",
        "mcp_tool": "wms_list_purchase_orders",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Quantifiable", "iface:Priceable"],
        "properties": [
            {"rid": "prop:pol:pk", "api_name": "pk", "display_name": "行ID", "data_type": "DT_INTEGER", "physical_column": "pk"},
            {"rid": "prop:pol:order", "api_name": "order", "display_name": "订单ID", "data_type": "DT_INTEGER", "physical_column": "order"},
            {"rid": "prop:pol:part", "api_name": "part", "display_name": "供应商零件ID", "data_type": "DT_INTEGER", "physical_column": "part"},
            {"rid": "prop:pol:quantity", "api_name": "quantity", "display_name": "数量", "data_type": "DT_DOUBLE", "inherit_from": "sp:quantity"},
            {"rid": "prop:pol:purchase_price", "api_name": "purchase_price", "display_name": "采购单价", "data_type": "DT_DOUBLE", "inherit_from": "sp:price"},
            {"rid": "prop:pol:purchase_price_currency", "api_name": "purchase_price_currency", "display_name": "币种", "data_type": "DT_STRING", "inherit_from": "sp:currency"},
        ],
    },
    {
        "rid": "obj:StockItem",
        "api_name": "StockItem",
        "display_name": "库存条目",
        "description": "WMS (InvenTree) 库存记录。对应 InvenTree StockItem API。",
        "group": "supply_chain",
        "system": "WMS",
        "mcp_tool": "wms_list_stock_items",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Trackable", "iface:Quantifiable"],
        "properties": [
            {"rid": "prop:si:pk", "api_name": "pk", "display_name": "库存ID", "data_type": "DT_INTEGER", "physical_column": "pk"},
            {"rid": "prop:si:part", "api_name": "part", "display_name": "零件ID", "data_type": "DT_INTEGER", "physical_column": "part"},
            {"rid": "prop:si:quantity", "api_name": "quantity", "display_name": "数量", "data_type": "DT_DOUBLE", "inherit_from": "sp:quantity"},
        ],
    },
    {
        "rid": "obj:Product",
        "api_name": "Product",
        "display_name": "产品",
        "description": "MES (Dolibarr) 中的产品/组件。对应 Dolibarr Products API。",
        "group": "production",
        "system": "MES",
        "mcp_tool": "mes_list_products",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Trackable", "iface:Nameable", "iface:Referable"],
        "properties": [
            {"rid": "prop:prod:id", "api_name": "id", "display_name": "产品ID", "data_type": "DT_INTEGER", "physical_column": "id"},
            {"rid": "prop:prod:ref", "api_name": "ref", "display_name": "编号", "data_type": "DT_STRING", "inherit_from": "sp:ref"},
            {"rid": "prop:prod:label", "api_name": "label", "display_name": "名称", "data_type": "DT_STRING", "inherit_from": "sp:label"},
            {"rid": "prop:prod:type", "api_name": "type", "display_name": "类型", "data_type": "DT_INTEGER", "physical_column": "type"},
            {"rid": "prop:prod:description", "api_name": "description", "display_name": "描述", "data_type": "DT_STRING", "inherit_from": "sp:description"},
            {"rid": "prop:prod:status", "api_name": "status", "display_name": "销售状态", "data_type": "DT_INTEGER", "inherit_from": "sp:status"},
            {"rid": "prop:prod:status_buy", "api_name": "status_buy", "display_name": "采购状态", "data_type": "DT_INTEGER", "physical_column": "status_buy"},
            {"rid": "prop:prod:price", "api_name": "price", "display_name": "价格", "data_type": "DT_DOUBLE", "inherit_from": "sp:price"},
            {"rid": "prop:prod:price_currency", "api_name": "price_currency", "display_name": "币种", "data_type": "DT_STRING", "inherit_from": "sp:currency"},
        ],
    },
    {
        "rid": "obj:BOM",
        "api_name": "BOM",
        "display_name": "物料清单",
        "description": "MES (Dolibarr) 物料清单。对应 Dolibarr BOM API。",
        "group": "production",
        "system": "MES",
        "mcp_tool": "mes_list_boms",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Trackable", "iface:Referable"],
        "properties": [
            {"rid": "prop:bom:id", "api_name": "id", "display_name": "BOM ID", "data_type": "DT_INTEGER", "physical_column": "id"},
            {"rid": "prop:bom:ref", "api_name": "ref", "display_name": "编号", "data_type": "DT_STRING", "inherit_from": "sp:ref"},
            {"rid": "prop:bom:label", "api_name": "label", "display_name": "名称", "data_type": "DT_STRING", "inherit_from": "sp:label"},
            {"rid": "prop:bom:bomtype", "api_name": "bomtype", "display_name": "BOM类型", "data_type": "DT_INTEGER", "physical_column": "bomtype"},
            {"rid": "prop:bom:fk_product", "api_name": "fk_product", "display_name": "产品ID", "data_type": "DT_INTEGER", "physical_column": "fk_product"},
            {"rid": "prop:bom:qty", "api_name": "qty", "display_name": "产出数量", "data_type": "DT_DOUBLE", "inherit_from": "sp:quantity"},
            {"rid": "prop:bom:status", "api_name": "status", "display_name": "状态", "data_type": "DT_INTEGER", "inherit_from": "sp:status"},
        ],
    },
    {
        "rid": "obj:BOMLine",
        "api_name": "BOMLine",
        "display_name": "BOM行项目",
        "description": "BOM 中的物料行。对应 Dolibarr BOM Lines。",
        "group": "production",
        "system": "MES",
        "mcp_tool": "mes_list_boms",
        "mcp_detail_tool": None,
        "implements_interface_type_rids": ["iface:Quantifiable"],
        "properties": [
            {"rid": "prop:bl:fk_product", "api_name": "fk_product", "display_name": "组件产品ID", "data_type": "DT_INTEGER", "physical_column": "fk_product"},
            {"rid": "prop:bl:qty", "api_name": "qty", "display_name": "需求数量", "data_type": "DT_DOUBLE", "inherit_from": "sp:quantity"},
        ],
    },
    {
        "rid": "obj:WorkOrder",
        "api_name": "WorkOrder",
        "display_name": "生产工单",
        "description": "MES (Dolibarr) 生产工单。对应 Dolibarr Manufacturing Order API。",
        "group": "production",
        "system": "MES",
        "mcp_tool": "mes_list_work_orders",
        "mcp_detail_tool": "mes_get_work_order_bom",
        "implements_interface_type_rids": ["iface:Trackable", "iface:Statusable", "iface:Referable"],
        "properties": [
            {"rid": "prop:wo:id", "api_name": "id", "display_name": "工单ID", "data_type": "DT_INTEGER", "physical_column": "id"},
            {"rid": "prop:wo:ref", "api_name": "ref", "display_name": "工单编号", "data_type": "DT_STRING", "inherit_from": "sp:ref"},
            {"rid": "prop:wo:fk_product", "api_name": "fk_product", "display_name": "产品ID", "data_type": "DT_INTEGER", "physical_column": "fk_product"},
            {"rid": "prop:wo:qty", "api_name": "qty", "display_name": "计划产量", "data_type": "DT_DOUBLE", "inherit_from": "sp:quantity"},
            {"rid": "prop:wo:fk_bom", "api_name": "fk_bom", "display_name": "BOM ID", "data_type": "DT_INTEGER", "physical_column": "fk_bom"},
            {"rid": "prop:wo:status", "api_name": "status", "display_name": "状态", "data_type": "DT_INTEGER", "inherit_from": "sp:status"},
            {"rid": "prop:wo:mrptype", "api_name": "mrptype", "display_name": "MRP类型", "data_type": "DT_INTEGER", "physical_column": "mrptype"},
            {"rid": "prop:wo:note_public", "api_name": "note_public", "display_name": "公开备注", "data_type": "DT_STRING", "inherit_from": "sp:notes"},
            {"rid": "prop:wo:date_start_planned", "api_name": "date_start_planned", "display_name": "计划开始", "data_type": "DT_TIMESTAMP", "physical_column": "date_start_planned"},
            {"rid": "prop:wo:date_end_planned", "api_name": "date_end_planned", "display_name": "计划结束", "data_type": "DT_TIMESTAMP", "physical_column": "date_end_planned"},
        ],
    },
]

LINK_TYPES = [
    {
        "rid": "link:partBelongsToCategory",
        "api_name": "partBelongsToCategory",
        "display_name": "零件归属分类",
        "description": "零件所属的分类",
        "source_object_type_rid": "obj:Part",
        "target_object_type_rid": "obj:PartCategory",
        "cardinality": "MANY_TO_ONE",
        "properties": [],
    },
    {
        "rid": "link:supplierOffersPart",
        "api_name": "supplierOffersPart",
        "display_name": "供应商提供零件",
        "description": "供应商与零件的供货关系（通过 SupplierPart）",
        "source_object_type_rid": "obj:Supplier",
        "target_object_type_rid": "obj:Part",
        "cardinality": "MANY_TO_MANY",
        "properties": [
            {"rid": "prop:sop:sku", "api_name": "SKU", "display_name": "SKU编号", "data_type": "DT_STRING"},
            {"rid": "prop:sop:price", "api_name": "price", "display_name": "报价", "data_type": "DT_DOUBLE"},
            {"rid": "prop:sop:price_currency", "api_name": "price_currency", "display_name": "币种", "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "link:poIssuedToSupplier",
        "api_name": "poIssuedToSupplier",
        "display_name": "采购单→供应商",
        "description": "采购订单发给哪个供应商",
        "source_object_type_rid": "obj:PurchaseOrder",
        "target_object_type_rid": "obj:Supplier",
        "cardinality": "MANY_TO_ONE",
        "properties": [],
    },
    {
        "rid": "link:poLineOrdersPart",
        "api_name": "poLineOrdersPart",
        "display_name": "采购行→零件",
        "description": "采购订单行对应的零件",
        "source_object_type_rid": "obj:PurchaseOrderLine",
        "target_object_type_rid": "obj:Part",
        "cardinality": "MANY_TO_ONE",
        "properties": [
            {"rid": "prop:plop:quantity", "api_name": "quantity", "display_name": "采购数量", "data_type": "DT_DOUBLE"},
        ],
    },
    {
        "rid": "link:poContainsLine",
        "api_name": "poContainsLine",
        "display_name": "采购单包含行",
        "description": "采购订单包含的行项目",
        "source_object_type_rid": "obj:PurchaseOrder",
        "target_object_type_rid": "obj:PurchaseOrderLine",
        "cardinality": "ONE_TO_MANY",
        "properties": [],
    },
    {
        "rid": "link:stockItemOfPart",
        "api_name": "stockItemOfPart",
        "display_name": "库存→零件",
        "description": "库存条目对应的零件",
        "source_object_type_rid": "obj:StockItem",
        "target_object_type_rid": "obj:Part",
        "cardinality": "MANY_TO_ONE",
        "properties": [],
    },
    {
        "rid": "link:bomProducesProduct",
        "api_name": "bomProducesProduct",
        "display_name": "BOM→产品",
        "description": "BOM 生产的最终产品",
        "source_object_type_rid": "obj:BOM",
        "target_object_type_rid": "obj:Product",
        "cardinality": "MANY_TO_ONE",
        "properties": [],
    },
    {
        "rid": "link:bomContainsLine",
        "api_name": "bomContainsLine",
        "display_name": "BOM包含行",
        "description": "BOM 包含的物料行",
        "source_object_type_rid": "obj:BOM",
        "target_object_type_rid": "obj:BOMLine",
        "cardinality": "ONE_TO_MANY",
        "properties": [],
    },
    {
        "rid": "link:bomLineRequiresProduct",
        "api_name": "bomLineRequiresProduct",
        "display_name": "BOM行→组件",
        "description": "BOM 行需要的组件产品",
        "source_object_type_rid": "obj:BOMLine",
        "target_object_type_rid": "obj:Product",
        "cardinality": "MANY_TO_ONE",
        "properties": [],
    },
    {
        "rid": "link:workOrderProducesProduct",
        "api_name": "workOrderProducesProduct",
        "display_name": "工单→产品",
        "description": "工单生产的产品",
        "source_object_type_rid": "obj:WorkOrder",
        "target_object_type_rid": "obj:Product",
        "cardinality": "MANY_TO_ONE",
        "properties": [],
    },
    {
        "rid": "link:workOrderUsesBOM",
        "api_name": "workOrderUsesBOM",
        "display_name": "工单→BOM",
        "description": "工单使用的物料清单",
        "source_object_type_rid": "obj:WorkOrder",
        "target_object_type_rid": "obj:BOM",
        "cardinality": "MANY_TO_ONE",
        "properties": [],
    },
    {
        "rid": "link:productMapsToWMSPart",
        "api_name": "productMapsToWMSPart",
        "display_name": "产品↔零件",
        "description": "MES Product 与 WMS Part 的跨系统映射（按名称匹配）",
        "source_object_type_rid": "obj:Product",
        "target_object_type_rid": "obj:Part",
        "cardinality": "ONE_TO_ONE",
        "properties": [],
    },
]

ACTION_TYPES = [
    {
        "rid": "action:ListWorkOrders",
        "api_name": "ListWorkOrders",
        "display_name": "查询生产工单",
        "description": "列出 MES 中所有生产工单",
        "mcp_tool": "mes_list_work_orders",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:WorkOrder"],
        "parameters": [],
    },
    {
        "rid": "action:GetWorkOrderBOM",
        "api_name": "GetWorkOrderBOM",
        "display_name": "查询工单BOM",
        "description": "获取指定工单的物料清单",
        "mcp_tool": "mes_get_work_order_bom",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:WorkOrder", "obj:BOM", "obj:BOMLine"],
        "parameters": [
            {"api_name": "work_order_id", "display_name": "工单ID", "required": True, "data_type": "DT_INTEGER"},
        ],
    },
    {
        "rid": "action:ListProducts",
        "api_name": "ListProducts",
        "display_name": "查询产品列表",
        "description": "列出 MES (Dolibarr) 中所有产品",
        "mcp_tool": "mes_list_products",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:Product"],
        "parameters": [],
    },
    {
        "rid": "action:ListBOMs",
        "api_name": "ListBOMs",
        "display_name": "查询BOM列表",
        "description": "列出 MES 中所有物料清单",
        "mcp_tool": "mes_list_boms",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:BOM", "obj:BOMLine"],
        "parameters": [],
    },
    {
        "rid": "action:ListParts",
        "api_name": "ListParts",
        "display_name": "查询零件列表",
        "description": "列出 WMS 中所有零件",
        "mcp_tool": "wms_list_parts",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:Part"],
        "parameters": [],
    },
    {
        "rid": "action:GetStockLevel",
        "api_name": "GetStockLevel",
        "display_name": "查询库存",
        "description": "查询指定零件的库存水平",
        "mcp_tool": "wms_get_stock_level",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:Part", "obj:StockItem"],
        "parameters": [
            {"api_name": "part_id", "display_name": "零件ID", "required": True, "data_type": "DT_INTEGER"},
        ],
    },
    {
        "rid": "action:ListLowStock",
        "api_name": "ListLowStock",
        "display_name": "查询低库存",
        "description": "查询低于最低库存的零件",
        "mcp_tool": "wms_list_low_stock",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:Part"],
        "parameters": [],
    },
    {
        "rid": "action:ListSuppliers",
        "api_name": "ListSuppliers",
        "display_name": "查询供应商",
        "description": "列出 WMS 中所有供应商",
        "mcp_tool": "wms_list_suppliers",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:Supplier"],
        "parameters": [],
    },
    {
        "rid": "action:ListPartCategories",
        "api_name": "ListPartCategories",
        "display_name": "查询零件分类",
        "description": "列出 WMS 中所有零件分类",
        "mcp_tool": "wms_list_part_categories",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:PartCategory"],
        "parameters": [],
    },
    {
        "rid": "action:ListSupplierParts",
        "api_name": "ListSupplierParts",
        "display_name": "查询供应商零件",
        "description": "列出所有供应商与零件的关联",
        "mcp_tool": "wms_list_supplier_parts",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:SupplierPart", "obj:Supplier", "obj:Part"],
        "parameters": [],
    },
    {
        "rid": "action:ListPurchaseOrders",
        "api_name": "ListPurchaseOrders",
        "display_name": "查询采购订单",
        "description": "列出 WMS 中所有采购订单",
        "mcp_tool": "wms_list_purchase_orders",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:PurchaseOrder", "obj:PurchaseOrderLine"],
        "parameters": [],
    },
    {
        "rid": "action:ListStockItems",
        "api_name": "ListStockItems",
        "display_name": "查询库存条目",
        "description": "列出 WMS 中所有库存记录",
        "mcp_tool": "wms_list_stock_items",
        "safety_level": "SAFETY_READ_ONLY",
        "applies_to": ["obj:StockItem", "obj:Part"],
        "parameters": [],
    },
    {
        "rid": "action:CreatePurchaseOrder",
        "api_name": "CreatePurchaseOrder",
        "display_name": "创建采购订单",
        "description": "在 WMS 中创建采购订单以补货",
        "mcp_tool": "wms_create_purchase_order",
        "safety_level": "SAFETY_NON_IDEMPOTENT",
        "applies_to": ["obj:PurchaseOrder", "obj:Part", "obj:Supplier"],
        "parameters": [
            {"api_name": "supplier_id", "display_name": "供应商ID", "required": True, "data_type": "DT_INTEGER"},
            {"api_name": "part_id", "display_name": "零件ID", "required": True, "data_type": "DT_INTEGER"},
            {"api_name": "quantity", "display_name": "数量", "required": True, "data_type": "DT_INTEGER"},
            {"api_name": "notes", "display_name": "备注", "required": False, "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "action:AddStockNote",
        "api_name": "AddStockNote",
        "display_name": "添加库存备注",
        "description": "为零件添加库存预警备注",
        "mcp_tool": "wms_add_stock_note",
        "safety_level": "SAFETY_IDEMPOTENT_WRITE",
        "applies_to": ["obj:Part"],
        "parameters": [
            {"api_name": "part_id", "display_name": "零件ID", "required": True, "data_type": "DT_INTEGER"},
            {"api_name": "note", "display_name": "备注内容", "required": True, "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "action:IssuePurchaseOrder",
        "api_name": "IssuePurchaseOrder",
        "display_name": "下达采购订单",
        "description": "将采购订单从 Pending 状态下达为 Placed，发送给供应商",
        "mcp_tool": "wms_issue_purchase_order",
        "safety_level": "SAFETY_NON_IDEMPOTENT",
        "applies_to": ["obj:PurchaseOrder"],
        "parameters": [
            {"api_name": "purchase_order_id", "display_name": "采购订单ID", "required": True, "data_type": "DT_INTEGER"},
        ],
    },
]

# ── Neo4j seeding logic ──────────────────────────────────────────────────────

def seed(tx):
    for sp in SHARED_PROPERTY_TYPES:
        tx.run("""
            CREATE (n:SharedPropertyType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, data_type: $data_type,
                lifecycle_status: 'ACTIVE'
            })
        """, **sp)

    for iface in INTERFACE_TYPES:
        tx.run("""
            CREATE (n:InterfaceType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, category: $category,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=iface["rid"], api_name=iface["api_name"],
           display_name=iface["display_name"], description=iface["description"],
           category=iface["category"])
        for sp_rid in iface.get("required_shared_property_type_rids", []):
            tx.run("""
                MATCH (i:InterfaceType {rid: $iface_rid})
                MATCH (sp:SharedPropertyType {rid: $sp_rid})
                CREATE (i)-[:REQUIRES_PROPERTY]->(sp)
            """, iface_rid=iface["rid"], sp_rid=sp_rid)

    for obj in OBJECT_TYPES:
        tx.run("""
            CREATE (n:ObjectType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, group_name: $group_name,
                source_system: $system, mcp_tool: $mcp_tool,
                mcp_detail_tool: $mcp_detail_tool,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=obj["rid"], api_name=obj["api_name"],
           display_name=obj["display_name"], description=obj["description"],
           group_name=obj["group"], system=obj["system"],
           mcp_tool=obj.get("mcp_tool") or "",
           mcp_detail_tool=obj.get("mcp_detail_tool") or "")

        for prop in obj["properties"]:
            tx.run("""
                MATCH (o:ObjectType {rid: $obj_rid})
                CREATE (p:PropertyType {
                    rid: $rid, api_name: $api_name, display_name: $display_name,
                    data_type: $data_type,
                    physical_column: $physical_column,
                    inherit_from_shared_property_type_rid: $inherit_from,
                    lifecycle_status: 'ACTIVE'
                })
                CREATE (o)-[:HAS_PROPERTY]->(p)
            """, obj_rid=obj["rid"], rid=prop["rid"],
               api_name=prop["api_name"], display_name=prop["display_name"],
               data_type=prop["data_type"],
               physical_column=prop.get("physical_column", ""),
               inherit_from=prop.get("inherit_from", ""))
            if prop.get("inherit_from"):
                tx.run("""
                    MATCH (p:PropertyType {rid: $prop_rid})
                    MATCH (sp:SharedPropertyType {rid: $sp_rid})
                    CREATE (p)-[:BASED_ON]->(sp)
                """, prop_rid=prop["rid"], sp_rid=prop["inherit_from"])

        for iface_rid in obj.get("implements_interface_type_rids", []):
            tx.run("""
                MATCH (o:ObjectType {rid: $obj_rid})
                MATCH (i:InterfaceType {rid: $iface_rid})
                CREATE (o)-[:IMPLEMENTS]->(i)
            """, obj_rid=obj["rid"], iface_rid=iface_rid)

    for link in LINK_TYPES:
        tx.run("""
            CREATE (n:LinkType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, cardinality: $cardinality,
                source_object_type_rid: $source_rid,
                target_object_type_rid: $target_rid,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=link["rid"], api_name=link["api_name"],
           display_name=link["display_name"], description=link["description"],
           cardinality=link["cardinality"],
           source_rid=link["source_object_type_rid"],
           target_rid=link["target_object_type_rid"])

        tx.run("""
            MATCH (l:LinkType {rid: $link_rid})
            MATCH (s:ObjectType {rid: $source_rid})
            CREATE (s)-[:LINK_SOURCE]->(l)
        """, link_rid=link["rid"], source_rid=link["source_object_type_rid"])

        tx.run("""
            MATCH (l:LinkType {rid: $link_rid})
            MATCH (t:ObjectType {rid: $target_rid})
            CREATE (l)-[:LINK_TARGET]->(t)
        """, link_rid=link["rid"], target_rid=link["target_object_type_rid"])

        for prop in link.get("properties", []):
            tx.run("""
                MATCH (l:LinkType {rid: $link_rid})
                CREATE (p:PropertyType {
                    rid: $rid, api_name: $api_name, display_name: $display_name,
                    data_type: $data_type, lifecycle_status: 'ACTIVE'
                })
                CREATE (l)-[:HAS_PROPERTY]->(p)
            """, link_rid=link["rid"], **prop)

    for action in ACTION_TYPES:
        tx.run("""
            CREATE (n:ActionType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, mcp_tool: $mcp_tool,
                safety_level: $safety_level,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=action["rid"], api_name=action["api_name"],
           display_name=action["display_name"], description=action["description"],
           mcp_tool=action["mcp_tool"], safety_level=action["safety_level"])

        for param in action.get("parameters", []):
            tx.run("""
                MATCH (a:ActionType {rid: $action_rid})
                CREATE (p:ActionParameter {
                    api_name: $api_name, display_name: $display_name,
                    required: $required, data_type: $data_type
                })
                CREATE (a)-[:HAS_PARAMETER]->(p)
            """, action_rid=action["rid"], **param)

        for obj_rid in action.get("applies_to", []):
            tx.run("""
                MATCH (a:ActionType {rid: $action_rid})
                MATCH (o:ObjectType {rid: $obj_rid})
                CREATE (a)-[:ACTION_APPLIES_TO]->(o)
            """, action_rid=action["rid"], obj_rid=obj_rid)

def create_indexes(session):
    for label in ["ObjectType", "LinkType", "InterfaceType", "SharedPropertyType", "ActionType", "PropertyType"]:
        session.run(f"CREATE INDEX {label.lower()}_rid IF NOT EXISTS FOR (n:{label}) ON (n.rid)")


def seed_direct(session):
    """Run seed logic using auto-commit transactions for reliability over SSH tunnel."""
    for sp in SHARED_PROPERTY_TYPES:
        session.run("""
            CREATE (n:SharedPropertyType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, data_type: $data_type,
                lifecycle_status: 'ACTIVE'
            })
        """, **sp)
    print("  SharedPropertyTypes created")

    for iface in INTERFACE_TYPES:
        session.run("""
            CREATE (n:InterfaceType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, category: $category,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=iface["rid"], api_name=iface["api_name"],
           display_name=iface["display_name"], description=iface["description"],
           category=iface["category"])
        for sp_rid in iface.get("required_shared_property_type_rids", []):
            session.run("""
                MATCH (i:InterfaceType {rid: $iface_rid})
                MATCH (sp:SharedPropertyType {rid: $sp_rid})
                CREATE (i)-[:REQUIRES_PROPERTY]->(sp)
            """, iface_rid=iface["rid"], sp_rid=sp_rid)
    print("  InterfaceTypes created")

    for obj in OBJECT_TYPES:
        session.run("""
            CREATE (n:ObjectType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, group_name: $group_name,
                source_system: $system, mcp_tool: $mcp_tool,
                mcp_detail_tool: $mcp_detail_tool,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=obj["rid"], api_name=obj["api_name"],
           display_name=obj["display_name"], description=obj["description"],
           group_name=obj["group"], system=obj["system"],
           mcp_tool=obj.get("mcp_tool") or "",
           mcp_detail_tool=obj.get("mcp_detail_tool") or "")

        for prop in obj["properties"]:
            session.run("""
                MATCH (o:ObjectType {rid: $obj_rid})
                CREATE (p:PropertyType {
                    rid: $rid, api_name: $api_name, display_name: $display_name,
                    data_type: $data_type,
                    physical_column: $physical_column,
                    inherit_from_shared_property_type_rid: $inherit_from,
                    lifecycle_status: 'ACTIVE'
                })
                CREATE (o)-[:HAS_PROPERTY]->(p)
            """, obj_rid=obj["rid"], rid=prop["rid"],
               api_name=prop["api_name"], display_name=prop["display_name"],
               data_type=prop["data_type"],
               physical_column=prop.get("physical_column", ""),
               inherit_from=prop.get("inherit_from", ""))
            if prop.get("inherit_from"):
                session.run("""
                    MATCH (p:PropertyType {rid: $prop_rid})
                    MATCH (sp:SharedPropertyType {rid: $sp_rid})
                    CREATE (p)-[:BASED_ON]->(sp)
                """, prop_rid=prop["rid"], sp_rid=prop["inherit_from"])

        for iface_rid in obj.get("implements_interface_type_rids", []):
            session.run("""
                MATCH (o:ObjectType {rid: $obj_rid})
                MATCH (i:InterfaceType {rid: $iface_rid})
                CREATE (o)-[:IMPLEMENTS]->(i)
            """, obj_rid=obj["rid"], iface_rid=iface_rid)
        print(f"  ObjectType {obj['api_name']} created")

    for link in LINK_TYPES:
        session.run("""
            CREATE (n:LinkType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, cardinality: $cardinality,
                source_object_type_rid: $source_rid,
                target_object_type_rid: $target_rid,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=link["rid"], api_name=link["api_name"],
           display_name=link["display_name"], description=link["description"],
           cardinality=link["cardinality"],
           source_rid=link["source_object_type_rid"],
           target_rid=link["target_object_type_rid"])

        session.run("""
            MATCH (l:LinkType {rid: $link_rid})
            MATCH (s:ObjectType {rid: $source_rid})
            CREATE (s)-[:LINK_SOURCE]->(l)
        """, link_rid=link["rid"], source_rid=link["source_object_type_rid"])

        session.run("""
            MATCH (l:LinkType {rid: $link_rid})
            MATCH (t:ObjectType {rid: $target_rid})
            CREATE (l)-[:LINK_TARGET]->(t)
        """, link_rid=link["rid"], target_rid=link["target_object_type_rid"])

        for prop in link.get("properties", []):
            session.run("""
                MATCH (l:LinkType {rid: $link_rid})
                CREATE (p:PropertyType {
                    rid: $rid, api_name: $api_name, display_name: $display_name,
                    data_type: $data_type, lifecycle_status: 'ACTIVE'
                })
                CREATE (l)-[:HAS_PROPERTY]->(p)
            """, link_rid=link["rid"], **prop)
    print("  LinkTypes created")

    for action in ACTION_TYPES:
        session.run("""
            CREATE (n:ActionType {
                rid: $rid, api_name: $api_name, display_name: $display_name,
                description: $description, mcp_tool: $mcp_tool,
                safety_level: $safety_level,
                lifecycle_status: 'ACTIVE'
            })
        """, rid=action["rid"], api_name=action["api_name"],
           display_name=action["display_name"], description=action["description"],
           mcp_tool=action["mcp_tool"], safety_level=action["safety_level"])

        for param in action.get("parameters", []):
            session.run("""
                MATCH (a:ActionType {rid: $action_rid})
                CREATE (p:ActionParameter {
                    api_name: $api_name, display_name: $display_name,
                    required: $required, data_type: $data_type
                })
                CREATE (a)-[:HAS_PARAMETER]->(p)
            """, action_rid=action["rid"], **param)

        for obj_rid in action.get("applies_to", []):
            session.run("""
                MATCH (a:ActionType {rid: $action_rid})
                MATCH (o:ObjectType {rid: $obj_rid})
                CREATE (a)-[:ACTION_APPLIES_TO]->(o)
            """, action_rid=action["rid"], obj_rid=obj_rid)
    print("  ActionTypes created (with ACTION_APPLIES_TO edges)")


def main():
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    with driver.session() as session:
        print("Clearing existing data...")
        session.run("MATCH (n) DETACH DELETE n")
        print("Seeding ontology...")
        seed_direct(session)
        print("Creating indexes...")
        create_indexes(session)

        counts = session.run("""
            MATCH (n) RETURN labels(n)[0] AS label, count(n) AS cnt
            ORDER BY cnt DESC
        """)
        print("=== Neo4j Ontology Seed Complete ===")
        for r in counts:
            print(f"  {r['label']}: {r['cnt']}")
        edge_count = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt").single()["cnt"]
        print(f"  Relationships: {edge_count}")
    driver.close()


if __name__ == "__main__":
    main()
