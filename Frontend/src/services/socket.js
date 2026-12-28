const WS_BASE_URL =
  import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000";

/**
 * Create an authenticated WebSocket connection for task progress & browser stream.
 */
export function createTaskSocket(token) {
  const url = `${WS_BASE_URL.replace(/\/$/, "")}/api/tasks/ws?token=${encodeURIComponent(token)}`;
  return new WebSocket(url);
}
