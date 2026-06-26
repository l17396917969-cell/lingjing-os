"""
角色注册表 — 唯一真相源。
加角色：在 ROLE_REGISTRY 追加一条，其余文件自动派生。
"""

ROLE_REGISTRY: list[dict] = [
    {
        "id": "procurement",
        "name": "采购员",
        "label": "采购岗",
        "description": "缺料处置、采购草案审批与跟单",
        "shell": "operator",
        "agentLabel": "采购助手",
        "agentName": "procurement-agent",
        "appIds": ["stock-monitor", "supplier-mgmt", "material-shortage"],
        # chips: {part} 由前端替换为热点物料名，{id} 替换为角色 id
        "chips": [
            {"id": "p1", "label": "看影响范围", "query": "如果 {part} 缺料持续 3 天,会影响哪些工单和客户交期?"},
            {"id": "p2", "label": "看关联物料", "query": "{part} 用在哪些在产工单?上下游还有哪些关联?"},
            {"id": "p3", "label": "找历史案例", "query": "{part} 上次缺料是怎么解决的?用了多久?"},
            {"id": "p4", "label": "看物料快照", "query": "{part} 库存还剩多少?还能用多久?"},
            {"id": "p5", "label": "开放问答", "query": "__OPEN_QA__:{id}"},
        ],
        "openQaPool": [
            "这周排产压力最大的环节在哪条线?",
            "最近一段时间哪类物料的采购周期变长了?",
            "我手上待处理的事项里,先做哪一件最划算?",
            "本周新到货的物料里,质量问题集中在谁?",
            "从履约表现看,哪些供应商值得长期合作?",
            "如果只能保一个紧急工单,优先保哪一个?",
            "我们最近一次缺料是怎么扛过来的?",
            "同样规格的物料,A 货 B 货成本差多少?",
        ],
    },
    {
        "id": "engineer",
        "name": "工艺员",
        "label": "工艺岗",
        "description": "工艺路线、替代件审批与兼容性确认",
        "shell": "operator",
        "agentLabel": "工程助手",
        "agentName": "engineer-agent",
        "appIds": ["bom-exception", "process-route"],
        "chips": [
            {"id": "e1", "label": "查兼容性", "query": "{part} 替代件的电气、机械、工艺兼容性如何?"},
            {"id": "e2", "label": "看工艺路线", "query": "{part} 在 SMT 工序的工艺路线和关键步骤?"},
            {"id": "e3", "label": "查驳回历史", "query": "{part} 同类件历史驳回案例和理由有哪些?"},
            {"id": "e4", "label": "看影响范围", "query": "如果驳回 {part} 替代件方案,会影响哪些工单?"},
            {"id": "e5", "label": "开放问答", "query": "__OPEN_QA__:{id}"},
        ],
        "openQaPool": [
            "最近这条线的异常率为什么上来了?",
            "同类件历史驳回主因集中在什么环节?",
            "SMT 工序最近一周的良率波动正常吗?",
            "哪些规程版本的现场反馈不太理想?",
            "相似工艺路线之间能不能合并优化?",
        ],
    },
    {
        "id": "workshop_supervisor",
        "name": "车间主任",
        "label": "车间岗",
        "description": "厂房权限、人员到岗与现场异常处置",
        "shell": "operator",
        "agentLabel": "车间主任",
        "agentName": "workshop-agent",
        "appIds": ["facility-access"],
        "chips": [
            {"id": "ws1", "label": "开放问答", "query": "__OPEN_QA__:{id}"},
        ],
        "openQaPool": [
            "今天哪几条线的人员到岗情况需要关注?",
            "当前有哪些厂房权限申请还在审批中?",
            "上周现场异常最集中在哪个工序?",
            "设备故障率最高的是哪个区域?",
        ],
    },
    {
        "id": "inspector",
        "name": "质检员",
        "label": "质检岗",
        "description": "设备校准、测量系统完整性与质量预警处置",
        "shell": "operator",
        "agentLabel": "设备助手",
        "agentName": "inspector-agent",
        "appIds": ["equipment-calibration"],
        "chips": [
            {"id": "i1", "label": "校准超期设备", "query": "当前有哪些设备校准已超期还在线运行?"},
            {"id": "i2", "label": "本周不良率", "query": "本周哪条线的质检不良率最高?"},
            {"id": "i3", "label": "即将到期", "query": "有哪些测量仪器的校准到期在下个月内?"},
            {"id": "i4", "label": "开放问答", "query": "__OPEN_QA__:{id}"},
        ],
        "openQaPool": [
            "当前有哪些设备校准已超期还在线运行?",
            "最近一批次的扭矩记录有没有异常数据?",
            "本周哪条线的质检不良率最高?",
            "有哪些测量仪器的校准到期在下个月内?",
            "上次质量预警是什么原因触发的?",
        ],
    },
    {
        "id": "admin",
        "name": "系统管理员",
        "label": "管理员",
        "description": "完整权限，可访问本体管理与配置",
        "shell": "admin",
        "agentLabel": "管理助手",
        "agentName": "admin-agent",
        "appIds": [],
        "chips": [],
        "openQaPool": [],
    },
]

_BY_ID: dict[str, dict] = {r["id"]: r for r in ROLE_REGISTRY}


def get_role(role_id: str) -> dict | None:
    return _BY_ID.get(role_id)


# 派生常量，供 ontology/api.py import 替换旧硬编码
APP_TO_AGENT: dict[str, tuple[str, str]] = {}
for _r in ROLE_REGISTRY:
    for _app in _r.get("appIds", []):
        APP_TO_AGENT[_app] = (_r["id"], _r["agentLabel"])

AGENT_ROLES: dict[str, dict] = {
    r["id"]: {"agentRole": r["id"], "agentLabel": r["agentLabel"]}
    for r in ROLE_REGISTRY
}
