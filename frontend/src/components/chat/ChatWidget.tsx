import { useAuth } from "@/contexts/AuthContext";
import { ChatLauncher } from "./ChatLauncher";
import { ChatPanel } from "./ChatPanel";

export function ChatWidget() {
  const { session } = useAuth();
  // The widget talks to authenticated endpoints; without a session it can only fail.
  if (!session) return null;
  return (
    <>
      <ChatPanel />
      <ChatLauncher />
    </>
  );
}
