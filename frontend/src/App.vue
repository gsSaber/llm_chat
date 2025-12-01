<template>
  <div
    class="app-shell"
    :class="{ 'sidebar-hidden': !sidebarOpen }"
    :style="{ '--sidebar-width': sidebarOpen ? '320px' : '96px' }"
  >
    <div class="sidebar-region" :class="{ 'is-collapsed': !sidebarOpen }">
      <button
        type="button"
        class="sidebar-toggle ghost"
        :aria-pressed="sidebarOpen"
        @click="toggleSidebar()"
      >
        <span class="sidebar-toggle__icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M4 7h16" stroke-linecap="round" />
            <path d="M4 12h10" stroke-linecap="round" />
            <path d="M4 17h16" stroke-linecap="round" />
          </svg>
        </span>
        <span class="sidebar-toggle__label">{{ sidebarOpen ? "收起边栏" : "展开边栏" }}</span>
      </button>
      <ConversationList
        v-show="sidebarOpen"
        :conversations="conversations"
        :active-id="activeConversationId"
        :collapsed="!sidebarOpen"
        @select="selectConversation"
        @create="createConversation"
        @delete="handleDeleteConversation"
      />
    </div>
    <ChatWindow :messages="messages" :active-title="activeConversation?.title ?? '新的对话'">
      <MessageInput
        ref="messageInput"
        :api-base="apiBase"
        :conversation-id="activeConversationId"
        :disabled="sending"
        @send="handleSend"
        @error="notify"
      />
    </ChatWindow>
    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import axios from "axios";
import ConversationList from "./components/ConversationList.vue";
import ChatWindow from "./components/ChatWindow.vue";
import MessageInput from "./components/MessageInput.vue";
import type { ConversationDetail, ConversationSummary, Message } from "./types";

const apiBase = import.meta.env.VITE_API_BASE_URL ?? "/api";
const api = axios.create({ baseURL: apiBase });

const conversations = ref<ConversationSummary[]>([]);
const activeConversationId = ref<string | null>(null);
const messages = ref<Message[]>([]);
const sending = ref(false);
const toast = ref<string | null>(null);
const messageInput = ref<InstanceType<typeof MessageInput> | null>(null);
const sidebarOpen = ref(true);

const activeConversation = computed(() => {
  return conversations.value.find((item) => item.id === activeConversationId.value) ?? null;
});

onMounted(async () => {
  await fetchConversations();
});

async function fetchConversations() {
  const resp = await api.get<ConversationSummary[]>("/conversations");
  conversations.value = resp.data;
  if (!resp.data.length && !activeConversationId.value) {
    await createConversation();
    return;
  }
  if (!activeConversationId.value && resp.data.length) {
    await selectConversation(resp.data[0].id);
  }
}

async function selectConversation(id: string) {
  activeConversationId.value = id;
  const resp = await api.get<ConversationDetail>(`/conversations/${id}`);
  messages.value = resp.data.messages;
}

async function createConversation() {
  const resp = await api.post<{ conversation_id: string }>("/conversations");
  activeConversationId.value = resp.data.conversation_id;
  messages.value = [];
  await fetchConversations();
}

async function handleSend(payload: { text: string; fileIds: string[] }) {
  let optimisticMessageId: string | null = null;
  let assistantMessageId: string | null = null;
  try {
    sending.value = true;
    await ensureActiveConversation();
    optimisticMessageId = addLocalMessage(payload.text);
    assistantMessageId = addAssistantPlaceholder();
    const finalConversationId = await streamReply(payload, assistantMessageId);
    await selectConversation(finalConversationId);
    await fetchConversations();
    messageInput.value?.reset();
  } catch (error) {
    if (optimisticMessageId) {
      removeLocalMessage(optimisticMessageId);
    }
    if (assistantMessageId) {
      removeLocalMessage(assistantMessageId);
    }
    notify("发送失败，请稍后重试");
    console.error(error);
  } finally {
    sending.value = false;
  }
}

async function ensureActiveConversation() {
  if (activeConversationId.value) return;
  await createConversation();
}

function addLocalMessage(content: string): string {
  const tempId = generateTempId();
  const optimistic: Message = {
    id: tempId,
    role: "user",
    content,
    created_at: new Date().toISOString(),
  };
  messages.value = [...messages.value, optimistic];
  return tempId;
}

function addAssistantPlaceholder(): string {
  const tempId = generateTempId();
  const placeholder: Message = {
    id: tempId,
    role: "assistant",
    content: "",
    created_at: new Date().toISOString(),
  };
  messages.value = [...messages.value, placeholder];
  return tempId;
}

function appendToMessage(id: string, delta: string) {
  messages.value = messages.value.map((msg) =>
    msg.id === id ? { ...msg, content: `${msg.content ?? ""}${delta}` } : msg
  );
}

function removeLocalMessage(id: string) {
  messages.value = messages.value.filter((msg) => msg.id !== id);
}

function generateTempId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `local-${crypto.randomUUID()}`;
  }
  return `local-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function toggleSidebar(force?: boolean) {
  if (typeof force === "boolean") {
    sidebarOpen.value = force;
    return;
  }
  sidebarOpen.value = !sidebarOpen.value;
}

async function handleDeleteConversation(id: string) {
  try {
    conversations.value = conversations.value.filter((item) => item.id !== id);
    if (activeConversationId.value === id) {
      activeConversationId.value = null;
      messages.value = [];
    }

    await api.delete(`/conversations/${id}`);
    await fetchConversations();
  } catch (error) {
    await fetchConversations();
    notify("删除对话失败，请稍后再试");
    console.error(error);
  }
}

async function streamReply(payload: { text: string; fileIds: string[] }, assistantMessageId: string): Promise<string> {
  const conversationIdForRequest = activeConversationId.value;
  const resp = await fetch(`${apiBase}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      conversation_id: conversationIdForRequest,
      message: payload.text,
      file_ids: payload.fileIds,
    }),
  });

  if (!resp.ok || !resp.body) {
    throw new Error("streaming response unavailable");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalConversationId = conversationIdForRequest ?? null;

  const processBuffer = () => {
    let idx;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const rawEvent = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      handleSseEvent(rawEvent);
    }
  };

  const handleSseEvent = (chunk: string) => {
    if (!chunk.trim()) return;
    const lines = chunk.split(/\n/);
    let eventType = "message";
    let data = "";
    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventType = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        data += line.slice(5).replace(/^\s?/, "");
      }
    }

    if (!data) {
      return;
    }

    if (eventType === "meta") {
      try {
        const parsed = JSON.parse(data);
        if (parsed.conversation_id) {
          finalConversationId = parsed.conversation_id;
          if (!activeConversationId.value) {
            activeConversationId.value = parsed.conversation_id;
          }
        }
      } catch (error) {
        console.warn("meta event parse error", error);
      }
      return;
    }

    if (eventType === "token") {
      try {
        const parsed = JSON.parse(data);
        if (parsed.delta && assistantMessageId) {
          appendToMessage(assistantMessageId, parsed.delta);
        }
      } catch (error) {
        console.warn("token event parse error", error);
      }
      return;
    }
    if (eventType === "done") {
      return;
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (value) {
      buffer += decoder.decode(value, { stream: true });
      processBuffer();
    }
    if (done) break;
  }
  buffer += decoder.decode();
  processBuffer();

  if (!finalConversationId) {
    throw new Error("missing conversation id");
  }
  return finalConversationId;
}

function notify(message: string) {
  toast.value = message;
  setTimeout(() => {
    toast.value = null;
  }, 3000);
}
</script>
