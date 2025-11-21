<template>
  <div v-if="files.length" class="file-grid">
    <div v-for="file in files" :key="file.fileId" class="file-chip">
      <div>
        <strong>{{ file.name }}</strong>
        <small> · {{ file.status }} · {{ Math.round(file.progress) }}%</small>
      </div>
      <button type="button" @click="$emit('remove', file.fileId)">×</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { UploadEntry } from "../types";

defineProps<{ files: UploadEntry[] }>();

defineEmits<{ (e: "remove", fileId: string): void }>();
</script>
