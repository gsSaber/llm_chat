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
        <button type="button" @click="triggerFile" :disabled="disabled">上传文件</button>
        <button type="button" class="send-btn" @click="handleSend" :disabled="disabled">
          {{ disabled ? "发送中" : "发送" }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import axios from "axios";
import FileUploadManager from "./FileUploadManager.vue";
import type { UploadEntry } from "../types";
import { deleteFile as deleteMeta, listFiles, saveFile, type StoredFileMeta } from "../indexeddb/fileStore";

const CHUNK_SIZE = 1024 * 1024; // 1MB

const props = defineProps<{ apiBase: string; disabled?: boolean }>();
const emit = defineEmits<{ (e: "send", payload: { text: string; fileIds: string[] }): void; (e: "error", msg: string): void }>();

const api = axios.create({ baseURL: props.apiBase || "/api" });

const message = ref("");
const uploadEntries = ref<UploadEntry[]>([]);
const fileInput = ref<HTMLInputElement | null>(null);

const busy = computed(() => uploadEntries.value.some((entry) => entry.status !== "ready"));

onMounted(async () => {
  const cached = await listFiles();
  uploadEntries.value = cached.map((meta) => toUploadEntry(meta));
  cached.filter((meta) => meta.status !== "ready").forEach((meta) => uploadFile(meta));
});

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
  const initResp = await api.post("/files/init", {
    file_name: file.name,
    file_size: file.size,
    mime_type: file.type || null,
  });
  const fileId: string = initResp.data.file_id;
  const totalChunks = Math.ceil(file.size / CHUNK_SIZE);
  const buffer = await file.arrayBuffer();
  const meta: StoredFileMeta = {
    fileId,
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

function handleKeydown(event: KeyboardEvent) {
  if (event.key === "Enter" && event.ctrlKey) {
    event.preventDefault();
    handleSend();
  }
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
}

defineExpose({ reset, uploadEntries });
</script>
