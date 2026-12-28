import React from "react";
import ConfirmDialog from "../../../components/common/ConfirmDialog";
import { useTask } from "../../../context/TaskContext";

export default function ApprovalModal({ onDecision }) {
  const { pendingApproval } = useTask();

  return (
    <ConfirmDialog
      open={Boolean(pendingApproval)}
      title="Confirm Sensitive Action"
      message={
        pendingApproval?.message ||
        "Pukku is about to perform a sensitive browser action. Do you want to proceed?"
      }
      confirmLabel="Approve & Continue"
      cancelLabel="Reject"
      onConfirm={() => onDecision(true)}
      onCancel={() => onDecision(false)}
    />
  );
}
