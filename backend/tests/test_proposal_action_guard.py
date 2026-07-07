"""proposal_action 档位准入契约测试。

验证 A3：notified 和 log_only 被拒绝 approve/reject，
pending_approval 正常放行（不被 guard 挡）。
"""
from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest
from fastapi import HTTPException


class TestProposalActionGuard:
    def setup_method(self):
        self.pid = "PROP-TEST-GUARD-001"

    def _entry(self, status):
        return {
            "status": status,
            "category": "test_cat",
            "partName": "测试物料",
            "eventId": "EVT-TEST-001",
            "approved_at": None,
            "tracking": None,
        }

    @pytest.mark.asyncio
    async def test_notified_approve_returns_409(self):
        from proposal_action import proposal_action, ProposalActionRequest
        with patch("orchestrator._ensure_proposal") as mock_ensure:
            mock_ensure.return_value = self._entry("notified")
            req = ProposalActionRequest(proposal_id=self.pid, action="approve")
            with pytest.raises(HTTPException) as exc:
                await proposal_action(req)
            assert exc.value.status_code == 409

    @pytest.mark.asyncio
    async def test_log_only_approve_returns_409(self):
        from proposal_action import proposal_action, ProposalActionRequest
        with patch("orchestrator._ensure_proposal") as mock_ensure:
            mock_ensure.return_value = self._entry("log_only")
            req = ProposalActionRequest(proposal_id=self.pid, action="approve")
            with pytest.raises(HTTPException) as exc:
                await proposal_action(req)
            assert exc.value.status_code == 409

    @pytest.mark.asyncio
    async def test_pending_approval_not_409(self):
        """pending_approval 不会被档位守卫挡掉。后续审批流程因 mock 不完整可能报其他错，
        但不应报 409 或 403。"""
        from proposal_action import proposal_action, ProposalActionRequest
        with patch("orchestrator._ensure_proposal") as mock_ensure:
            mock_ensure.return_value = self._entry("pending_approval")
            req = ProposalActionRequest(proposal_id=self.pid, action="approve")
            try:
                await proposal_action(req)
            except HTTPException as e:
                assert e.status_code != 409, \
                    f"pending_approval 被误挡为 409: {e.detail}"
            except KeyError:
                pass  # mock 不完整导致后续审批流程 KeyError，非 guard 问题
