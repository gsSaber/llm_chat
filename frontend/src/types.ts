export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  last_message_at: string | null;
}

export interface ConversationDetail extends ConversationSummary {
  messages: Message[];
}

export interface ConversationDeleteResponse {
  conversation_id: string;
  deleted: boolean;
}

export interface ChatResponse {
  conversation_id: string;
  answer: string;
  references: string[];
}

export interface UploadEntry {
  fileId: string;
  name: string;
  status: "pending" | "uploading" | "ready";
  progress: number;
  size: number;
  totalChunks: number;
  uploadedChunks: number[];
}
