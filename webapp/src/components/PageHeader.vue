<template>
  <header class="page-header">
    <button v-if="showBack" class="back-btn" @click="$emit('goBack')">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor">
        <path d="M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20v-2z"/>
      </svg>
    </button>
    <h1 class="page-title" :class="{ 'with-icon': $slots.icon }">
      <span v-if="$slots.icon" class="title-icon">
        <slot name="icon"></slot>
      </span>
      <span class="title-text">{{ title }}</span>
    </h1>
    <div v-if="$slots.toggle" class="header-toggle">
      <slot name="toggle"></slot>
    </div>
    <div class="header-actions">
      <slot name="actions"></slot>
    </div>
  </header>
</template>

<script setup>
defineProps({
  title: {
    type: String,
    default: ''
  },
  showBack: {
    type: Boolean,
    default: true
  }
})

defineEmits(['goBack'])
</script>

<style scoped>
.page-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: var(--c-bg-0);
  position: sticky;
  top: 0;
  z-index: 50;
}

.back-btn {
  position: relative;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: transparent;
  border: none;
  color: var(--c-text-1);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.back-btn::after {
  content: '';
  position: absolute;
  inset: -2px;
}

.back-btn:hover {
  background: var(--c-bg-3);
}

.page-title {
  flex: 1;
  min-width: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--c-text-1);
  margin: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  display: flex;
  align-items: center;
  gap: 8px;
}

.page-title.with-icon {
  min-width: 0;
}

.title-icon {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  color: var(--c-text-1);
}

.title-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}

.header-actions {
  display: flex;
  gap: 8px;
}

.header-toggle {
  display: flex;
}

/* neu-tab styles for header are in design-system.css */
.header-toggle :deep(.header-tabs) {
  padding: 3px;
}

.header-toggle :deep(.neu-tab) {
  padding: 6px 14px;
  font-size: 13px;
}
</style>
