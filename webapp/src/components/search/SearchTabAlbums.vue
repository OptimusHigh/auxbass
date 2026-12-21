<template>
  <div class="albums-results-mode">
    <div class="section-header">
      <span class="section-title">
        <Disc3 :size="18" /> Альбомы
      </span>
      <span class="section-count">{{ albumsResults.length }}</span>
    </div>
    <div v-if="albumsResults.length > 0" class="albums-grid">
      <div 
        v-for="album in albumsResults" 
        :key="album.id"
        class="feed-card"
        @click="$emit('goToAlbum', album.id)"
        @contextmenu.prevent="(e) => $emit('menu', e, 'album', album)"
      >
        <div class="feed-card-cover">
          <img 
            v-if="album.cover_url" 
            :src="getCoverUrl(album.cover_url, CoverSize.MEDIUM)" 
            alt="" 
            loading="lazy"
          />
          <Disc3 v-else :size="32" />
        </div>
        <div class="feed-card-title">{{ album.name }}</div>
        <div class="feed-card-subtitle">{{ album.artist }}</div>
        <div v-if="album.tags?.length" class="card-tags">
          <span v-for="t in album.tags.slice(0, 2)" :key="t" class="card-tag">#{{ t }}</span>
        </div>
      </div>
    </div>
    <NoResultsBox v-else-if="!isAlbumsSearching" text="Альбомы не найдены" hint="Попробуйте изменить поисковый запрос" />
  </div>
</template>

<script setup>
import { Disc3 } from 'lucide-vue-next'
import NoResultsBox from '@/components/NoResultsBox.vue'
import { getCoverUrl, CoverSize } from '@/utils'

const props = defineProps({
  albumsResults: { type: Array, required: true },
  isAlbumsSearching: { type: Boolean, required: true }
})

const emit = defineEmits(['goToAlbum', 'menu'])
</script>

<style scoped>
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  letter-spacing: -0.01em;
}

.section-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  padding: 2px 8px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-0, #0d0d0d);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--c-text-2, #b3b3b3);
}

.albums-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(var(--card-min-width, 136px), 1fr));
  gap: 14px;
  margin-top: 8px;
}

@media (min-width: 768px) {
  .albums-grid {
    gap: 16px;
  }
}

.albums-grid .feed-card {
  width: 100%;
  flex: initial;
}

.feed-card {
  flex: 0 0 var(--card-min-width, 136px);
  width: var(--card-min-width, 136px);
  cursor: pointer;
  user-select: none;
  transition: transform var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

@media (min-width: 768px) {
  .feed-card {
    flex: 0 0 var(--card-min-width, 156px);
    width: var(--card-min-width, 156px);
  }
}

.feed-card:hover {
  transform: translateY(-2px);
}

.feed-card:active {
  transform: scale(0.97);
}

.feed-card-cover {
  width: 100%;
  aspect-ratio: 1 / 1;
  border-radius: var(--r-md, 12px);
  overflow: hidden;
  position: relative;
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.055));
  margin-bottom: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3, #808080);
}

.feed-card-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform var(--dur-slow, 320ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.feed-card:hover .feed-card-cover img {
  transform: scale(1.04);
}

.feed-card-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1, #ffffff);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 2px;
}

.feed-card-subtitle {
  font-size: 12px;
  color: var(--c-text-2, #b3b3b3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.card-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}

.card-tag {
  font-size: 10px;
  font-weight: 600;
  color: var(--c-accent, #1db954);
  background: var(--c-bg-0, #0d0d0d);
  border: var(--border-neu-glow, 1px solid rgba(29, 185, 84, 0.25));
  padding: 1px 6px;
  border-radius: 4px;
  white-space: nowrap;
  letter-spacing: 0.2px;
  line-height: 14px;
}

@media (prefers-reduced-motion: reduce) {
  .feed-card,
  .feed-card-cover img {
    transition: none;
  }
}
</style>
