import apiClient from "../../../services/apiClient";

export async function fetchTaskHistoryApi() {
  const { data } = await apiClient.get("/api/tasks");
  return data;
}
