<template>
  <div class="login-view">
    <div class="login-ambient" aria-hidden="true"></div>

    <div class="login-shell">
      <!-- Brand Hero + Product Overview (Left on Desktop, Split on Mobile) -->
      <header class="hero-header">
        <div class="brand-row">
          <div class="logo-icon-wrap neu-well">
            <Music :size="30" class="logo-music" />
          </div>
          <div class="brand-meta">
            <div class="brand-badge neu-well">
              <span class="led-dot"></span>
              <span>Hi-Fi Telegram Streaming</span>
            </div>
            <h1>{{ appName }}</h1>
          </div>
        </div>

        <p class="hero-tagline">
          Персональный музыкальный плеер без рекламы. Ищите треки, импортируйте плейлисты и слушайте офлайн — ваша медиатека хранится в Telegram.
        </p>

        <!-- Redirect context banner when opened via shared link -->
        <div v-if="redirectHint" class="redirect-banner neu-well">
          <Sparkles :size="16" class="redirect-icon" />
          <span>{{ redirectHint }}</span>
        </div>
      </header>

      <!-- Auth Card (Right on Desktop, Primary on Mobile) -->
      <section class="auth-card neu-surface" aria-label="Авторизация">
        <div v-if="!showCodeInput" class="auth-info">
          <div class="card-head">
            <h2>Вход через Telegram</h2>
            <p class="card-sub">
              Без регистрации и паролей — библиотека привязывается к вашему Telegram-аккаунту.
            </p>
          </div>

          <!-- Visual 3-step instructions -->
          <ol class="steps-list neu-well">
            <li class="step-item">
              <span class="step-num">1</span>
              <div class="step-body">
                <strong>Откройте нашего бота в Telegram</strong>
                <span>Кнопка ниже сразу откроет диалог</span>
              </div>
            </li>
            <li class="step-item">
              <span class="step-num">2</span>
              <div class="step-body">
                <strong>Нажмите «Старт» или отправьте <code>/code</code></strong>
                <span>Бот мгновенно пришлёт одноразовый 8-значный код</span>
              </div>
            </li>
            <li class="step-item">
              <span class="step-num">3</span>
              <div class="step-body">
                <strong>Введите код здесь</strong>
                <span>Сессия сохранится в браузере, повторный ввод не потребуется</span>
              </div>
            </li>
          </ol>

          <!-- Bot button -->
          <div v-if="configLoading" class="bot-link neu-btn-rubber loading-link">
            <Loader2 :size="18" class="spin-icon" />
            <span>Подключаем бота...</span>
          </div>
          <a
            v-else-if="botUsername && botLink !== '#'"
            :href="botLink"
            target="_blank"
            rel="noopener noreferrer"
            class="bot-link neu-btn-primary"
          >
            <Send :size="18" />
            <span>Открыть бота @{{ botUsername }}</span>
            <ExternalLink :size="15" class="ext-icon" />
          </a>
          <div v-else class="bot-unavailable neu-well">
            <AlertCircle :size="16" />
            <span>Бот временно недоступен. Если у вас уже есть код, введите его ниже.</span>
          </div>

          <button
            type="button"
            class="secondary-action-btn neu-btn-secondary"
            @click="openCodeEntry"
          >
            <KeyRound :size="17" />
            <span>У меня есть код</span>
          </button>

          <!-- Telegram Mini App alternative -->
          <a
            v-if="miniAppLink !== '#'"
            :href="miniAppLink"
            target="_blank"
            rel="noopener noreferrer"
            class="miniapp-hint"
          >
            <Smartphone :size="14" />
            <span>На телефоне? Открыть в Telegram без кода</span>
          </a>

          <!-- Dev Login -->
          <div v-if="isDev" class="dev-section">
            <div class="dev-divider">
              <span>Режим разработки</span>
            </div>
            <button type="button" class="dev-btn neu-btn-rubber" :disabled="loading" @click="handleDevLogin">
              <Zap :size="18" class="dev-icon" />
              <span>{{ loading ? 'Вход...' : 'Быстрый вход (Dev Mode)' }}</span>
            </button>
            <div class="dev-hint">Вход как тестовый пользователь без Telegram</div>
          </div>
        </div>

        <!-- Code Input View -->
        <div v-else class="code-input-section">
          <div class="card-head">
            <h2>Введите код из бота</h2>
            <p class="card-sub">
              Отправьте боту <code v-if="botUsername">@{{ botUsername }}</code> команду <code>/code</code> и введите 8 цифр:
            </p>
          </div>

          <div class="code-inputs">
            <template v-for="(_, i) in 8" :key="i">
              <span v-if="i === 4" class="code-divider">—</span>
              <input
                ref="codeInputs"
                type="text"
                maxlength="8"
                pattern="[0-9]*"
                inputmode="numeric"
                autocomplete="one-time-code"
                :aria-label="`Цифра кода ${i + 1}`"
                class="code-digit neu-input"
                :value="codeDigits[i]"
                @input="onCodeInput($event, i)"
                @keydown="onCodeKeydown($event, i)"
                @paste="onPaste"
              />
            </template>
          </div>

          <div class="code-meta-row">
            <button
              type="button"
              class="paste-btn"
              @click="pasteFromClipboard"
              :disabled="loading"
            >
              <ClipboardPaste :size="14" />
              <span>Вставить из буфера</span>
            </button>
            <span class="code-ttl">Действует 5 минут</span>
          </div>

          <p v-if="error" class="error" role="alert">
            <AlertCircle :size="15" />
            <span>{{ error }}</span>
          </p>

          <button
            type="button"
            class="submit-code-btn neu-btn-primary"
            @click="verifyCode"
            :disabled="loading || code.length !== 8"
          >
            <Loader2 v-if="loading" :size="18" class="spin-icon" />
            <span>{{ loading ? 'Проверка...' : 'Войти в плеер' }}</span>
          </button>

          <div class="code-footer-actions">
            <button type="button" class="text-btn" @click="goBackToSteps">
              <ArrowLeft :size="15" />
              <span>Назад к инструкции</span>
            </button>
            <a
              v-if="botUsername && botLink !== '#'"
              :href="botLink"
              target="_blank"
              rel="noopener noreferrer"
              class="text-btn accent"
            >
              <span>Получить новый код</span>
              <ExternalLink :size="14" />
            </a>
          </div>

          <div v-if="isDev" class="dev-section dev-section-sub">
            <button type="button" class="dev-btn neu-btn-rubber" :disabled="loading" @click="handleDevLogin">
              <Zap :size="16" class="dev-icon" />
              <span>Быстрый вход (Dev Mode)</span>
            </button>
          </div>
        </div>
      </section>

      <!-- Features & FAQ (Left below hero on Desktop, below Auth Card on Mobile) -->
      <aside class="product-details" aria-label="Возможности и вопросы">
        <div class="features-grid">
          <div class="feature-item neu-surface">
            <div class="feature-icon-wrap neu-well">
              <Search :size="18" class="feature-icon cyan" />
            </div>
            <div>
              <h3>Поиск и импорт</h3>
              <p>YouTube, SoundCloud, Spotify, VK и пересылка любых аудиофайлов боту.</p>
            </div>
          </div>

          <div class="feature-item neu-surface">
            <div class="feature-icon-wrap neu-well">
              <Headphones :size="18" class="feature-icon green" />
            </div>
            <div>
              <h3>Без рекламы и офлайн</h3>
              <p>Фоновое воспроизведение, эквалайзер, тексты песен и авто-кэш без интернета.</p>
            </div>
          </div>

          <div class="feature-item neu-surface">
            <div class="feature-icon-wrap neu-well">
              <Cloud :size="18" class="feature-icon purple" />
            </div>
            <div>
              <h3>Безлимит в Telegram</h3>
              <p>Ваша коллекция хранится в вашем приватном Telegram-канале и не пропадёт.</p>
            </div>
          </div>

          <div class="feature-item neu-surface">
            <div class="feature-icon-wrap neu-well">
              <Users :size="18" class="feature-icon amber" />
            </div>
            <div>
              <h3>Друзья и плейлисты</h3>
              <p>Делитесь треками и подборками, слушайте библиотеки друзей на ПК и телефоне.</p>
            </div>
          </div>
        </div>

        <!-- Compact FAQ Accordion -->
        <div class="faq-block neu-surface">
          <div class="faq-title">
            <HelpCircle :size="16" class="faq-title-icon" />
            <span>Частые вопросы новичков</span>
          </div>

          <div
            v-for="(item, idx) in faqItems"
            :key="item.id"
            class="faq-item"
            :class="{ open: openFaqIndex === idx }"
          >
            <button
              type="button"
              class="faq-trigger"
              :aria-expanded="openFaqIndex === idx"
              @click="toggleFaq(idx)"
            >
              <span>{{ item.q }}</span>
              <ChevronDown :size="16" class="faq-chevron" />
            </button>
            <div v-if="openFaqIndex === idx" class="faq-answer">
              {{ item.a }}
            </div>
          </div>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { authApi } from '@/api/client'
import {
  Music,
  Zap,
  Send,
  ExternalLink,
  KeyRound,
  Smartphone,
  Search,
  Headphones,
  Cloud,
  Users,
  HelpCircle,
  ChevronDown,
  ClipboardPaste,
  ArrowLeft,
  AlertCircle,
  Loader2,
  Sparkles,
} from 'lucide-vue-next'

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()

const isDev = computed(() => import.meta.env.DEV)

const showCodeInput = ref(false)
const codeInputs = ref([])
const codeDigits = ref(['', '', '', '', '', '', '', ''])
const loading = ref(false)
const configLoading = ref(true)
const error = ref('')
const appName = ref('AuxBass')
const botUsername = ref('')
const openFaqIndex = ref(null)

const faqItems = [
  {
    id: 'why-tg',
    q: 'Зачем для входа нужен Telegram и безопасно ли это?',
    a: 'Telegram заменяет логин и пароль: вы получаете одноразовый 8-значный код от официального бота проекта. Бот не имеет доступа к вашим личным перепискам и контактам.',
  },
  {
    id: 'setup-needed',
    q: 'Нужно ли что-то сложно настраивать после входа?',
    a: 'Нет. Сразу после входа можно искать музыку, слушать общие подборки и открывать ссылки друзей. Приватный Telegram-канал понадобится только если захотите сохранять собственную библиотеку треков.',
  },
  {
    id: 'how-add',
    q: 'Откуда здесь берётся музыка?',
    a: 'Вы можете искать треки во встроенном поиске, вставлять ссылки с YouTube, SoundCloud, Spotify и VK, либо просто отправлять аудиофайлы боту прямо в Telegram.',
  },
]

const toggleFaq = (idx) => {
  openFaqIndex.value = openFaqIndex.value === idx ? null : idx
}

const isCleanBotUsername = (username) => {
  if (!username) return false
  const lower = String(username).trim().toLowerCase()
  return !lower.includes('your_bot') && !lower.includes('enter_') && lower !== 'tg_player_bot'
}

const botLink = computed(() => {
  if (!isCleanBotUsername(botUsername.value)) return '#'
  const clean = botUsername.value.trim().replace(/^@/, '')
  return `https://t.me/${clean}?start=login`
})

const miniAppLink = computed(() => {
  if (!isCleanBotUsername(botUsername.value)) return '#'
  const clean = botUsername.value.trim().replace(/^@/, '')
  return `https://t.me/${clean}?startapp=open_player`
})

const redirectHint = computed(() => {
  const target = String(route.query.redirect || '')
  if (!target || target === '/') return ''
  if (target.startsWith('/playlist/')) return 'Войдите через Telegram, чтобы открыть и послушать этот плейлист.'
  if (target.startsWith('/album/')) return 'Войдите через Telegram, чтобы открыть этот альбом.'
  if (target.startsWith('/artist/')) return 'Войдите через Telegram, чтобы открыть страницу исполнителя.'
  if (target.startsWith('/user/')) return 'Войдите через Telegram, чтобы посмотреть медиатеку пользователя.'
  if (target.startsWith('/search')) return 'Войдите через Telegram, чтобы перейти к поиску музыки.'
  return 'Войдите через Telegram — после авторизации откроется выбранный раздел.'
})

const code = computed(() => codeDigits.value.join(''))

const openCodeEntry = async () => {
  error.value = ''
  showCodeInput.value = true
  await nextTick()
  codeInputs.value[0]?.focus()
}

const goBackToSteps = () => {
  error.value = ''
  showCodeInput.value = false
}

const fillDigits = async (rawDigits) => {
  const cleaned = String(rawDigits || '').replace(/\D/g, '').slice(0, 8)
  if (!cleaned) return false
  for (let i = 0; i < 8; i++) {
    codeDigits.value[i] = cleaned[i] || ''
    if (codeInputs.value[i]) {
      codeInputs.value[i].value = cleaned[i] || ''
    }
  }
  await nextTick()
  if (cleaned.length === 8) {
    verifyCode()
  } else {
    codeInputs.value[Math.min(cleaned.length, 7)]?.focus()
  }
  return true
}

const onCodeInput = async (event, index) => {
  const raw = event.target.value || ''
  const digitsOnly = raw.replace(/\D/g, '')

  // Handle mobile autofill or multi-char paste directly into an input
  if (digitsOnly.length > 1) {
    await fillDigits(digitsOnly)
    return
  }

  if (!digitsOnly) {
    codeDigits.value[index] = ''
    event.target.value = ''
    return
  }

  codeDigits.value[index] = digitsOnly
  event.target.value = digitsOnly

  if (index < 7) {
    await nextTick()
    codeInputs.value[index + 1]?.focus()
  }

  if (code.value.length === 8) {
    verifyCode()
  }
}

const onCodeKeydown = (event, index) => {
  if (event.key === 'Backspace') {
    if (!codeDigits.value[index] && index > 0) {
      codeDigits.value[index - 1] = ''
      codeInputs.value[index - 1]?.focus()
    } else {
      codeDigits.value[index] = ''
    }
  } else if (event.key === 'ArrowLeft' && index > 0) {
    event.preventDefault()
    codeInputs.value[index - 1]?.focus()
  } else if (event.key === 'ArrowRight' && index < 7) {
    event.preventDefault()
    codeInputs.value[index + 1]?.focus()
  }
}

const onPaste = async (event) => {
  event.preventDefault()
  const pastedData = event.clipboardData?.getData('text') || ''
  await fillDigits(pastedData)
}

const pasteFromClipboard = async () => {
  error.value = ''
  if (!navigator?.clipboard?.readText) {
    error.value = 'Нажмите на первую ячейку и вставьте код вручную (Ctrl+V / Долгое нажатие)'
    return
  }
  try {
    const text = await navigator.clipboard.readText()
    const digits = text.replace(/\D/g, '')
    if (digits.length < 8) {
      error.value = 'В буфере обмена не найден 8-значный код'
      return
    }
    await fillDigits(digits)
  } catch {
    error.value = 'Браузер ограничил доступ к буферу — вставьте код в первую ячейку вручную'
  }
}

const verifyCode = async () => {
  if (code.value.length !== 8 || loading.value) return

  loading.value = true
  error.value = ''

  try {
    await authStore.loginWithCode(code.value)
    const redirect = route.query.redirect || '/'
    window.location.href = redirect
  } catch (err) {
    const serverDetail = err.response?.data?.detail
    if (typeof serverDetail === 'string') {
      error.value = serverDetail
    } else {
      error.value = 'Неверный или истёкший код'
    }
    codeDigits.value = ['', '', '', '', '', '', '', '']
    codeInputs.value.forEach((input) => {
      if (input) input.value = ''
    })
    await nextTick()
    codeInputs.value[0]?.focus()
  } finally {
    loading.value = false
  }
}

const handleDevLogin = async () => {
  loading.value = true
  error.value = ''
  try {
    await authStore.devLogin()
    const redirect = route.query.redirect || '/'
    window.location.href = redirect
  } catch {
    error.value = 'Ошибка тестового входа'
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  if (authStore.isAuthenticated) {
    router.push('/')
    return
  }

  if (isDev.value && (route.query.dev === '1' || route.query.dev === 'true')) {
    handleDevLogin()
    return
  }

  try {
    const response = await authApi.getConfig()
    const rawName = response.data?.app_name
    if (rawName && typeof rawName === 'string' && rawName.trim()) {
      appName.value = rawName.trim()
    }
    const rawBot = response.data?.bot_username
    if (isCleanBotUsername(rawBot)) {
      botUsername.value = rawBot.trim().replace(/^@/, '')
    }
  } catch (err) {
    console.error('Failed to load config:', err)
  } finally {
    configLoading.value = false
  }

  if (authStore.isAuthenticated) {
    router.push('/')
    return
  }

  const urlCode = route.query.code
  if (urlCode && /^\d{6,8}$/.test(String(urlCode))) {
    showCodeInput.value = true
    await fillDigits(String(urlCode))
  }
})
</script>

<style scoped>
.login-view {
  position: relative;
  min-height: 100dvh;
  width: 100%;
  overflow-y: auto;
  overflow-x: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px 16px 40px;
  background: var(--c-bg-0);
}

.login-ambient {
  position: fixed;
  inset: 0;
  pointer-events: none;
  background:
    radial-gradient(circle at 18% 18%, rgba(34, 197, 94, 0.1) 0%, transparent 45%),
    radial-gradient(circle at 82% 78%, rgba(0, 230, 118, 0.06) 0%, transparent 45%);
  z-index: 0;
}

.login-shell {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 440px;
  display: grid;
  grid-template-columns: 1fr;
  gap: 20px;
}

@media (min-width: 900px) {
  .login-view {
    padding: 36px 28px;
  }

  .login-shell {
    max-width: 960px;
    grid-template-columns: minmax(0, 1.08fr) minmax(0, 0.92fr);
    grid-template-areas:
      'hero auth'
      'details auth';
    align-items: start;
    column-gap: 28px;
    row-gap: 20px;
  }

  .hero-header {
    grid-area: hero;
  }

  .auth-card {
    grid-area: auth;
  }

  .product-details {
    grid-area: details;
  }
}

/* ── Hero ── */
.hero-header {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.brand-row {
  display: flex;
  align-items: center;
  gap: 14px;
}

.logo-icon-wrap {
  width: 58px;
  height: 58px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent);
  flex-shrink: 0;
}

.logo-music {
  filter: drop-shadow(0 0 10px var(--c-accent-glow));
}

.brand-meta {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.brand-badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  width: fit-content;
  padding: 4px 10px;
  border-radius: var(--r-full);
  font-size: 11px;
  font-weight: 600;
  color: var(--c-text-2);
  letter-spacing: 0.3px;
}

.led-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--c-accent);
  box-shadow: 0 0 8px var(--c-accent);
}

h1 {
  font-size: 28px;
  font-weight: 800;
  color: var(--c-text-1);
  margin: 0;
  letter-spacing: -0.5px;
  line-height: 1.1;
}

.hero-tagline {
  color: var(--c-text-2);
  font-size: 14px;
  line-height: 1.5;
  margin: 0;
}

.redirect-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: var(--r-md);
  color: var(--c-text-1);
  font-size: 13px;
  line-height: 1.4;
  border-color: rgba(29, 185, 84, 0.28);
}

.redirect-icon {
  color: var(--c-accent);
  flex-shrink: 0;
}

/* ── Auth Card ── */
.auth-card {
  padding: 24px 20px;
  border-radius: var(--r-xl);
}

.card-head {
  text-align: left;
  margin-bottom: 16px;
}

.card-head h2 {
  font-size: 19px;
  font-weight: 700;
  color: var(--c-text-1);
  margin: 0 0 6px 0;
}

.card-sub {
  font-size: 13px;
  color: var(--c-text-2);
  line-height: 1.45;
  margin: 0;
}

.card-sub code,
.steps-list code {
  background: var(--c-bg-2);
  padding: 2px 6px;
  border-radius: 6px;
  color: var(--c-accent);
  font-family: var(--font-mono);
  font-size: 12px;
  border: 1px solid rgba(255, 255, 255, 0.05);
}

.steps-list {
  list-style: none;
  margin: 0 0 18px 0;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  text-align: left;
}

.step-item {
  display: flex;
  align-items: flex-start;
  gap: 11px;
}

.step-num {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--c-bg-2);
  color: var(--c-accent);
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-top: 1px;
  box-shadow: 2px 2px 5px var(--sh-dark), -1px -1px 3px var(--sh-light);
}

.step-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.step-body strong {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
}

.step-body span {
  font-size: 12px;
  color: var(--c-text-2);
  line-height: 1.35;
}

.bot-link {
  width: 100%;
  text-decoration: none;
  margin-bottom: 12px;
  padding: 13px 18px;
  font-size: 14px;
}

.bot-link .ext-icon {
  opacity: 0.75;
}

.loading-link {
  gap: 8px;
  color: var(--c-text-2);
  cursor: default;
}

.bot-unavailable {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  margin-bottom: 12px;
  font-size: 12px;
  color: var(--c-text-2);
  text-align: left;
}

.secondary-action-btn {
  width: 100%;
  padding: 12px 18px;
  font-size: 14px;
}

.miniapp-hint {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  margin-top: 14px;
  font-size: 12px;
  color: var(--c-accent);
  text-decoration: none;
  transition: opacity var(--dur-fast) ease;
}

.miniapp-hint:hover {
  opacity: 0.85;
  text-decoration: underline;
}

/* ── Code Entry ── */
.code-inputs {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 6px;
  margin: 20px 0 12px;
}

.code-divider {
  color: var(--c-text-2);
  font-size: 18px;
  font-weight: 600;
  user-select: none;
  padding: 0 2px;
}

.code-digit {
  width: 36px;
  height: 48px;
  text-align: center;
  font-size: 20px;
  font-weight: 700;
  padding: 0;
  color: var(--c-text-1);
}

@media (max-width: 400px) {
  .code-inputs {
    gap: 4px;
  }

  .code-digit {
    width: 32px;
    height: 44px;
    font-size: 18px;
  }
}

.code-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 16px;
}

.paste-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: transparent;
  border: none;
  padding: 4px 2px;
  color: var(--c-accent);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.paste-btn:hover {
  text-decoration: underline;
}

.code-ttl {
  font-size: 11px;
  color: var(--c-text-3);
}

.error {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: var(--c-error);
  margin: 0 0 14px;
  font-size: 13px;
  text-align: center;
}

.submit-code-btn {
  width: 100%;
  padding: 13px 20px;
  font-size: 14px;
}

.submit-code-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.code-footer-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 12px;
}

.text-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 8px 4px;
  background: transparent;
  border: none;
  color: var(--c-text-2);
  font-size: 13px;
  cursor: pointer;
  text-decoration: none;
  transition: color var(--dur-fast) ease;
}

.text-btn:hover {
  color: var(--c-text-1);
}

.text-btn.accent {
  color: var(--c-accent);
}

/* ── Dev Section ── */
.dev-section {
  margin-top: 22px;
}

.dev-section-sub {
  margin-top: 16px;
}

.dev-divider {
  display: flex;
  align-items: center;
  text-align: center;
  color: var(--c-text-3);
  font-size: 11px;
  margin-bottom: 12px;
}

.dev-divider::before,
.dev-divider::after {
  content: '';
  flex: 1;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.dev-divider span {
  padding: 0 10px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.dev-btn {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px 18px;
  color: var(--c-accent-light);
  font-weight: 600;
  font-size: 13px;
  cursor: pointer;
  border: 1px solid rgba(34, 197, 94, 0.28);
  background: var(--c-bg-2);
}

.dev-btn:hover {
  border-color: rgba(34, 197, 94, 0.5);
  box-shadow: 0 0 14px var(--c-accent-glow);
}

.dev-icon {
  color: var(--c-accent-light);
  filter: drop-shadow(0 0 6px var(--c-accent-glow));
}

.dev-hint {
  font-size: 11px;
  color: var(--c-text-3);
  margin-top: 8px;
  text-align: center;
}

/* ── Product Details (Features + FAQ) ── */
.product-details {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.features-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
}

@media (min-width: 520px) {
  .features-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

.feature-item {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 13px;
  border-radius: var(--r-md);
}

.feature-icon-wrap {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.feature-icon.cyan { color: var(--c-accent-light); }
.feature-icon.green { color: var(--c-accent); }
.feature-icon.purple { color: var(--c-accent-light); }
.feature-icon.amber { color: var(--c-warning); }

.feature-item h3 {
  font-size: 13px;
  font-weight: 700;
  color: var(--c-text-1);
  margin: 0 0 3px 0;
}

.feature-item p {
  font-size: 12px;
  color: var(--c-text-2);
  line-height: 1.4;
  margin: 0;
}

/* ── FAQ ── */
.faq-block {
  padding: 14px 16px;
  border-radius: var(--r-lg);
}

.faq-title {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
  font-weight: 700;
  color: var(--c-text-1);
  margin-bottom: 8px;
}

.faq-title-icon {
  color: var(--c-accent);
}

.faq-item {
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}

.faq-item:first-of-type {
  border-top: none;
}

.faq-trigger {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 0;
  background: transparent;
  border: none;
  color: var(--c-text-1);
  font-size: 13px;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
}

.faq-chevron {
  color: var(--c-text-2);
  flex-shrink: 0;
  transition: transform var(--dur-fast) ease;
}

.faq-item.open .faq-chevron {
  transform: rotate(180deg);
  color: var(--c-accent);
}

.faq-answer {
  padding: 0 0 10px 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--c-text-2);
}

.spin-icon {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
