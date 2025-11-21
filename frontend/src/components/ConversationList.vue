<template>
  <aside class="sidebar" :class="{ 'is-collapsed': collapsed }">
    <div class="brand">
      <span>LLM CHAT</span>
      <button type="button" @click="$emit('create')">新建对话</button>
    </div>
    <div class="conversation-list">
      <div
        v-for="conversation in conversations"
        :key="conversation.id"
        :class="['conversation-item', { active: conversation.id === activeId }]"
        @click="$emit('select', conversation.id)"
      >
        <div class="conversation-item__content">
          <div class="conversation-title">{{ conversation.title }}</div>
          <small>{{ formatTime(conversation.last_message_at) }}</small>
        </div>
        <button type="button" class="conversation-delete" @click.stop="$emit('delete', conversation.id)">
          删除
        </button>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import dayjs from "dayjs";
import type { ConversationSummary } from "../types";

defineProps<{
  conversations: ConversationSummary[];
  activeId: string | null;
  collapsed: boolean;
}>();

defineEmits<{
  (e: "select", id: string): void;
  (e: "create"): void;
  (e: "delete", id: string): void;
}>();

function formatTime(val: string | null): string {
  if (!val) return "--";
  return dayjs(val).format("MM-DD HH:mm");
}
</script>
