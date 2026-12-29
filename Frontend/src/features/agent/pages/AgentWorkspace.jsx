import React from "react";
import { useTaskSocket } from "../../../hooks/useTaskSocket";
import { useVoice } from "../../../hooks/useVoice";
import ApprovalModal from "../components/ApprovalModal";
import TaskProgress from "../components/TaskProgress";
import { useAgent } from "../hooks/useAgent";
import "../agent.scss";

export default function AgentWorkspace() {
  const {
    sendCommand,
    pauseTask,
    resumeTask,
    stopTask,
    respondApproval,
  } = useAgent();

  const voice = useVoice({
    onTranscript: (transcript) => {
      sendCommand(transcript, "voice");
    },
  });

  // Connect live task WebSocket and speak short completion/help cues
  useTaskSocket((cueText) => {
    voice.speak(cueText);
  });

  return (
    <div className="workspace-single">
      <TaskProgress
        onRetry={(cmd) => sendCommand(cmd, "text")}
        onPause={pauseTask}
        onResume={resumeTask}
        onStop={stopTask}
      />
      <ApprovalModal onDecision={respondApproval} />
    </div>
  );
}
