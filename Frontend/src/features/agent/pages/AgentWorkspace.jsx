import React from "react";
import BrowserView from "../../../components/browser/BrowserView";
import TabList from "../../../components/browser/TabList";
import { useTaskSocket } from "../../../hooks/useTaskSocket";
import { useVoice } from "../../../hooks/useVoice";
import ApprovalModal from "../components/ApprovalModal";
import ChatBox from "../components/ChatBox";
import TaskProgress from "../components/TaskProgress";
import { useAgent } from "../hooks/useAgent";
import "../agent.scss";

export default function AgentWorkspace() {
  const { sending, sendCommand, respondApproval } = useAgent();

  const voice = useVoice({
    onTranscript: (transcript) => {
      sendCommand(transcript, "voice");
    },
  });

  // Connect live task WebSocket and speak agent replies automatically
  useTaskSocket((replyText) => {
    voice.speak(replyText);
  });

  return (
    <div className="workspace-grid">
      <div className="workspace-left">
        <ChatBox onSend={sendCommand} sending={sending} voice={voice} />
        <TaskProgress />
      </div>

      <div className="workspace-right">
        <BrowserView />
        <TabList />
      </div>

      <ApprovalModal onDecision={respondApproval} />
    </div>
  );
}
