"""workflow_bindings — category→workflow_id 数据覆盖层的单一读写入口。

读取顺序（proposal_action 中执行）：
  先查 workflow_bindings.json，命中则用它；否则回退 CATEGORY_META[cat].workflow_id。

编辑器（FlowEditorPage）通过 POST /orchestrator/workflow-binding 写入。
文件变更即时生效，无需重启。

反模式：绝不往 category_meta.py 源码里写 workflow_id 绑定。
"""
from __future__ import annotations

import json
import os

_BINDINGS_FILE = os.path.join(os.path.dirname(__file__), "workflow_bindings.json")


def load_bindings() -> dict[str, str]:
    """读取当前绑定：{category: workflow_id}。文件不存在时返回空 dict。"""
    try:
        with open(_BINDINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def set_binding(category: str, workflow_id: str) -> None:
    """写入一条 category→workflow_id 绑定。覆盖同名 category 的旧绑定。"""
    bindings = load_bindings()
    bindings[category] = workflow_id
    with open(_BINDINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(bindings, f, ensure_ascii=False, indent=2)
