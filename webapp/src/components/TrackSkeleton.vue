<template>
  <div class="track-skeleton">
    <div class="skeleton-num" />
    <div class="skeleton-main">
      <div class="skeleton-cover" />
      <div class="skeleton-content">
        <div class="skeleton-title" />
        <div class="skeleton-subtitle" />
      </div>
    </div>
    <div class="skeleton-album" />
    <div class="skeleton-plays" />
    <div class="skeleton-duration" />
    <div class="skeleton-like" />
  </div>
</template>

<script setup>
// Visual skeleton matching TrackItem CSS Grid
</script>

<style scoped>
.track-skeleton {
  display: grid;
  grid-template-columns: var(--track-grid-cols);
  align-items: center;
  gap: var(--track-grid-gap, 12px);
  padding: 6px var(--track-row-pad-x, 12px);
  border-radius: var(--r-sm);
  background: transparent;
  height: 58px;
  box-sizing: border-box;
}

.skeleton-num {
  width: 14px;
  height: 12px;
  margin: 0 auto;
  border-radius: 3px;
  background: var(--c-bg-2);
  animation: pulse 1.5s ease-in-out infinite;
}

.skeleton-main {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.skeleton-cover {
  width: 42px;
  height: 42px;
  border-radius: var(--r-sm);
  background: var(--c-bg-2);
  flex-shrink: 0;
  animation: pulse 1.5s ease-in-out infinite;
}

.skeleton-content {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.skeleton-title {
  height: 13px;
  background: var(--c-bg-2);
  border-radius: 4px;
  width: 60%;
  animation: pulse 1.5s ease-in-out infinite;
  animation-delay: 0.1s;
}

.skeleton-subtitle {
  height: 11px;
  background: var(--c-bg-2);
  border-radius: 4px;
  width: 38%;
  animation: pulse 1.5s ease-in-out infinite;
  animation-delay: 0.2s;
}

.skeleton-album {
  height: 11px;
  width: 65%;
  background: var(--c-bg-2);
  border-radius: 4px;
  animation: pulse 1.5s ease-in-out infinite;
}

.skeleton-plays {
  height: 11px;
  width: 36px;
  margin-left: auto;
  background: var(--c-bg-2);
  border-radius: 4px;
  animation: pulse 1.5s ease-in-out infinite;
}

.skeleton-duration {
  width: 34px;
  height: 11px;
  margin-left: auto;
  background: var(--c-bg-2);
  border-radius: 4px;
  animation: pulse 1.5s ease-in-out infinite;
  animation-delay: 0.3s;
}

.skeleton-like {
  width: 16px;
  height: 16px;
  margin: 0 auto;
  border-radius: 50%;
  background: var(--c-bg-2);
  animation: pulse 1.5s ease-in-out infinite;
}

@media (max-width: 1040px) {
  .track-skeleton {
    grid-template-columns: 34px minmax(0, 1.5fr) minmax(90px, 0.7fr) 54px 34px;
  }
  .skeleton-plays {
    display: none;
  }
}

@media (max-width: 767px) {
  .track-skeleton {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 60px;
    padding: 8px 10px;
  }
  .skeleton-num,
  .skeleton-album,
  .skeleton-plays,
  .skeleton-like {
    display: none;
  }
  .skeleton-main {
    flex: 1;
  }
}

@keyframes pulse {
  0%, 100% {
    opacity: 0.35;
  }
  50% {
    opacity: 0.75;
  }
}
</style>
