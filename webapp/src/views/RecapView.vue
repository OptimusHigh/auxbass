<template>
  <div
    class="recap-overlay"
    :class="{ 'is-dashboard': isDesktopDashboard }"
    @keydown.left.prevent="isDesktopDashboard ? null : prevSlide()"
    @keydown.right.prevent="isDesktopDashboard ? null : nextSlide()"
    @keydown.space.prevent="isDesktopDashboard ? null : togglePause()"
    @keydown.esc.prevent="closeRecap"
    tabindex="0"
    ref="overlayRef"
  >
    <!-- Desktop Bento Dashboard -->
    <div v-if="isDesktopDashboard" class="recap-desktop-shell">
      <header class="desktop-header">
        <div class="desktop-title-group">
          <div class="story-brand">
            <div class="story-brand-dot"></div>
            <span class="story-brand-title">{{ appTitle }}</span>
            <span class="story-brand-year">{{ year }}</span>
          </div>
          <h1 class="desktop-hero-title">Итоги {{ year }} года</h1>
        </div>

        <div class="desktop-header-actions">
          <button class="neu-btn-rubber desktop-action-btn" @click="viewMode = 'stories'">
            <Play :size="16" />
            <span>Режим сторис</span>
          </button>
          <button class="neu-btn-rubber desktop-action-btn" @click="copySummary">
            <Check v-if="copied" :size="16" />
            <Copy v-else :size="16" />
            <span>{{ copied ? 'Скопировано' : 'Скопировать' }}</span>
          </button>
          <button class="neu-btn-primary desktop-share-btn" @click="shareRecap">
            <Share2 :size="16" />
            <span>Поделиться</span>
          </button>
          <button
            class="neu-btn-icon story-ctrl-btn"
            @click="closeRecap"
            title="Закрыть"
            aria-label="Закрыть"
          >
            <X :size="18" />
          </button>
        </div>
      </header>

      <div v-if="loading" class="desktop-bento-grid recap-skeleton" aria-busy="true" aria-label="Загрузка итогов года">
        <section class="desktop-kpi-row">
          <div v-for="i in 4" :key="i" class="neu-kpi-card skeleton-kpi-card">
            <div class="skel-block skel-icon"></div>
            <div class="skel-block skel-val"></div>
            <div class="skel-block skel-lbl"></div>
          </div>
        </section>

        <section class="neu-lcd-strip desktop-lcd-strip skeleton-lcd">
          <div v-for="i in 4" :key="i" class="skel-block skel-lcd-item"></div>
        </section>

        <section class="desktop-mid-grid">
          <div class="neu-bento-card skeleton-bento">
            <div class="skel-block skel-head"></div>
            <div class="skel-block skel-chart"></div>
            <div class="records-row">
              <div class="skel-block skel-pill"></div>
              <div class="skel-block skel-pill"></div>
            </div>
          </div>
          <div class="neu-bento-card skeleton-bento">
            <div class="skel-block skel-head"></div>
            <div class="kpi-grid">
              <div v-for="i in 4" :key="i" class="neu-kpi-card skeleton-kpi-card">
                <div class="skel-block skel-val"></div>
                <div class="skel-block skel-lbl"></div>
              </div>
            </div>
          </div>
        </section>
      </div>

      <div v-else-if="error" class="desktop-state-box">
        <p class="story-state-text">{{ error }}</p>
        <button class="neu-btn-primary" @click="fetchRecap">Повторить</button>
      </div>

      <div v-else-if="recap" class="desktop-bento-grid">
        <!-- Row 1: KPI Cards -->
        <section class="desktop-kpi-row">
          <div class="neu-kpi-card accent-card">
            <div class="kpi-icon"><Music :size="20" /></div>
            <div class="kpi-value">{{ formatNumber(recap.overview.total_tracks) }}</div>
            <div class="kpi-label">Треков в базе</div>
          </div>
          <div class="neu-kpi-card">
            <div class="kpi-icon"><Users :size="20" /></div>
            <div class="kpi-value">{{ formatNumber(recap.overview.total_users) }}</div>
            <div class="kpi-label">Слушателей</div>
          </div>
          <div class="neu-kpi-card">
            <div class="kpi-icon"><Clock :size="20" /></div>
            <div class="kpi-value">{{ totalHours }} ч</div>
            <div class="kpi-label">Непрерывного звучания</div>
          </div>
          <div class="neu-kpi-card">
            <div class="kpi-icon"><HardDrive :size="20" /></div>
            <div class="kpi-value">{{ totalGigabytes }} ГБ</div>
            <div class="kpi-label">Аудио в Telegram</div>
          </div>
        </section>

        <!-- Row 1.5: LCD Strip -->
        <section class="neu-lcd-strip desktop-lcd-strip">
          <div class="lcd-stat">
            <Headphones :size="16" />
            <span>{{ formatNumber(recap.overview.total_plays) }} прослушиваний</span>
          </div>
          <div class="lcd-stat">
            <Heart :size="16" />
            <span>{{ formatNumber(recap.overview.total_likes) }} лайков</span>
          </div>
          <div class="lcd-stat">
            <Disc :size="16" />
            <span>{{ formatNumber(recap.overview.total_albums) }} альбомов</span>
          </div>
          <div class="lcd-stat">
            <Sparkles :size="16" />
            <span>{{ formatNumber(recap.overview.total_playlists) }} плейлистов</span>
          </div>
          <div class="lcd-stat">
            <TrendingUp :size="16" />
            <span>{{ formatNumber(recap.overview.total_tags) }} тегов · {{ formatNumber(recap.overview.total_lyrics) }} текстов</span>
          </div>
        </section>

        <!-- Row 2: Monthly Rhythm + Personal Contribution -->
        <section class="desktop-mid-grid">
          <div class="neu-bento-card">
            <div class="bento-head">
              <div class="slide-kicker">
                <TrendingUp :size="15" />
                <span>Ритм года</span>
              </div>
              <span class="bento-meta">Пик: {{ peakMonthName }} · {{ formatNumber(recap.records.peak_month.tracks) }} треков</span>
            </div>

            <div class="neu-chart-well desktop-chart-well">
              <div class="monthly-bars desktop-monthly-bars">
                <div
                  v-for="m in recap.monthly_activity"
                  :key="m.month"
                  class="month-col"
                >
                  <span class="month-count" v-if="m.tracks > 0">{{ formatCompact(m.tracks) }}</span>
                  <div class="month-bar-track">
                    <div
                      class="month-bar-fill"
                      :class="{ 'is-peak': m.month === recap.records.peak_month.month && m.tracks > 0 }"
                      :style="getMonthBarStyle(m.tracks)"
                    ></div>
                  </div>
                  <span class="month-short">{{ shortMonth(m.label) }}</span>
                </div>
              </div>
            </div>

            <div class="records-row">
              <div class="neu-mini-pill">
                <span class="pill-label">Средний трек</span>
                <span class="pill-value">{{ formatDuration(recap.records.avg_duration_seconds) }}</span>
              </div>
              <div class="neu-mini-pill" v-if="recap.records.longest_track">
                <span class="pill-label">Самый длинный трек</span>
                <span class="pill-value">{{ recap.records.longest_track.artist }} — {{ recap.records.longest_track.title }} · {{ formatDuration(recap.records.longest_track.duration) }}</span>
              </div>
            </div>
          </div>

          <div class="neu-bento-card personal-bento">
            <div class="bento-head">
              <div class="slide-kicker">
                <Headphones :size="15" />
                <span>Твой вклад</span>
              </div>
              <span class="bento-meta" v-if="joinedFormatted">С нами с {{ joinedFormatted }}</span>
            </div>

            <div class="kpi-grid">
              <div class="neu-kpi-card accent-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.tracks_count) }}</div>
                <div class="kpi-label">Треков у тебя</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.plays_count) }}</div>
                <div class="kpi-label">Прослушиваний</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.liked_count) }}</div>
                <div class="kpi-label">Лайков</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.playlists_count) }}</div>
                <div class="kpi-label">Плейлистов</div>
              </div>
            </div>

            <div class="personal-highlights" v-if="recap.personal.top_artist || recap.personal.top_genre">
              <div class="neu-mini-pill" v-if="recap.personal.top_artist">
                <span class="pill-label">Твой главный артист</span>
                <span class="pill-value">{{ recap.personal.top_artist }}</span>
              </div>
              <div class="neu-mini-pill" v-if="recap.personal.top_genre">
                <span class="pill-label">Твой главный жанр</span>
                <span class="pill-value">{{ recap.personal.top_genre }}</span>
              </div>
            </div>
          </div>
        </section>

        <!-- Row 3: Sources + Genres + Charts -->
        <section class="desktop-bot-grid">
          <div class="neu-bento-card">
            <div class="bento-head">
              <div class="slide-kicker">
                <UploadCloud :size="15" />
                <span>Источники музыки</span>
              </div>
            </div>
            <div class="sources-stack">
              <div v-if="recap.import_sources.import_files.length" class="neu-source-card highlight">
                <div class="source-icon"><FileSpreadsheet :size="18" /></div>
                <div class="source-info">
                  <div class="source-title">Импорт плейлистов</div>
                  <div class="source-meta">
                    <span v-for="f in recap.import_sources.import_files" :key="f.provider">
                      {{ f.provider }}: {{ formatNumber(f.tracks_count) }} треков из {{ f.files_count }} файлов
                    </span>
                  </div>
                </div>
              </div>

              <div v-if="recap.import_sources.top_bots.length" class="neu-source-card">
                <div class="source-icon"><Bot :size="18" /></div>
                <div class="source-info">
                  <div class="source-title">Пересылки из ботов</div>
                  <div class="source-chips">
                    <span v-for="b in recap.import_sources.top_bots" :key="b.name" class="neu-chip">
                      {{ b.name }} · {{ formatNumber(b.count) }}
                    </span>
                  </div>
                </div>
              </div>

              <div v-if="recap.import_sources.url_sources.length" class="neu-source-card">
                <div class="source-icon"><Link :size="18" /></div>
                <div class="source-info">
                  <div class="source-title">Загрузки по ссылкам</div>
                  <div class="source-chips">
                    <span v-for="u in recap.import_sources.url_sources" :key="u.name" class="neu-chip">
                      {{ u.name }} · {{ formatNumber(u.count) }}
                    </span>
                  </div>
                </div>
              </div>

              <div class="neu-source-card">
                <div class="source-icon"><Share2 :size="18" /></div>
                <div class="source-info">
                  <div class="source-title">Внутри плеера</div>
                  <div class="source-chips">
                    <span v-for="ls in formattedLibrarySources" :key="ls.source" class="neu-chip">
                      {{ ls.label }} · {{ formatNumber(ls.count) }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="neu-bento-card">
            <div class="bento-head">
              <div class="slide-kicker">
                <Disc :size="15" />
                <span>Главные жанры</span>
              </div>
            </div>
            <div class="genres-list">
              <div v-for="(genre, idx) in recap.top_genres" :key="genre.name" class="genre-row">
                <div class="genre-top">
                  <span class="genre-name">{{ idx + 1 }}. {{ genre.name }}</span>
                  <span class="genre-count">{{ formatNumber(genre.count) }}</span>
                </div>
                <div class="genre-bar-well">
                  <div class="genre-bar-fill" :style="{ width: getGenreWidth(genre.count) }"></div>
                </div>
              </div>
            </div>
          </div>

          <div class="neu-bento-card">
            <div class="bento-head">
              <div class="slide-kicker">
                <Award :size="15" />
                <span>Лидеры чарта</span>
              </div>
            </div>
            <div class="chart-block">
              <div class="chart-block-title">Топ артистов</div>
              <div class="rank-list">
                <div v-for="(artist, idx) in recap.top_artists" :key="artist.name" class="neu-rank-item">
                  <span class="rank-num">{{ idx + 1 }}</span>
                  <span class="rank-main">{{ artist.name }}</span>
                  <span class="rank-badge">{{ formatNumber(artist.track_count) }}</span>
                </div>
              </div>
            </div>
            <div class="chart-block" v-if="recap.top_tracks.length">
              <div class="chart-block-title">Чаще всего включали</div>
              <div class="rank-list">
                <div v-for="(track, idx) in recap.top_tracks.slice(0, 3)" :key="track.id" class="neu-rank-item">
                  <span class="rank-num">{{ idx + 1 }}</span>
                  <div class="rank-track-text">
                    <span class="rank-main">{{ track.title }}</span>
                    <span class="rank-sub">{{ track.artist }}</span>
                  </div>
                  <span class="rank-badge accent">{{ track.play_count }}</span>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>

    <!-- Mobile / Stories Stage -->
    <div
      v-else
      class="recap-stage"
      @touchstart.passive="onTouchStart"
      @touchend.passive="onTouchEnd"
      @mousedown="onPointerDown"
      @mouseup="onPointerUp"
      @mouseleave="onPointerCancel"
    >
      <!-- Top Story Progress Bars -->
      <div class="story-progress-row" @click.stop>
        <div
          v-for="(slide, idx) in slides"
          :key="slide.id"
          class="story-progress-track"
          @click="goToSlide(idx)"
        >
          <div
            class="story-progress-fill"
            :style="getProgressStyle(idx)"
          ></div>
        </div>
      </div>

      <!-- Top Header Controls -->
      <header class="story-header" @click.stop>
        <div class="story-brand">
          <div class="story-brand-dot"></div>
          <span class="story-brand-title">{{ appTitle }}</span>
          <span class="story-brand-year">{{ year }}</span>
        </div>
        <div class="story-header-actions">
          <button
            v-if="isDesktopViewport"
            class="neu-btn-rubber story-mode-btn"
            @click="viewMode = 'dashboard'"
            title="Открыть дашборд"
          >
            Дашборд
          </button>
          <button
            class="neu-btn-icon story-ctrl-btn"
            @click="togglePause"
            :title="isPaused ? 'Продолжить' : 'Пауза'"
            :aria-label="isPaused ? 'Продолжить' : 'Пауза'"
          >
            <Play v-if="isPaused" :size="16" />
            <Pause v-else :size="16" />
          </button>
          <button
            class="neu-btn-icon story-ctrl-btn"
            @click="shareRecap"
            title="Поделиться"
            aria-label="Поделиться"
          >
            <Share2 :size="16" />
          </button>
          <button
            class="neu-btn-icon story-ctrl-btn"
            @click="closeRecap"
            title="Закрыть"
            aria-label="Закрыть"
          >
            <X :size="18" />
          </button>
        </div>
      </header>

      <!-- Loading State -->
      <div v-if="loading" class="story-body recap-skeleton" aria-busy="true" aria-label="Загрузка итогов года">
        <div class="story-slide">
          <div class="skel-block skel-kicker"></div>
          <div class="skel-block skel-hero"></div>
          <div class="skel-block skel-sub"></div>
          <div class="kpi-grid">
            <div v-for="i in 4" :key="i" class="neu-kpi-card skeleton-kpi-card">
              <div class="skel-block skel-icon"></div>
              <div class="skel-block skel-val"></div>
              <div class="skel-block skel-lbl"></div>
            </div>
          </div>
          <div class="neu-lcd-strip skeleton-lcd">
            <div class="skel-block skel-lcd-item"></div>
            <div class="skel-block skel-lcd-item"></div>
          </div>
        </div>
      </div>

      <!-- Error State -->
      <div v-else-if="error" class="story-state-box" @click.stop>
        <p class="story-state-text">{{ error }}</p>
        <button class="neu-btn-primary" @click="fetchRecap">Повторить</button>
      </div>

      <!-- Slides Content -->
      <main v-else-if="recap" class="story-body" @click="handleStageTap">
        <Transition name="slide-fade" mode="out-in">
          <!-- Slide 1: Overview -->
          <section v-if="currentSlide.id === 'overview'" key="overview" class="story-slide">
            <div class="slide-kicker">
              <Sparkles :size="16" />
              <span>Итоги плеера</span>
            </div>
            <h1 class="slide-hero-title">Наш {{ recap.year }} в цифрах</h1>
            <p class="slide-subtitle">
              За этот год библиотека превратилась в настоящий музыкальный архив.
            </p>

            <div class="kpi-grid">
              <div class="neu-kpi-card accent-card">
                <div class="kpi-icon"><Music :size="20" /></div>
                <div class="kpi-value">{{ formatNumber(recap.overview.total_tracks) }}</div>
                <div class="kpi-label">Треков в базе</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-icon"><Users :size="20" /></div>
                <div class="kpi-value">{{ formatNumber(recap.overview.total_users) }}</div>
                <div class="kpi-label">Слушателей</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-icon"><Clock :size="20" /></div>
                <div class="kpi-value">{{ totalHours }} ч</div>
                <div class="kpi-label">Звучания</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-icon"><HardDrive :size="20" /></div>
                <div class="kpi-value">{{ totalGigabytes }} ГБ</div>
                <div class="kpi-label">Аудио в Telegram</div>
              </div>
            </div>

            <div class="neu-lcd-strip">
              <div class="lcd-stat">
                <Headphones :size="16" />
                <span>{{ formatNumber(recap.overview.total_plays) }} прослушиваний</span>
              </div>
              <div class="lcd-stat">
                <Heart :size="16" />
                <span>{{ formatNumber(recap.overview.total_likes) }} лайков</span>
              </div>
            </div>
          </section>

          <!-- Slide 2: Monthly Rhythm -->
          <section v-else-if="currentSlide.id === 'rhythm'" key="rhythm" class="story-slide">
            <div class="slide-kicker">
              <TrendingUp :size="16" />
              <span>Ритм года</span>
            </div>
            <h2 class="slide-title">Пик загрузок пришёлся на {{ peakMonthName }}</h2>
            <p class="slide-subtitle">
              В этом месяце коллекция пополнилась на {{ formatNumber(recap.records.peak_month.tracks) }} треков.
            </p>

            <div class="neu-chart-well">
              <div class="monthly-bars">
                <div
                  v-for="m in recap.monthly_activity"
                  :key="m.month"
                  class="month-col"
                >
                  <div class="month-bar-track">
                    <div
                      class="month-bar-fill"
                      :class="{ 'is-peak': m.month === recap.records.peak_month.month && m.tracks > 0 }"
                      :style="getMonthBarStyle(m.tracks)"
                    ></div>
                  </div>
                  <span class="month-short">{{ shortMonth(m.label) }}</span>
                </div>
              </div>
            </div>

            <div class="records-row">
              <div class="neu-mini-pill">
                <span class="pill-label">Средний трек</span>
                <span class="pill-value">{{ formatDuration(recap.records.avg_duration_seconds) }}</span>
              </div>
              <div class="neu-mini-pill" v-if="recap.records.longest_track">
                <span class="pill-label">Самый длинный</span>
                <span class="pill-value">{{ formatDuration(recap.records.longest_track.duration) }}</span>
              </div>
            </div>
          </section>

          <!-- Slide 3: Import Sources -->
          <section v-else-if="currentSlide.id === 'sources'" key="sources" class="story-slide">
            <div class="slide-kicker">
              <UploadCloud :size="16" />
              <span>Откуда музыка</span>
            </div>
            <h2 class="slide-title">Все дороги вели в плеер</h2>
            <p class="slide-subtitle">
              Треки приходили из ботов, импортов плейлистов и прямых загрузок.
            </p>

            <div class="sources-stack">
              <div v-if="recap.import_sources.import_files.length" class="neu-source-card highlight">
                <div class="source-icon"><FileSpreadsheet :size="20" /></div>
                <div class="source-info">
                  <div class="source-title">Импорт плейлистов</div>
                  <div class="source-meta">
                    <span v-for="f in recap.import_sources.import_files" :key="f.provider">
                      {{ f.provider }}: {{ formatNumber(f.tracks_count) }} треков из {{ f.files_count }} файлов
                    </span>
                  </div>
                </div>
              </div>

              <div v-if="recap.import_sources.top_bots.length" class="neu-source-card">
                <div class="source-icon"><Bot :size="20" /></div>
                <div class="source-info">
                  <div class="source-title">Пересылки из ботов</div>
                  <div class="source-chips">
                    <span
                      v-for="b in recap.import_sources.top_bots"
                      :key="b.name"
                      class="neu-chip"
                    >
                      {{ b.name }} · {{ formatNumber(b.count) }}
                    </span>
                  </div>
                </div>
              </div>

              <div v-if="recap.import_sources.url_sources.length" class="neu-source-card">
                <div class="source-icon"><Link :size="20" /></div>
                <div class="source-info">
                  <div class="source-title">Загрузки по ссылкам</div>
                  <div class="source-chips">
                    <span
                      v-for="u in recap.import_sources.url_sources"
                      :key="u.name"
                      class="neu-chip"
                    >
                      {{ u.name }} · {{ formatNumber(u.count) }}
                    </span>
                  </div>
                </div>
              </div>

              <div class="neu-source-card">
                <div class="source-icon"><Share2 :size="20" /></div>
                <div class="source-info">
                  <div class="source-title">Внутри плеера</div>
                  <div class="source-chips">
                    <span
                      v-for="ls in formattedLibrarySources"
                      :key="ls.source"
                      class="neu-chip"
                    >
                      {{ ls.label }} · {{ formatNumber(ls.count) }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <!-- Slide 4: Genres & Catalog -->
          <section v-else-if="currentSlide.id === 'genres'" key="genres" class="story-slide">
            <div class="slide-kicker">
              <Disc :size="16" />
              <span>Звучание года</span>
            </div>
            <h2 class="slide-title">Главные жанры коллекции</h2>
            <p class="slide-subtitle">
              Альбомов собрано: {{ formatNumber(recap.overview.total_albums) }}, плейлистов: {{ formatNumber(recap.overview.total_playlists) }}.
            </p>

            <div class="genres-list">
              <div
                v-for="(genre, idx) in recap.top_genres"
                :key="genre.name"
                class="genre-row"
              >
                <div class="genre-top">
                  <span class="genre-name">{{ idx + 1 }}. {{ genre.name }}</span>
                  <span class="genre-count">{{ formatNumber(genre.count) }}</span>
                </div>
                <div class="genre-bar-well">
                  <div
                    class="genre-bar-fill"
                    :style="{ width: getGenreWidth(genre.count) }"
                  ></div>
                </div>
              </div>
            </div>

            <div class="records-row">
              <div class="neu-mini-pill">
                <span class="pill-label">Теги</span>
                <span class="pill-value">{{ formatNumber(recap.overview.total_tags) }}</span>
              </div>
              <div class="neu-mini-pill">
                <span class="pill-label">Тексты песен</span>
                <span class="pill-value">{{ formatNumber(recap.overview.total_lyrics) }}</span>
              </div>
            </div>
          </section>

          <!-- Slide 5: Top Artists & Tracks -->
          <section v-else-if="currentSlide.id === 'charts'" key="charts" class="story-slide">
            <div class="slide-kicker">
              <Award :size="16" />
              <span>Лидеры чарта</span>
            </div>
            <h2 class="slide-title">Артисты и хиты года</h2>

            <div class="chart-block">
              <div class="chart-block-title">Топ артистов по числу треков</div>
              <div class="rank-list">
                <div
                  v-for="(artist, idx) in recap.top_artists"
                  :key="artist.name"
                  class="neu-rank-item"
                >
                  <span class="rank-num">{{ idx + 1 }}</span>
                  <span class="rank-main">{{ artist.name }}</span>
                  <span class="rank-badge">{{ formatNumber(artist.track_count) }}</span>
                </div>
              </div>
            </div>

            <div class="chart-block" v-if="recap.top_tracks.length">
              <div class="chart-block-title">Чаще всего включали</div>
              <div class="rank-list">
                <div
                  v-for="(track, idx) in recap.top_tracks.slice(0, 3)"
                  :key="track.id"
                  class="neu-rank-item"
                >
                  <span class="rank-num">{{ idx + 1 }}</span>
                  <div class="rank-track-text">
                    <span class="rank-main">{{ track.title }}</span>
                    <span class="rank-sub">{{ track.artist }}</span>
                  </div>
                  <span class="rank-badge accent">{{ track.play_count }}</span>
                </div>
              </div>
            </div>
          </section>

          <!-- Slide 6: Personal Contribution -->
          <section v-else-if="currentSlide.id === 'personal'" key="personal" class="story-slide">
            <div class="slide-kicker">
              <Headphones :size="16" />
              <span>Твой вклад</span>
            </div>
            <h2 class="slide-title">Личная статистика</h2>
            <p class="slide-subtitle" v-if="joinedFormatted">
              С нами с {{ joinedFormatted }}
            </p>

            <div class="kpi-grid">
              <div class="neu-kpi-card accent-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.tracks_count) }}</div>
                <div class="kpi-label">Треков у тебя</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.plays_count) }}</div>
                <div class="kpi-label">Прослушиваний</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.liked_count) }}</div>
                <div class="kpi-label">Лайков</div>
              </div>
              <div class="neu-kpi-card">
                <div class="kpi-value">{{ formatNumber(recap.personal.playlists_count) }}</div>
                <div class="kpi-label">Плейлистов</div>
              </div>
            </div>

            <div class="personal-highlights" v-if="recap.personal.top_artist || recap.personal.top_genre">
              <div class="neu-mini-pill" v-if="recap.personal.top_artist">
                <span class="pill-label">Твой артист</span>
                <span class="pill-value">{{ recap.personal.top_artist }}</span>
              </div>
              <div class="neu-mini-pill" v-if="recap.personal.top_genre">
                <span class="pill-label">Твой жанр</span>
                <span class="pill-value">{{ recap.personal.top_genre }}</span>
              </div>
            </div>
          </section>

          <!-- Slide 7: Share Card -->
          <section v-else-if="currentSlide.id === 'share'" key="share" class="story-slide share-slide">
            <div class="slide-kicker">
              <Sparkles :size="16" />
              <span>Финал</span>
            </div>
            <h2 class="slide-hero-title">Спасибо за {{ recap.year }}</h2>
            <p class="slide-subtitle">
              Поделись итогами {{ appTitle }} с друзьями или в канале.
            </p>

            <div class="neu-summary-card">
              <div class="summary-row">
                <span>Треков собрано</span>
                <strong>{{ formatNumber(recap.overview.total_tracks) }}</strong>
              </div>
              <div class="summary-row">
                <span>Часов музыки</span>
                <strong>{{ totalHours }} ч</strong>
              </div>
              <div class="summary-row">
                <span>Главный жанр</span>
                <strong>{{ recap.top_genres[0]?.name || 'Разное' }}</strong>
              </div>
              <div class="summary-row">
                <span>Главный артист</span>
                <strong>{{ recap.top_artists[0]?.name || 'Разное' }}</strong>
              </div>
              <div class="summary-row" v-if="recap.personal.tracks_count > 0">
                <span>Твой вклад</span>
                <strong>{{ formatNumber(recap.personal.tracks_count) }} треков</strong>
              </div>
            </div>

            <div class="share-actions" @click.stop>
              <button class="neu-btn-primary share-main-btn" @click="shareRecap">
                <Share2 :size="18" />
                <span>Поделиться итогами</span>
              </button>
              <div class="share-secondary-row">
                <button class="neu-btn-rubber share-sec-btn" @click="copySummary">
                  <Check v-if="copied" :size="16" />
                  <Copy v-else :size="16" />
                  <span>{{ copied ? 'Скопировано' : 'Скопировать' }}</span>
                </button>
                <button class="neu-btn-rubber share-sec-btn" @click="goToSlide(0)">
                  <ChevronLeft :size="16" />
                  <span>С начала</span>
                </button>
              </div>
            </div>
          </section>
        </Transition>
      </main>

      <!-- Bottom Navigation -->
      <footer class="story-footer" v-if="recap && !loading" @click.stop>
        <button
          class="neu-btn-icon nav-arrow-btn"
          :disabled="currentIndex === 0"
          @click="prevSlide"
          aria-label="Предыдущий слайд"
        >
          <ChevronLeft :size="18" />
        </button>
        <span class="story-counter">{{ currentIndex + 1 }} / {{ slides.length }}</span>
        <button
          class="neu-btn-icon nav-arrow-btn"
          :disabled="currentIndex === slides.length - 1"
          @click="nextSlide"
          aria-label="Следующий слайд"
        >
          <ChevronRight :size="18" />
        </button>
      </footer>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  X, ChevronLeft, ChevronRight, Share2, Check, Copy,
  Music, Users, Clock, HardDrive, Headphones, Heart,
  Disc, Sparkles, UploadCloud, Bot, Link, FileSpreadsheet,
  TrendingUp, Award, Pause, Play
} from 'lucide-vue-next'
import { recapApi } from '@/api'
import { useUIStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const uiStore = useUIStore()
const authStore = useAuthStore()

const year = 2026
const SLIDE_DURATION_MS = 7500
const TICK_MS = 50
const DESKTOP_BREAKPOINT = 900

const slides = [
  { id: 'overview' },
  { id: 'rhythm' },
  { id: 'sources' },
  { id: 'genres' },
  { id: 'charts' },
  { id: 'personal' },
  { id: 'share' },
]

const loading = ref(true)
const error = ref('')
const recap = ref(null)
const currentIndex = ref(0)
const progress = ref(0)
const isPaused = ref(false)
const copied = ref(false)
const overlayRef = ref(null)
const viewportWidth = ref(typeof window !== 'undefined' ? window.innerWidth : 1200)
const viewMode = ref('dashboard')

let timerId = null
let touchStartX = 0
let touchStartY = 0
let holdTimeout = null
let heldDuringPointer = false

const isDesktopViewport = computed(() => viewportWidth.value >= DESKTOP_BREAKPOINT)
const isDesktopDashboard = computed(() => isDesktopViewport.value && viewMode.value === 'dashboard')
const appTitle = computed(() => authStore.appName || 'TG Player')
const currentSlide = computed(() => slides[currentIndex.value] || slides[0])

const totalHours = computed(() => {
  const sec = recap.value?.overview?.total_duration_seconds || 0
  return Math.round(sec / 3600)
})

const totalGigabytes = computed(() => {
  const bytes = recap.value?.overview?.total_size_bytes || 0
  return (bytes / (1024 ** 3)).toFixed(1)
})

const peakMonthName = computed(() => {
  return recap.value?.records?.peak_month?.label || 'Январь'
})

const maxMonthTracks = computed(() => {
  const arr = recap.value?.monthly_activity || []
  return Math.max(...arr.map(m => m.tracks), 1)
})

const maxGenreCount = computed(() => {
  const arr = recap.value?.top_genres || []
  return Math.max(...arr.map(g => g.count), 1)
})

const formattedLibrarySources = computed(() => {
  const map = {
    uploaded: 'Загружено напрямую',
    shared: 'Поделились друзья',
    added: 'Из общего поиска',
  }
  return (recap.value?.import_sources?.library_sources || []).map(item => ({
    ...item,
    label: map[item.source] || item.source,
  }))
})

const joinedFormatted = computed(() => {
  const raw = recap.value?.personal?.joined_at
  if (!raw) return ''
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' })
})

function formatNumber(val) {
  return new Intl.NumberFormat('ru-RU').format(val || 0)
}

function formatCompact(val) {
  if (!val) return ''
  if (val >= 1000) return `${(val / 1000).toFixed(1)}k`
  return String(val)
}

function formatDuration(seconds) {
  const s = Math.max(0, Math.round(seconds || 0))
  const m = Math.floor(s / 60)
  const rem = s % 60
  return `${m}:${String(rem).padStart(2, '0')}`
}

function shortMonth(label) {
  return (label || '').slice(0, 3)
}

function getMonthBarStyle(count) {
  if (!count) return { transform: 'scaleY(0.06)' }
  const ratio = Math.max(0.1, count / maxMonthTracks.value)
  return { transform: `scaleY(${ratio.toFixed(4)})` }
}

function getGenreWidth(count) {
  const pct = Math.max(8, Math.round((count / maxGenreCount.value) * 100))
  return `${pct}%`
}

function getProgressStyle(idx) {
  if (idx < currentIndex.value) return { transform: 'scaleX(1)' }
  if (idx > currentIndex.value) return { transform: 'scaleX(0)' }
  const ratio = Math.min(1, Math.max(0, progress.value / 100))
  return { transform: `scaleX(${ratio.toFixed(4)})` }
}

function startTimer() {
  stopTimer()
  timerId = setInterval(() => {
    if (isDesktopDashboard.value || isPaused.value || loading.value || !recap.value) return
    if (currentIndex.value >= slides.length - 1) {
      progress.value = 100
      return
    }
    progress.value += (TICK_MS / SLIDE_DURATION_MS) * 100
    if (progress.value >= 100) {
      nextSlide()
    }
  }, TICK_MS)
}

function stopTimer() {
  if (timerId) {
    clearInterval(timerId)
    timerId = null
  }
}

function goToSlide(idx) {
  if (idx < 0 || idx >= slides.length) return
  currentIndex.value = idx
  progress.value = 0
}

function nextSlide() {
  if (currentIndex.value < slides.length - 1) {
    currentIndex.value += 1
    progress.value = 0
  }
}

function prevSlide() {
  if (currentIndex.value > 0) {
    currentIndex.value -= 1
    progress.value = 0
  } else {
    progress.value = 0
  }
}

function togglePause() {
  isPaused.value = !isPaused.value
}

function handleStageTap(e) {
  if (heldDuringPointer) {
    heldDuringPointer = false
    return
  }
  const rect = e.currentTarget.getBoundingClientRect()
  const relX = (e.clientX - rect.left) / rect.width
  if (relX < 0.32) {
    prevSlide()
  } else {
    nextSlide()
  }
}

function onPointerDown() {
  heldDuringPointer = false
  holdTimeout = setTimeout(() => {
    heldDuringPointer = true
    isPaused.value = true
  }, 220)
}

function onPointerUp() {
  if (holdTimeout) {
    clearTimeout(holdTimeout)
    holdTimeout = null
  }
  if (heldDuringPointer) {
    isPaused.value = false
  }
}

function onPointerCancel() {
  if (holdTimeout) {
    clearTimeout(holdTimeout)
    holdTimeout = null
  }
  if (heldDuringPointer) {
    isPaused.value = false
    heldDuringPointer = false
  }
}

function onTouchStart(e) {
  const t = e.changedTouches[0]
  touchStartX = t.clientX
  touchStartY = t.clientY
}

function onTouchEnd(e) {
  const t = e.changedTouches[0]
  const dx = t.clientX - touchStartX
  const dy = t.clientY - touchStartY
  if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.2) {
    if (dx < 0) nextSlide()
    else prevSlide()
  }
}

function onResize() {
  viewportWidth.value = window.innerWidth
}

function closeRecap() {
  if (window.history.length > 1) {
    router.back()
  } else {
    router.push('/')
  }
}

function buildShareText() {
  if (!recap.value) return ''
  const ov = recap.value.overview
  const topGenre = recap.value.top_genres?.[0]?.name || 'Разное'
  const topArtist = recap.value.top_artists?.[0]?.name || 'Разное'
  const lines = [
    `${appTitle.value} — Итоги ${recap.value.year}`,
    `Треков в базе: ${formatNumber(ov.total_tracks)}`,
    `Слушателей: ${formatNumber(ov.total_users)}`,
    `Музыки: ${totalHours.value} ч`,
    `Главный жанр: ${topGenre}`,
    `Главный артист: ${topArtist}`,
  ]
  if (recap.value.personal?.tracks_count > 0) {
    lines.push(`Мой вклад: ${formatNumber(recap.value.personal.tracks_count)} треков`)
  }
  return lines.join('\n')
}

async function copySummary() {
  const text = buildShareText()
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    copied.value = true
    uiStore.toast.success('Итоги скопированы в буфер обмена')
    setTimeout(() => { copied.value = false }, 2500)
  } catch {
    uiStore.toast.error('Не удалось скопировать текст')
  }
}

async function shareRecap() {
  const text = buildShareText()
  if (!text) return

  if (navigator.share) {
    try {
      await navigator.share({
        title: `${appTitle.value} — Итоги ${year}`,
        text,
      })
      return
    } catch (e) {
      if (e?.name === 'AbortError') return
    }
  }

  if (window.Telegram?.WebApp?.openTelegramLink) {
    const encoded = encodeURIComponent(text)
    window.Telegram.WebApp.openTelegramLink(`https://t.me/share/url?url=&text=${encoded}`)
    return
  }

  await copySummary()
}

async function fetchRecap() {
  loading.value = true
  error.value = ''
  try {
    const res = await recapApi.getYearlyRecap(year)
    recap.value = res.data
    startTimer()
  } catch (err) {
    error.value = err?.response?.data?.detail || 'Не удалось загрузить итоги года'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  fetchRecap()
  overlayRef.value?.focus()
})

onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  stopTimer()
  if (holdTimeout) clearTimeout(holdTimeout)
})
</script>

<style scoped>
.recap-overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-player);
  background: radial-gradient(circle at 50% 0%, rgba(29, 185, 84, 0.14), transparent 55%), var(--c-bg-0);
  display: flex;
  align-items: center;
  justify-content: center;
  outline: none;
  user-select: none;
  -webkit-user-select: none;
}

.recap-overlay.is-dashboard {
  position: static;
  inset: auto;
  z-index: auto;
  background: transparent;
  display: block;
  width: 100%;
  height: auto;
}

/* ═════════ DESKTOP BENTO DASHBOARD ═════════ */
.recap-desktop-shell {
  width: 100%;
  max-width: 1200px;
  margin: 0 auto;
  padding: 16px 20px 32px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.desktop-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-shrink: 0;
}

.desktop-title-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.desktop-hero-title {
  margin: 0;
  font-size: 26px;
  font-weight: 800;
  color: var(--c-text-1);
  line-height: 1.1;
}

.desktop-header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.desktop-action-btn,
.desktop-share-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 9px 15px;
  border-radius: var(--r-md);
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
}

.desktop-share-btn {
  color: var(--c-accent-text);
}

.desktop-state-box {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
}

.desktop-bento-grid {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.desktop-kpi-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px;
}

.desktop-lcd-strip {
  justify-content: space-around;
  padding: 10px 16px;
}

.desktop-mid-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
  gap: 14px;
}

.desktop-bot-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 14px;
}

.neu-bento-card {
  background: var(--c-bg-1);
  border-radius: var(--r-lg);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  box-shadow: 6px 6px 14px var(--sh-dark), -3px -3px 10px var(--sh-light);
  border: var(--border-neu);
}

.bento-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.bento-meta {
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-2);
}

.desktop-chart-well {
  padding: 14px 12px 10px;
}

.desktop-monthly-bars {
  height: 135px;
  gap: 8px;
}

.month-count {
  font-size: 10px;
  font-weight: 600;
  color: var(--c-text-2);
}

/* ═════════ MOBILE / STORIES STAGE ═════════ */
.recap-stage {
  position: relative;
  width: 100%;
  max-width: 460px;
  height: 100dvh;
  max-height: 860px;
  background: var(--c-bg-1);
  display: flex;
  flex-direction: column;
  padding: calc(env(safe-area-inset-top, 12px) + 12px) 18px calc(env(safe-area-inset-bottom, 12px) + 14px);
  box-shadow: 16px 16px 36px var(--sh-dark), -8px -8px 24px var(--sh-light);
  border: var(--border-neu);
  overflow: hidden;
}

@media (min-width: 540px) {
  .recap-stage {
    height: min(92dvh, 820px);
    border-radius: var(--r-xl);
  }
}

.story-progress-row {
  display: flex;
  gap: 6px;
  margin-bottom: 14px;
  z-index: 2;
}

.story-progress-track {
  flex: 1;
  height: 4px;
  border-radius: var(--r-full);
  background: var(--c-bg-3);
  box-shadow: inset 1px 1px 2px var(--sh-inset-dark), inset -1px -1px 2px var(--sh-inset-light);
  overflow: hidden;
  cursor: pointer;
}

.story-progress-fill {
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, var(--c-accent), var(--c-accent-light));
  box-shadow: 0 0 8px var(--c-accent-glow);
  transform-origin: left;
  transition: transform var(--dur-instant, 80ms) linear;
  will-change: transform;
}

.story-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  z-index: 2;
}

.story-brand {
  display: flex;
  align-items: center;
  gap: 8px;
}

.story-brand-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--c-accent);
  box-shadow: 0 0 10px var(--c-accent-glow);
}

.story-brand-title {
  font-weight: 700;
  font-size: 15px;
  color: var(--c-text-1);
}

.story-brand-year {
  font-size: 12px;
  font-weight: 700;
  color: var(--c-accent);
  padding: 2px 8px;
  border-radius: var(--r-full);
  background: var(--c-bg-2);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), inset -1px -1px 3px var(--sh-inset-light);
}

.story-header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.story-mode-btn {
  padding: 6px 10px;
  border-radius: var(--r-full);
  font-size: 11px;
  font-weight: 600;
  color: var(--c-text-1);
}

.story-ctrl-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-1);
}

.story-state-box {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
}

.story-state-text {
  color: var(--c-text-2);
  font-size: 15px;
  text-align: center;
}

.recap-loader-ring {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: 3px solid var(--c-bg-3);
  border-top-color: var(--c-accent);
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.story-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  overflow-y: auto;
  scrollbar-width: none;
  cursor: pointer;
}

.story-body::-webkit-scrollbar {
  display: none;
}

.story-slide {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.slide-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  align-self: flex-start;
  padding: 6px 12px;
  border-radius: var(--r-full);
  background: var(--c-bg-2);
  color: var(--c-accent);
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 5px var(--sh-light);
  border: var(--border-neu);
}

.slide-hero-title {
  font-size: 30px;
  line-height: 1.15;
  font-weight: 800;
  color: var(--c-text-1);
  margin: 0;
}

.slide-title {
  font-size: 24px;
  line-height: 1.2;
  font-weight: 800;
  color: var(--c-text-1);
  margin: 0;
}

.slide-subtitle {
  font-size: 14px;
  line-height: 1.45;
  color: var(--c-text-2);
  margin: 0;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}

.neu-kpi-card {
  background: var(--c-bg-2);
  border-radius: var(--r-lg);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  box-shadow: 5px 5px 10px var(--sh-dark), -3px -3px 6px var(--sh-light);
  border: var(--border-neu);
}

.neu-kpi-card.accent-card {
  background: linear-gradient(145deg, rgba(29, 185, 84, 0.16), var(--c-bg-2));
  border: var(--border-neu-glow);
}

.kpi-icon {
  color: var(--c-accent);
  display: flex;
}

.kpi-value {
  font-size: 24px;
  font-weight: 800;
  color: var(--c-text-1);
  line-height: 1.1;
}

.kpi-label {
  font-size: 12px;
  color: var(--c-text-2);
}

.neu-lcd-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
  padding: 12px 14px;
  border-radius: var(--r-md);
  background: var(--c-bg-0);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), inset -2px -2px 4px var(--sh-inset-light);
  border: var(--border-neu-inset);
}

.lcd-stat {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--c-text-1);
  font-size: 13px;
  font-weight: 600;
}

.lcd-stat svg {
  color: var(--c-secondary);
}

.neu-chart-well {
  padding: 16px 12px 12px;
  border-radius: var(--r-lg);
  background: var(--c-bg-2);
  box-shadow: inset 4px 4px 8px var(--sh-inset-dark), inset -3px -3px 6px var(--sh-inset-light);
  border: var(--border-neu-inset);
}

.monthly-bars {
  display: grid;
  grid-template-columns: repeat(12, 1fr);
  gap: 6px;
  align-items: end;
  height: 140px;
}

.month-col {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.month-bar-track {
  flex: 1;
  width: 100%;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.month-bar-fill {
  width: 100%;
  height: 100%;
  max-width: 16px;
  border-radius: var(--r-xs) var(--r-xs) 2px 2px;
  background: linear-gradient(180deg, var(--c-secondary), rgba(0, 188, 212, 0.35));
  transform-origin: bottom;
  transition: transform var(--dur-slow, 320ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  will-change: transform;
}

.month-bar-fill.is-peak {
  background: linear-gradient(180deg, var(--c-accent-light), var(--c-accent-dark));
  box-shadow: 0 0 12px var(--c-accent-glow);
}

.month-short {
  font-size: 10px;
  color: var(--c-text-3);
  text-transform: uppercase;
}

.records-row,
.personal-highlights {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}

.neu-mini-pill {
  padding: 10px 12px;
  border-radius: var(--r-md);
  background: var(--c-bg-2);
  box-shadow: 4px 4px 8px var(--sh-dark), -2px -2px 5px var(--sh-light);
  border: var(--border-neu);
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.pill-label {
  font-size: 11px;
  color: var(--c-text-3);
}

.pill-value {
  font-size: 14px;
  font-weight: 700;
  color: var(--c-text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sources-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.neu-source-card {
  display: flex;
  gap: 12px;
  padding: 12px;
  border-radius: var(--r-md);
  background: var(--c-bg-2);
  box-shadow: 4px 4px 8px var(--sh-dark), -2px -2px 5px var(--sh-light);
  border: var(--border-neu);
}

.neu-source-card.highlight {
  border: var(--border-neu-glow);
}

.source-icon {
  width: 38px;
  height: 38px;
  border-radius: var(--r-sm);
  background: var(--c-bg-3);
  color: var(--c-accent);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), inset -1px -1px 3px var(--sh-inset-light);
}

.source-info {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.source-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--c-text-1);
}

.source-meta {
  font-size: 12px;
  color: var(--c-text-2);
}

.source-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.neu-chip {
  font-size: 11px;
  font-weight: 600;
  color: var(--c-text-1);
  background: var(--c-bg-3);
  padding: 4px 9px;
  border-radius: var(--r-full);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), inset -1px -1px 2px var(--sh-inset-light);
}

.genres-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.genre-row {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.genre-top {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
}

.genre-count {
  color: var(--c-text-2);
}

.genre-bar-well {
  height: 10px;
  border-radius: var(--r-full);
  background: var(--c-bg-2);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), inset -1px -1px 3px var(--sh-inset-light);
  overflow: hidden;
}

.genre-bar-fill {
  height: 100%;
  border-radius: var(--r-full);
  background: linear-gradient(90deg, var(--c-accent-dark), var(--c-accent-light));
  box-shadow: 0 0 8px var(--c-accent-glow);
}

.chart-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chart-block-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--c-text-3);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.rank-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.neu-rank-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border-radius: var(--r-md);
  background: var(--c-bg-2);
  box-shadow: 4px 4px 8px var(--sh-dark), -2px -2px 5px var(--sh-light);
  border: var(--border-neu);
}

.rank-num {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--c-bg-3);
  color: var(--c-accent);
  font-size: 12px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.rank-track-text {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}

.rank-main {
  flex: 1;
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rank-sub {
  font-size: 11px;
  color: var(--c-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rank-badge {
  font-size: 12px;
  font-weight: 700;
  color: var(--c-text-2);
  padding: 3px 8px;
  border-radius: var(--r-full);
  background: var(--c-bg-3);
}

.rank-badge.accent {
  color: var(--c-accent);
}

.neu-summary-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px;
  border-radius: var(--r-lg);
  background: var(--c-bg-2);
  box-shadow: 6px 6px 12px var(--sh-dark), -3px -3px 8px var(--sh-light);
  border: var(--border-neu-glow);
}

.summary-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 14px;
  color: var(--c-text-2);
}

.summary-row strong {
  color: var(--c-text-1);
}

.share-actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 4px;
}

.share-main-btn {
  width: 100%;
  padding: 14px;
  border-radius: var(--r-lg);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  font-weight: 700;
  font-size: 15px;
}

.share-secondary-row {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}

.share-sec-btn {
  padding: 11px 12px;
  border-radius: var(--r-md);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
}

.story-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 12px;
  z-index: 2;
}

.nav-arrow-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-1);
}

.nav-arrow-btn:disabled {
  opacity: 0.35;
  cursor: default;
}

.story-counter {
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-3);
}

.slide-fade-enter-active,
.slide-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.slide-fade-enter-from {
  opacity: 0;
  transform: translateX(12px);
}

.slide-fade-leave-to {
  opacity: 0;
  transform: translateX(-12px);
}

/* Bento KPI Skeleton */
.recap-skeleton {
  pointer-events: none;
}

.skeleton-kpi-card {
  background: var(--c-bg-2);
}

.skel-block {
  border-radius: var(--r-sm, 8px);
  background: linear-gradient(
    90deg,
    rgba(255, 255, 255, 0.04) 25%,
    rgba(255, 255, 255, 0.09) 50%,
    rgba(255, 255, 255, 0.04) 75%
  );
  background-size: 200% 100%;
  animation: recap-shimmer 1.6s ease-in-out infinite;
}

.skel-icon {
  width: 22px;
  height: 22px;
  border-radius: 6px;
}

.skel-val {
  height: 26px;
  width: 62%;
  margin-top: 2px;
}

.skel-lbl {
  height: 12px;
  width: 78%;
}

.skeleton-lcd {
  min-height: 40px;
}

.skel-lcd-item {
  height: 16px;
  width: 120px;
}

.skeleton-bento {
  background: var(--c-bg-2);
}

.skel-head {
  height: 22px;
  width: 45%;
}

.skel-chart {
  height: 155px;
  width: 100%;
  border-radius: var(--r-md, 12px);
}

.skel-pill {
  height: 52px;
  width: 100%;
  border-radius: var(--r-md, 12px);
}

.skel-kicker {
  height: 26px;
  width: 124px;
  border-radius: var(--r-full, 9999px);
}

.skel-hero {
  height: 36px;
  width: 82%;
}

.skel-sub {
  height: 16px;
  width: 68%;
}

@keyframes recap-shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

@media (prefers-reduced-motion: reduce) {
  .story-progress-fill,
  .month-bar-fill,
  .slide-fade-enter-active,
  .slide-fade-leave-active {
    transition: none;
  }

  .recap-loader-ring,
  .skel-block {
    animation: none;
  }
}
</style>
