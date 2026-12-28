import apiClient from "../../../services/apiClient";

export async function createTaskApi(payload) {
  const { data } = await apiClient.post("/api/tasks", payload);
  return data;
}

export async function submitApprovalApi(payload) {
  const { data } = await apiClient.post("/api/tasks/approval", payload);
  return data;
}
