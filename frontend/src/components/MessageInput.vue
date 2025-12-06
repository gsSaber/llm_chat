<template>
  <div class="message-input">
    <textarea
      v-model="message"
      placeholder="输入你的问题，或粘贴指令"
      :disabled="disabled"
      @keydown="handleKeydown"
    ></textarea>
    <div class="input-tools">
      <FileUploadManager :files="uploadEntries" @remove="handleRemove" />
      <div class="actions">
        <input ref="fileInput" type="file" multiple hidden @change="handleFileChange" />
        <button
          type="button"
          class="mic-btn"
          :class="{ active: listening }"
          :aria-pressed="listening"
          :disabled="disabled"
          @click="toggleVoiceInput"
          aria-label="语音输入"
        >
          <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true">
            <path
              d="M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Zm5-3a1 1 0 1 0-2 0 3 3 0 0 1-6 0 1 1 0 0 0-2 0 5 5 0 0 0 4 4.9V19h-2a1 1 0 0 0 0 2h6a1 1 0 1 0 0-2h-2v-2.1A5 5 0 0 0 17 12Z"
            />
          </svg>
        </button>
        <button type="button" @click="triggerFile" :disabled="disabled">上传文件</button>
        <button type="button" class="send-btn" @click="handleSend" :disabled="disabled">
          {{ disabled ? "发送中" : "发送" }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import axios from "axios";
import FileUploadManager from "./FileUploadManager.vue";
import type { UploadEntry } from "../types";
import { deleteFile as deleteMeta, listFiles, saveFile, type StoredFileMeta } from "../indexeddb/fileStore";

const CHUNK_SIZE = 1024 * 1024; // 1MB

const props = defineProps<{ apiBase: string; conversationId?: string | null; disabled?: boolean }>();
const emit = defineEmits<{ (e: "send", payload: { text: string; fileIds: string[] }): void; (e: "error", msg: string): void }>();

const api = axios.create({ baseURL: props.apiBase || "/api" });

const message = ref("");
const uploadEntries = ref<UploadEntry[]>([]);
const fileInput = ref<HTMLInputElement | null>(null);
const listening = ref(false);
let recognition: SpeechRecognition | null = null;
let bufferedMessage = "";

const busy = computed(() => uploadEntries.value.some((entry) => entry.status !== "ready"));

watch(
  () => props.conversationId,
  (id) => {
    void loadFiles(id);
  },
  { immediate: true }
);

function toUploadEntry(meta: StoredFileMeta): UploadEntry {
  return {
    fileId: meta.fileId,
    name: meta.name,
    status: meta.status,
    progress: meta.totalChunks ? (meta.uploadedChunks.length / meta.totalChunks) * 100 : 0,
    size: meta.size,
    totalChunks: meta.totalChunks,
    uploadedChunks: meta.uploadedChunks,
  };
}

function triggerFile() {
  fileInput.value?.click();
}

async function handleFileChange(event: Event) {
  const target = event.target as HTMLInputElement;
  const files = target.files;
  if (!files) return;
  for (const file of Array.from(files)) {
    await processFile(file);
  }
  target.value = "";
}

async function processFile(file: File) {
  const conversationId = props.conversationId;
  if (!conversationId) {
    emit("error", "请先选择或创建一个对话");
    return;
  }
  const initResp = await api.post("/files/init", {
    conversation_id: conversationId,
    file_name: file.name,
    file_size: file.size,
    mime_type: file.type || null,
  });
  const fileId: string = initResp.data.file_id;
  const totalChunks = Math.ceil(file.size / CHUNK_SIZE);
  const buffer = await file.arrayBuffer();
  const meta: StoredFileMeta = {
    fileId,
    conversationId,
    name: file.name,
    size: file.size,
    totalChunks,
    uploadedChunks: [],
    status: "pending",
    data: buffer,
  };
  await saveFile(meta);
  uploadEntries.value.push(toUploadEntry(meta));
  uploadFile(meta);
}

async function uploadFile(meta: StoredFileMeta) {
  const working: StoredFileMeta = { ...meta };
  try {
    for (let index = 0; index < working.totalChunks; index += 1) {
      if (working.uploadedChunks.includes(index)) continue;
      const start = index * CHUNK_SIZE;
      const end = Math.min(working.size, start + CHUNK_SIZE);
      const chunk = working.data?.slice(start, end);
      if (!chunk) throw new Error("chunk missing");
      const base64 = arrayBufferToBase64(chunk);
      await api.post("/files/upload_chunk", {
        file_id: working.fileId,
        chunk_index: index,
        total_chunks: working.totalChunks,
        chunk_data: base64,
      });
      working.uploadedChunks = [...working.uploadedChunks, index];
      working.status = "uploading";
      await saveFile(working);
      updateEntry(working);
    }
    await api.post("/files/complete", { file_id: working.fileId });
    working.status = "ready";
    working.data = null;
    await saveFile(working);
    updateEntry(working);
  } catch (error) {
    emit("error", (error as Error).message || "文件上传失败");
  }
}

function updateEntry(meta: StoredFileMeta) {
  uploadEntries.value = uploadEntries.value.map((entry) =>
    entry.fileId === meta.fileId
      ? {
          fileId: meta.fileId,
          name: meta.name,
          status: meta.status,
          progress: meta.totalChunks ? (meta.uploadedChunks.length / meta.totalChunks) * 100 : 0,
          size: meta.size,
          totalChunks: meta.totalChunks,
          uploadedChunks: meta.uploadedChunks,
        }
      : entry
  );
}

async function handleRemove(fileId: string) {
  try {
    await api.delete(`/files/${fileId}`);
  } catch (error) {
    console.warn("delete file failed", error);
  }
  await deleteMeta(fileId);
  uploadEntries.value = uploadEntries.value.filter((entry) => entry.fileId !== fileId);
}

async function handleSend() {
  if (!message.value.trim()) {
    emit("error", "请输入要发送的内容");
    return;
  }
  if (busy.value) {
    emit("error", "仍有文件上传中，请稍候");
    return;
  }
  emit("send", { text: message.value, fileIds: uploadEntries.value.map((entry) => entry.fileId) });
}

function ensureRecognition(): SpeechRecognition | null {
  if (recognition) {
    return recognition;
  }
  const ctor =
    (window as Window & { webkitSpeechRecognition?: typeof SpeechRecognition }).SpeechRecognition ??
    (window as Window & { webkitSpeechRecognition?: typeof SpeechRecognition }).webkitSpeechRecognition;
  if (!ctor) {
    return null;
  }
  recognition = new ctor();
  recognition.lang = "zh-CN";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;
  recognition.onresult = (event: SpeechRecognitionEvent) => {
    let finalChunk = "";
    let interimChunk = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i];
      const text = result?.[0]?.transcript ?? "";
      if (!text.trim()) continue;
      if (result.isFinal) {
        finalChunk += text;
      } else {
        interimChunk = text;
      }
    }
    if (finalChunk) {
      bufferedMessage = message.value = appendTranscript(bufferedMessage, finalChunk);
    } else if (interimChunk) {
      message.value = appendTranscript(bufferedMessage, interimChunk);
    }
  };
  recognition.onerror = () => {
    listening.value = false;
    bufferedMessage = "";
    emit("error", "语音识别失败，请重试");
  };
  recognition.onend = () => {
    if (listening.value) {
      window.setTimeout(() => {
        try {
          recognition?.start();
        } catch {
          listening.value = false;
        }
      }, 200);
    } else {
      bufferedMessage = "";
    }
  };
  return recognition;
}

function appendTranscript(base: string, addition: string): string {
  const normalizedBase = base ?? "";
  const normalizedAddition = addition.trim();
  if (!normalizedAddition) {
    return normalizedBase;
  }
  if (!normalizedBase) {
    return normalizedAddition;
  }
  const needsSpace = !/[\s\n]$/.test(normalizedBase);
  const prefix = needsSpace ? " " : "";
  return `${normalizedBase}${prefix}${normalizedAddition}`;
}

function toggleVoiceInput() {
  if (props.disabled) {
    return;
  }
  if (listening.value) {
    stopVoiceInput();
    return;
  }
  const instance = ensureRecognition();
  if (!instance) {
    emit("error", "当前浏览器不支持语音输入");
    return;
  }
  try {
    instance.start();
    bufferedMessage = message.value;
    listening.value = true;
  } catch (error) {
    listening.value = false;
    emit("error", "无法启动语音识别");
  }
}

function stopVoiceInput() {
  listening.value = false;
  if (!recognition) {
    return;
  }
  try {
    recognition.stop();
  } catch (error) {
    /* noop */
  }
  bufferedMessage = "";
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === "Enter" && event.ctrlKey) {
    event.preventDefault();
    handleSend();
  }
}

async function loadFiles(conversationId?: string | null) {
  if (!conversationId) {
    uploadEntries.value = [];
    return;
  }
  const cached = await listFiles(conversationId);
  uploadEntries.value = cached.map((meta) => toUploadEntry(meta));
  cached.filter((meta) => meta.status !== "ready").forEach((meta) => uploadFile(meta));
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const len = bytes.byteLength;
  for (let i = 0; i < len; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

function reset() {
  message.value = "";
  stopVoiceInput();
}

onBeforeUnmount(() => {
  stopVoiceInput();
});

defineExpose({ reset, uploadEntries });
</script>

<style scoped>
.mic-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.4rem;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  background: #fff;
  color: #374151;
  transition: background 0.2s ease, color 0.2s ease, border-color 0.2s ease;
}

.mic-btn.active {
  background: #2563eb;
  border-color: #1d4ed8;
  color: #fff;
}

.mic-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
