<template>
  <section class="main-panel">
    <header class="chat-header">
      <div class="chat-title">
        <p class="eyebrow">当前对话</p>
        <h1>{{ activeTitle }}</h1>
      </div>
      <div class="chat-header-actions">
        <span class="status-pill">
          {{ messages.length ? `更新于 ${formatTime(messages[messages.length - 1].created_at)}` : "等待提问" }}
        </span>
      </div>
    </header>
    <div class="chat-window" ref="scrollRef">
      <div
        v-for="message in messages"
        :key="message.id"
        :class="['message-bubble', message.role === 'user' ? 'message-user' : 'message-assistant']"
      >
        <div class="message-meta">
          {{ message.role === 'user' ? '我' : 'LLM' }} · {{ formatTime(message.created_at) }}
        </div>
        <div v-html="formatMarkdown(message.content)"></div>
      </div>
    </div>
    <slot />
  </section>
</template>

<script setup lang="ts">
import { onUpdated, ref } from "vue";
import dayjs from "dayjs";
import type { Message } from "../types";
import { marked } from "marked";

defineProps<{ messages: Message[]; activeTitle: string }>();

const scrollRef = ref<HTMLDivElement | null>(null);

onUpdated(() => {
  const el = scrollRef.value;
  if (el) {
    el.scrollTop = el.scrollHeight;
  }
});

function formatTime(val: string): string {
  return dayjs(val).format("MM-DD HH:mm");
}

function formatMarkdown(content: string): string {
  return marked.parse(content, { breaks: true });
}
</script>
