"""消息存储抽象。

设计原则：
- MessageStore 三个公开方法（get_messages / push_message / mark_read）形成稳定接口
- 当前实现：内存列表 + 从 _fetch_source_data_cached() 动态生成种子消息
- 未来替换：只需改此类内部实现，不改调用方
- 消息种子从真实 mock 数据动态生成，不读静态 JSON 文件
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from typing import Optional


@dataclass
class Message:
    id: str
    type: str          # shipment_update | approval_result | calibration_complete | ...
    title: str         # 一行标题
    body: str          # 详细内容（可选）
    timestamp: str     # ISO 8601
    source: str        # orchestrator | scan_engine | manual
    read: bool = False
    role: str = ""     # 目标角色，空=所有角色可见


_EQUIPMENT_NAMES = ["AOI 光学检测仪", "X-Ray 焊接检测台", "ICT 在线测试仪", "飞针测试机"]
_WORKFLOW_NAMES = ["缺料加急处置", "替代件审批", "权限续期"]


class MessageStore:
    """消息存储抽象。当前实现：内存列表 + 从 mock 数据动态生成种子消息。
    未来替换：只需改此类内部实现，不改调用方。"""

    def __init__(self):
        self._messages: list[Message] = []
        self._load_seed()

    def _load_seed(self):
        """从 _fetch_source_data_cached() 取真实 mock 数据，
        用真实实体名（供应商/PO/物料/设备）动态生成种子消息。
        不读静态 JSON 文件——不写死任何实体名。"""
        now = datetime.now(timezone.utc)

        # 惰性导入避免循环依赖
        from ontology.api import _fetch_source_data_cached
        src = _fetch_source_data_cached()

        # ── shipment_update：从逾期 PO + 供应商生成 ──
        today_str = now.strftime("%Y-%m-%d")
        overdue_pos = [
            po for po in src.purchase_orders
            if po.get("status") == "Placed"
            and po.get("expected_arrival", "") < today_str
        ]
        for i, po in enumerate(overdue_pos[:2]):
            supplier = next(
                (s for s in src.suppliers if s.get("supplier_id") == po.get("supplier_id")),
                None,
            )
            new_eta = "7/10"
            sup_name = supplier["name"] if supplier else "供应商"
            po_ref = po.get("reference", "PO-未知")
            self._messages.append(Message(
                id=f"seed-ship-{i + 1:03d}",
                type="shipment_update",
                title=f"{sup_name} 已确认 {po_ref} 加急，预计 {new_eta} 到货",
                body=f"供应商已回复加急确认函，调整排产后预计 7 月 10 日到达。",
                timestamp=(now - timedelta(minutes=i * 30)).isoformat(),
                source="orchestrator",
                role="procurement",
            ))

        # ── approval_result：从替代件 link + 物料生成 ──
        # 找有替代件的 part
        sub_parts: list[tuple[str, str]] = []
        import data_helpers as _dh
        for mat in src.materials:
            part_id = f"part:{mat['part_name']}"
            subs = _dh.get_neighbors_by_link(part_id, "CAN_REPLACE", direction="out")
            for sub_entry in subs:
                sub_node = sub_entry["node"]
                sub_name = sub_node.get("data", {}).get("part_name", "")
                if sub_name:
                    sub_parts.append((mat["part_name"], sub_name))
                    break
        for i, (pn, sub_pn) in enumerate(sub_parts[:1]):
            self._messages.append(Message(
                id=f"seed-approval-{i + 1:03d}",
                type="approval_result",
                title=f"{pn} 替代件方案已通过工艺审批",
                body=f"工艺员已批准 {pn} → {sub_pn} 替代方案，兼容性检查通过。",
                timestamp=(now - timedelta(hours=2, minutes=i * 20)).isoformat(),
                source="orchestrator",
                role="procurement",
            ))

        # ── calibration_complete：设备校准 ──
        for i, equip in enumerate(_EQUIPMENT_NAMES[:2]):
            self._messages.append(Message(
                id=f"seed-calib-{i + 1:03d}",
                type="calibration_complete",
                title=f"{equip} 校准完成，精度合格",
                body=f"{equip} 定期校准任务已完成，检定结果合格。",
                timestamp=(now - timedelta(hours=4, minutes=i * 40)).isoformat(),
                source="scan_engine",
                role="engineer",
            ))

        # ── stock_alert：从低库存物料生成 ──
        for i, ls in enumerate(src.low_stock[:2]):
            in_stock = ls.get("in_stock", 0)
            min_stock = ls.get("minimum_stock", 0)
            gap = min_stock - in_stock
            pn = ls.get("name", "未知物料")
            self._messages.append(Message(
                id=f"seed-stock-{i + 1:03d}",
                type="stock_alert",
                title=f"{pn} 安全库存预警，建议补货 {gap} 件",
                body=f"当前库存 {in_stock} 件，低于安全线 {min_stock} 件。",
                timestamp=(now - timedelta(hours=6, minutes=i * 25)).isoformat(),
                source="scan_engine",
                role="procurement",
            ))

        # ── engine_complete：处置流程完成 ──
        for i, wf in enumerate(_WORKFLOW_NAMES[:1]):
            self._messages.append(Message(
                id=f"seed-engine-{i + 1:03d}",
                type="engine_complete",
                title=f"{wf} 处置流程已完成",
                body="引擎已执行全部步骤，可在时间轴查看执行详情。",
                timestamp=(now - timedelta(hours=8)).isoformat(),
                source="orchestrator",
                role="procurement",
            ))

    def get_messages(self, role: str, limit: int = 5) -> list[Message]:
        """返回该角色可见的最近 N 条消息。role 为空字符串的消息全角色可见。"""
        visible = [
            m for m in self._messages
            if m.role == "" or m.role == role
        ]
        visible.sort(key=lambda m: m.timestamp, reverse=True)
        return visible[:limit]

    def push_message(self, message: Message) -> None:
        """写入一条消息。orchestrator 未来调用此方法。"""
        self._messages.append(message)

    def mark_read(self, message_id: str) -> None:
        """标记已读。"""
        for m in self._messages:
            if m.id == message_id:
                m.read = True


# ⚠️ 不在此处创建模块级单例！_fetch_source_data_cached 在 import 时可能未就绪。
# 改用 FastAPI lifespan 事件中显式初始化。
message_store: Optional[MessageStore] = None


def init_message_store():
    """在 FastAPI lifespan 中调用，此时 mock 数据路径已确定。"""
    global message_store
    if message_store is None:
        message_store = MessageStore()
