"""Service layer for resolving human-in-the-loop action approvals."""

from fastapi import HTTPException, status

from app.executor.approval_manager import approval_manager
from app.schemas.task_schema import ApprovalDecisionRequest


class ApprovalService:
    """Forwards user approval decisions to the waiting executor future."""

    def submit_decision(self, payload: ApprovalDecisionRequest) -> dict:
        """Resolve a pending approval request or raise 404 if expired/unknown."""
        resolved = approval_manager.resolve_approval(
            approval_id=payload.approval_id,
            approved=payload.approved,
            note=payload.note,
        )
        if not resolved:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Approval request not found or already resolved.",
            )
        return {"ok": True, "approval_id": payload.approval_id, "approved": payload.approved}


approval_service = ApprovalService()
