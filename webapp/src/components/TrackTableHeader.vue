<template>
  <div class="track-table-header" :class="{ 'with-add': showAddToLibrary }">
    <div class="col-num">#</div>
    <div class="col-title">Название <span class="col-dot">•</span> Артист</div>
    <div class="col-album">Альбом / Тег</div>
    <div class="col-plays">Прослушивания</div>
    <div class="col-duration">Длина</div>
    <div class="col-like" aria-label="Нравится">
      <Heart :size="13" />
    </div>
    <div v-if="showAddToLibrary" class="col-add" aria-label="Добавить"></div>
  </div>
</template>

<script setup>
import { Heart } from 'lucide-vue-next'

defineProps({
  showAddToLibrary: {
    type: Boolean,
    default: false
  }
})
</script>

<style scoped>
.track-table-header {
  display: grid;
  grid-template-columns: var(--track-grid-cols);
  align-items: center;
  gap: var(--track-grid-gap, 12px);
  padding: 6px var(--track-row-pad-x, 12px) 8px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  margin-bottom: 4px;
  font-size: 11px;
  font-weight: 600;
  color: var(--c-text-3);
  letter-spacing: 0.03em;
  user-select: none;
}

.track-table-header.with-add {
  grid-template-columns: var(--track-grid-cols-with-add);
}

.col-num {
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.col-title {
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.col-dot {
  opacity: 0.55;
  margin: 0 2px;
}

.col-album {
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.col-plays {
  text-align: right;
  white-space: nowrap;
}

.col-duration {
  text-align: right;
  white-space: nowrap;
}

.col-like {
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0.7;
}

@media (max-width: 1040px) {
  .track-table-header {
    grid-template-columns: 34px minmax(0, 1.5fr) minmax(90px, 0.7fr) 54px 34px;
  }
  .track-table-header.with-add {
    grid-template-columns: 34px minmax(0, 1.5fr) minmax(90px, 0.7fr) 54px 34px 34px;
  }
  .col-plays {
    display: none;
  }
}

@media (max-width: 767px) {
  .track-table-header {
    display: none;
  }
}
</style>
