import apiClient from "../../../services/apiClient";

export async function createTaskApi(payload) {
  const { data } = await apiClient.post("/api/tasks", payload);
  return data;
}

export async function submitApprovalApi(payload) {
  const { data } = await apiClient.post("/api/tasks/approval", payload);
  return data;
}

export async function quickAskApi(query) {
  const { data } = await apiClient.post("/api/tasks/quick-ask", { query });
  return data;
}

export async function pauseTaskApi(taskId) {
  const { data } = await apiClient.post(`/api/tasks/${taskId}/pause`);
  return data;
}

export async function resumeTaskApi(taskId) {
  const { data } = await apiClient.post(`/api/tasks/${taskId}/resume`);
  return data;
}

export async function stopTaskApi(taskId) {
  const { data } = await apiClient.post(`/api/tasks/${taskId}/stop`);
  return data;
}

export async function modifyTaskApi(taskId, instruction) {
  const { data } = await apiClient.post(`/api/tasks/${taskId}/modify`, {
    instruction,
  });
  return data;
}
