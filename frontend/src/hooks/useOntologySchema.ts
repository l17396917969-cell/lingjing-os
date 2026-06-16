import { useEffect, useState } from 'react';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

export interface PropertyDef {
  api_name: string;
  display_name: string;
  data_type: string;
  required?: boolean;
  default_value?: string;
  description?: string;
}

export interface ToolBinding {
  role: 'GET' | 'LIST' | 'CREATE' | 'UPDATE' | 'DELETE' | string;
  mcp_server: string;
  tool: string;
  description?: string;
}

export interface ObjectTypeDef {
  api_name: string;
  display_name: string;
  description: string;
  property_count: number;
  primary_key: string;
  interfaces: string[];
  source_system?: string;
  properties: PropertyDef[];
  tool_bindings: ToolBinding[];
}

export interface LinkTypeDef {
  api_name: string;
  display_name: string;
  description: string;
  source: string;
  target: string;
  cardinality: string;
}

export interface OntologySchemaData {
  version: number;
  object_types: ObjectTypeDef[];
  link_types: LinkTypeDef[];
  action_type_count: number;
  interface_count: number;
  function_count: number;
  shared_property_count: number;
}

const MOCK_SCHEMA: OntologySchemaData = {
  version: 1,
  action_type_count: 42,
  interface_count: 5,
  function_count: 0,
  shared_property_count: 12,
  link_types: [
    { api_name: 'WorkOrder_Material',   display_name: '工单-物料',     description: '工单消耗物料',     source: 'WorkOrder',    target: 'Material',     cardinality: 'ONE_TO_MANY' },
    { api_name: 'WorkOrder_Equipment',  display_name: '工单-设备',     description: '工单使用设备',     source: 'WorkOrder',    target: 'Equipment',    cardinality: 'ONE_TO_MANY' },
    { api_name: 'WorkOrder_Employee',   display_name: '工单-员工',     description: '工单负责人',       source: 'WorkOrder',    target: 'Employee',     cardinality: 'MANY_TO_ONE' },
    { api_name: 'WorkOrder_Product',    display_name: '工单-成品',     description: '工单产出成品',     source: 'WorkOrder',    target: 'Product',      cardinality: 'MANY_TO_ONE' },
    { api_name: 'Material_Supplier',    display_name: '物料-供应商',   description: '物料来自供应商',   source: 'Material',     target: 'Supplier',     cardinality: 'MANY_TO_ONE' },
    { api_name: 'Material_Warehouse',   display_name: '物料-仓库',     description: '物料存放仓库',     source: 'Material',     target: 'Warehouse',    cardinality: 'MANY_TO_ONE' },
    { api_name: 'BOM_Material',         display_name: 'BOM-物料',      description: 'BOM包含物料',      source: 'BOM',          target: 'Material',     cardinality: 'ONE_TO_MANY' },
    { api_name: 'BOM_Product',          display_name: 'BOM-成品',      description: 'BOM对应成品',      source: 'BOM',          target: 'Product',      cardinality: 'ONE_TO_ONE' },
    { api_name: 'Event_WorkOrder',      display_name: '事件-工单',     description: '事件关联工单',     source: 'Event',        target: 'WorkOrder',    cardinality: 'MANY_TO_ONE' },
    { api_name: 'QualityCheck_Product', display_name: '质检-成品',     description: '质检检验成品',     source: 'QualityCheck', target: 'Product',      cardinality: 'MANY_TO_ONE' },
  ],
  object_types: [
    {
      api_name: 'WorkOrder', display_name: '工单', description: '制造工单或生产订单', property_count: 10,
      primary_key: '工单号 (orderNo)', interfaces: ['可标识', '可时间追溯', '可状态追踪', '可量化'],
      source_system: 'MES',
      properties: [
        { api_name: 'orderNo',      display_name: '工单号',   data_type: 'DT_STRING',   required: true  },
        { api_name: 'status',       display_name: '状态',     data_type: 'DT_STRING',   required: true  },
        { api_name: 'productId',    display_name: '产品ID',   data_type: 'DT_STRING',   required: true  },
        { api_name: 'quantity',     display_name: '数量',     data_type: 'DT_INTEGER',  required: true  },
        { api_name: 'startDate',    display_name: '开始日期', data_type: 'DT_DATETIME'                  },
        { api_name: 'dueDate',      display_name: '计划完工', data_type: 'DT_DATETIME'                  },
        { api_name: 'workCenter',   display_name: '工作中心', data_type: 'DT_STRING'                    },
        { api_name: 'priority',     display_name: '优先级',   data_type: 'DT_INTEGER'                   },
        { api_name: 'createdBy',    display_name: '创建人',   data_type: 'DT_STRING'                    },
        { api_name: 'description',  display_name: '备注',     data_type: 'DT_STRING'                    },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'mes-lite', tool: 'mes_get_work_order',  description: '查询工单详情' },
        { role: 'LIST', mcp_server: 'mes-lite', tool: 'mes_list_work_orders',description: '查询工单列表' },
      ],
    },
    {
      api_name: 'Material', display_name: '物料', description: '生产所需原材料或基础物料', property_count: 7,
      primary_key: '物料编码 (materialCode)', interfaces: ['可标识', '可量化'],
      source_system: 'ERP',
      properties: [
        { api_name: 'materialCode', display_name: '物料编码', data_type: 'DT_STRING',  required: true },
        { api_name: 'name',         display_name: '物料名称', data_type: 'DT_STRING',  required: true },
        { api_name: 'unit',         display_name: '单位',     data_type: 'DT_STRING'                  },
        { api_name: 'category',     display_name: '分类',     data_type: 'DT_STRING'                  },
        { api_name: 'stock',        display_name: '库存量',   data_type: 'DT_DOUBLE'                  },
        { api_name: 'supplierId',   display_name: '供应商ID', data_type: 'DT_STRING'                  },
        { api_name: 'description',  display_name: '描述',     data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'erp-lite', tool: 'erp_get_material',   description: '查询物料详情' },
        { role: 'LIST', mcp_server: 'erp-lite', tool: 'erp_list_materials', description: '查询物料列表' },
      ],
    },
    {
      api_name: 'Equipment', display_name: '设备', description: '生产设备或工作中心', property_count: 8,
      primary_key: '设备编码 (equipmentCode)', interfaces: ['可标识', '可定位', '可状态追踪'],
      source_system: 'CMMS',
      properties: [
        { api_name: 'equipmentCode', display_name: '设备编码', data_type: 'DT_STRING',  required: true },
        { api_name: 'name',          display_name: '设备名称', data_type: 'DT_STRING',  required: true },
        { api_name: 'status',        display_name: '状态',     data_type: 'DT_STRING'                  },
        { api_name: 'location',      display_name: '位置',     data_type: 'DT_STRING'                  },
        { api_name: 'model',         display_name: '型号',     data_type: 'DT_STRING'                  },
        { api_name: 'lastMaintDate', display_name: '最近维保', data_type: 'DT_DATETIME'                },
        { api_name: 'nextMaintDate', display_name: '下次维保', data_type: 'DT_DATETIME'                },
        { api_name: 'workCenter',    display_name: '所属工区', data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'cmms-lite', tool: 'cmms_get_equipment',   description: '查询设备详情' },
        { role: 'LIST', mcp_server: 'cmms-lite', tool: 'cmms_list_equipments', description: '查询设备台账' },
      ],
    },
    {
      api_name: 'BOM', display_name: '物料清单', description: '产品的物料组成结构', property_count: 5,
      primary_key: 'BOM编码 (bomId)', interfaces: ['可标识', '可时间追溯', '可状态追踪'],
      source_system: 'PLM',
      properties: [
        { api_name: 'bomId',      display_name: 'BOM编码', data_type: 'DT_STRING',  required: true },
        { api_name: 'status',     display_name: '状态',    data_type: 'DT_STRING',  required: true },
        { api_name: 'version',    display_name: '版本',    data_type: 'DT_STRING'                  },
        { api_name: 'productId',  display_name: '产品ID',  data_type: 'DT_STRING'                  },
        { api_name: 'description',display_name: '描述',    data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'mes-lite', tool: 'mes_get_bom',   description: '查询BOM详情' },
        { role: 'LIST', mcp_server: 'mes-lite', tool: 'mes_list_boms', description: '查询BOM列表' },
      ],
    },
    {
      api_name: 'Supplier', display_name: '供应商', description: '物料或服务供应商', property_count: 7,
      primary_key: '供应商编码 (supplierCode)', interfaces: ['可标识', 'iface:Contactable'],
      source_system: 'SRM',
      properties: [
        { api_name: 'supplierCode', display_name: '供应商编码', data_type: 'DT_STRING',  required: true },
        { api_name: 'name',         display_name: '供应商名称', data_type: 'DT_STRING',  required: true },
        { api_name: 'level',        display_name: '评级',       data_type: 'DT_STRING'                  },
        { api_name: 'category',     display_name: '物料类别',   data_type: 'DT_STRING'                  },
        { api_name: 'contact',      display_name: '联系人',     data_type: 'DT_STRING'                  },
        { api_name: 'phone',        display_name: '电话',       data_type: 'DT_STRING'                  },
        { api_name: 'address',      display_name: '地址',       data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'srm-lite', tool: 'srm_get_supplier',   description: '查询供应商详情' },
        { role: 'LIST', mcp_server: 'srm-lite', tool: 'srm_list_suppliers', description: '查询供应商列表' },
      ],
    },
    {
      api_name: 'Product', display_name: '产品/成品', description: '制造系统中的通用产品或成品', property_count: 8,
      primary_key: '产品编码 (productCode)', interfaces: ['可标识', '可量化'],
      source_system: 'PLM',
      properties: [
        { api_name: 'productCode', display_name: '产品编码', data_type: 'DT_STRING',  required: true },
        { api_name: 'name',        display_name: '产品名称', data_type: 'DT_STRING',  required: true },
        { api_name: 'version',     display_name: '版本',     data_type: 'DT_STRING'                  },
        { api_name: 'status',      display_name: '状态',     data_type: 'DT_STRING'                  },
        { api_name: 'category',    display_name: '分类',     data_type: 'DT_STRING'                  },
        { api_name: 'customer',    display_name: '客户',     data_type: 'DT_STRING'                  },
        { api_name: 'unit',        display_name: '单位',     data_type: 'DT_STRING'                  },
        { api_name: 'description', display_name: '描述',     data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'plm-lite', tool: 'plm_get_product',   description: '查询产品详情' },
        { role: 'LIST', mcp_server: 'plm-lite', tool: 'plm_list_products', description: '查询产品列表' },
      ],
    },
    {
      api_name: 'Employee', display_name: '员工', description: '生产操作人员或员工', property_count: 7,
      primary_key: '人员编码 (workerId)', interfaces: ['可标识', '可时间追溯'],
      source_system: 'HR',
      properties: [
        { api_name: 'workerId',    display_name: '员工编码', data_type: 'DT_STRING',  required: true },
        { api_name: 'name',        display_name: '姓名',     data_type: 'DT_STRING',  required: true },
        { api_name: 'role',        display_name: '岗位',     data_type: 'DT_STRING'                  },
        { api_name: 'department',  display_name: '部门',     data_type: 'DT_STRING'                  },
        { api_name: 'phone',       display_name: '电话',     data_type: 'DT_STRING'                  },
        { api_name: 'hireDate',    display_name: '入职日期', data_type: 'DT_DATETIME'                },
        { api_name: 'status',      display_name: '在职状态', data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'hr-lite', tool: 'hr_get_employee',   description: '查询员工信息' },
        { role: 'LIST', mcp_server: 'hr-lite', tool: 'hr_list_employees', description: '查询员工列表' },
      ],
    },
    {
      api_name: 'Warehouse', display_name: '仓库', description: '仓储管理系统库位数据', property_count: 6,
      primary_key: '仓库编码 (warehouseCode)', interfaces: ['可标识', '可定位'],
      source_system: 'WMS',
      properties: [
        { api_name: 'warehouseCode', display_name: '仓库编码', data_type: 'DT_STRING',  required: true },
        { api_name: 'name',          display_name: '仓库名称', data_type: 'DT_STRING',  required: true },
        { api_name: 'location',      display_name: '位置',     data_type: 'DT_STRING'                  },
        { api_name: 'capacity',      display_name: '容量',     data_type: 'DT_STRING'                  },
        { api_name: 'utilization',   display_name: '使用率',   data_type: 'DT_STRING'                  },
        { api_name: 'manager',       display_name: '负责人',   data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'LIST', mcp_server: 'wms-lite', tool: 'wms_list_warehouses', description: '查询仓库列表' },
      ],
    },
    {
      api_name: 'QualityCheck', display_name: '质检单', description: '质量管理系统检验记录', property_count: 7,
      primary_key: '记录ID (recordId)', interfaces: ['可标识', '可时间追溯', '可状态追踪'],
      source_system: 'QMS',
      properties: [
        { api_name: 'recordId',    display_name: '记录ID',   data_type: 'DT_STRING',  required: true },
        { api_name: 'workOrderId', display_name: '工单ID',   data_type: 'DT_STRING',  required: true },
        { api_name: 'result',      display_name: '检验结果', data_type: 'DT_STRING'                  },
        { api_name: 'inspector',   display_name: '检验员',   data_type: 'DT_STRING'                  },
        { api_name: 'inspectDate', display_name: '检验日期', data_type: 'DT_DATETIME'                },
        { api_name: 'defects',     display_name: '缺陷数',   data_type: 'DT_INTEGER'                 },
        { api_name: 'remarks',     display_name: '备注',     data_type: 'DT_STRING'                  },
      ],
      tool_bindings: [
        { role: 'GET',  mcp_server: 'qms-lite', tool: 'qms_get_check',   description: '查询质检详情' },
        { role: 'LIST', mcp_server: 'qms-lite', tool: 'qms_list_checks', description: '查询质检记录' },
      ],
    },
  ],
};

export function useOntologySchema() {
  const [schema, setSchema] = useState<OntologySchemaData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    fetch(`${ONTOLOGY_API}/schema`)
      .then((r) => {
        if (!r.ok) throw new Error(`${r.status}`);
        return r.json() as Promise<OntologySchemaData>;
      })
      .then((data) => { if (!cancelled) { setSchema(data); setLoading(false); } })
      .catch(() => {
        if (!cancelled) { setSchema(MOCK_SCHEMA); setLoading(false); setError(null); }
      });

    return () => { cancelled = true; };
  }, []);

  return { schema, loading, error };
}
