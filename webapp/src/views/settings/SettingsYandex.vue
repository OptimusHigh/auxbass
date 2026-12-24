<template>
  <section id="yandex" class="settings-section">
    <div class="section-header">
      <h2>
        <span class="ym-logo-badge">YM</span>
        <span>Яндекс Музыка</span>
      </h2>
      <span class="status-pill ym-status" :class="{ connected: ymAccount?.connected }">
        <Check v-if="ymAccount?.connected" :size="12" />
        {{ loadingYmAccount && !ymAccount ? 'Проверка...' : (ymAccount?.connected ? 'Подключён' : 'Не привязан') }}
      </span>
    </div>

    <div class="settings-card ym-card">
      <div v-if="loadingYmAccount && !ymAccount" class="service-loading-box">
        <div class="spinner small"></div>
        <span>Проверка аккаунта...</span>
      </div>

      <!-- Connected State -->
      <template v-else-if="ymAccount?.connected">
        <div class="service-profile-header">
          <img
            v-if="ymAccount.avatar_url"
            :src="getCoverUrl(ymAccount.avatar_url, CoverSize.SMALL)"
            alt="Yandex avatar"
            class="service-avatar ym-avatar"
            referrerpolicy="no-referrer"
          />
          <div v-else class="service-avatar-placeholder ym-placeholder">
            <Music :size="22" />
          </div>
          <div class="service-user-details">
            <span class="service-user-title">{{ ymAccount.display_name || ymAccount.username || 'Яндекс Аккаунт' }}</span>
            <a
              v-if="ymAccount.profile_url || ymAccount.username"
              :href="ymAccount.profile_url || `https://music.yandex.ru/users/${ymAccount.username}`"
              target="_blank"
              rel="noopener noreferrer"
              class="service-user-link ym-link"
            >
              <span>{{ ymAccount.username ? `@${ymAccount.username}` : 'music.yandex.ru' }}</span>
              <ExternalLink :size="12" />
            </a>
          </div>
          <div class="ym-stats-badges-box">
            <div class="ym-likes-badge" title="Количество лайков в Яндекс Музыке">
              <Heart :size="12" class="ym-badge-heart" />
              <span class="ym-likes-num">{{ ymAccount.likes_count || 0 }}</span>
              <span class="ym-likes-label">лайков</span>
            </div>
          </div>
        </div>

        <div class="service-actions-grid ym-actions-grid">
          <button class="action-btn ym-primary-btn" @click="goToYandexLikes">
            <Heart :size="15" />
            <span>Лайки</span>
          </button>
          <button class="action-btn ym-secondary-btn" @click="goToYandexPlaylists">
            <Folder :size="15" />
            <span>Плейлисты</span>
          </button>
          <button class="action-btn danger-ghost ym-unlink-btn" :disabled="isDisconnectingYm" @click="handleDisconnectYm">
            <Unlink :size="15" />
            <span>Отвязать</span>
          </button>
        </div>

        <!-- Yandex Privacy Settings -->
        <div class="service-privacy-box">
          <div class="service-privacy-header">
            <Lock :size="13" />
            <span>Приватность в профиле</span>
          </div>

          <div class="setting-row mini-setting-row">
            <div class="setting-info">
              <span class="setting-name">Показывать Яндекс Музыку в профиле</span>
              <span class="setting-desc">Отображать бейдж аккаунта и раздел Яндекс Музыки</span>
            </div>
            <label class="toggle">
              <input
                type="checkbox"
                :checked="ymAccount.show_on_profile !== false"
                @change="handleUpdateYmPrivacy('show_on_profile', $event.target.checked)"
              />
              <span class="toggle-slider"></span>
            </label>
          </div>

          <div class="setting-row mini-setting-row" v-if="ymAccount.show_on_profile !== false">
            <div class="setting-info">
              <span class="setting-name">Показывать плейлисты</span>
              <span class="setting-desc">Другие пользователи смогут видеть ваши плейлисты Яндекс Музыки</span>
            </div>
            <label class="toggle">
              <input
                type="checkbox"
                :checked="ymAccount.show_playlists !== false"
                @change="handleUpdateYmPrivacy('show_playlists', $event.target.checked)"
              />
              <span class="toggle-slider"></span>
            </label>
          </div>

          <div class="setting-row mini-setting-row" v-if="ymAccount.show_on_profile !== false">
            <div class="setting-info">
              <span class="setting-name">Показывать любимые треки</span>
              <span class="setting-desc">Ваши лайки Яндекс Музыки будут доступны в профиле</span>
            </div>
            <label class="toggle">
              <input
                type="checkbox"
                :checked="ymAccount.show_tracks !== false"
                @change="handleUpdateYmPrivacy('show_tracks', $event.target.checked)"
              />
              <span class="toggle-slider"></span>
            </label>
          </div>
        </div>
      </template>

      <!-- Not Connected State -->
      <template v-else>
        <p class="service-desc">
          Привяжите аккаунт Яндекс Музыки, чтобы просматривать «Мне нравится» и плейлисты и переносить треки в медиатеку Telegram.
        </p>

        <!-- Device Flow Active Box -->
        <div v-if="authSession" class="ym-device-box">
          <div class="ym-device-header">
            <div class="ym-device-status">
              <div class="spinner small ym-spinner"></div>
              <span>Ожидание подтверждения входа...</span>
            </div>
            <button type="button" class="ym-cancel-btn" @click="cancelDeviceAuth" title="Отменить авторизацию">
              <X :size="14" />
              <span>Отмена</span>
            </button>
          </div>

          <p class="ym-device-instruction">
            Откройте страницу Яндекса и введите код подтверждения:
          </p>

          <div class="ym-code-well">
            <span class="ym-user-code">{{ authSession.user_code }}</span>
            <button
              type="button"
              class="ym-copy-btn"
              @click="copyUserCode"
              :title="codeCopied ? 'Скопировано' : 'Скопировать код'"
            >
              <Check v-if="codeCopied" :size="15" />
              <Copy v-else :size="15" />
              <span>{{ codeCopied ? 'Скопировано' : 'Копировать' }}</span>
            </button>
          </div>

          <a
            :href="authSession.verification_url || 'https://ya.ru/device'"
            target="_blank"
            rel="noopener noreferrer"
            class="action-btn ym-primary-btn ym-verify-link"
          >
            <span>Открыть {{ displayVerificationHost }}</span>
            <ExternalLink :size="14" />
          </a>
        </div>

        <!-- Primary Auth Trigger -->
        <div v-else class="ym-auth-start-wrap">
          <button
            type="button"
            class="action-btn ym-primary-btn ym-start-btn"
            :disabled="isStartingAuth || isConnectingToken"
            @click="handleStartDeviceAuth"
          >
            <div v-if="isStartingAuth" class="spinner small dark-spinner"></div>
            <LogIn v-else :size="16" />
            <span>Войти через Яндекс (по коду)</span>
          </button>
        </div>

        <!-- Secondary Manual OAuth Token Foldout -->
        <div class="token-foldout">
          <button type="button" class="token-foldout-toggle" @click="showTokenField = !showTokenField">
            <Key :size="13" />
            <span>{{ showTokenField ? 'Скрыть ввод токена' : 'Вставить OAuth-токен вручную (альтернатива)' }}</span>
            <ChevronDown :size="13" :class="{ rotated: showTokenField }" />
          </button>
          <div v-if="showTokenField" class="token-foldout-body">
            <div class="service-input-row">
              <input
                v-model="ymTokenInput"
                type="password"
                placeholder="y0_AgAAAA... (OAuth Token Яндекс Музыки)"
                class="service-text-input token-input"
                :disabled="isConnectingToken"
                @keydown.enter="handleConnectToken"
              />
              <button
                type="button"
                class="action-btn ym-secondary-btn connect-submit-btn"
                :disabled="!ymTokenInput.trim() || isConnectingToken"
                @click="handleConnectToken"
              >
                <div v-if="isConnectingToken" class="spinner small"></div>
                <template v-else>Подключить</template>
              </button>
            </div>
            <span class="token-hint">Используйте OAuth-токен Яндекс Музыки, если не хотите входить по одноразовому коду.</span>
          </div>
        </div>

        <div v-if="ymConnectError" class="service-error-box">
          <AlertCircle :size="16" />
          <span>{{ ymConnectError }}</span>
        </div>
      </template>
    </div>
  </section>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  Check,
  Heart,
  Music,
  Folder,
  Unlink,
  Lock,
  ExternalLink,
  Key,
  ChevronDown,
  AlertCircle,
  Copy,
  LogIn,
  X,
} from 'lucide-vue-next'
import { ingestionApi } from '@/api/client'
import { useExternalAccountsStore } from '@/stores/externalAccounts'
import { useUIStore } from '@/stores/ui'
import { getCoverUrl, CoverSize } from '@/utils'

const router = useRouter()
const externalAccountsStore = useExternalAccountsStore()
const uiStore = useUIStore()

const ymAccount = computed(() => externalAccountsStore.ymAccount)
const loadingYmAccount = computed(() => externalAccountsStore.loadingYm)

const isStartingAuth = ref(false)
const authSession = ref(null)
const codeCopied = ref(false)
const isConnectingToken = ref(false)
const isDisconnectingYm = ref(false)
const ymTokenInput = ref('')
const showTokenField = ref(false)
const ymConnectError = ref('')

let pollTimer = null
let copyResetTimer = null

const displayVerificationHost = computed(() => {
  const url = authSession.value?.verification_url || 'https://ya.ru/device'
  return url.replace(/^https?:\/\//i, '').replace(/\/$/, '')
})

const stopPolling = () => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

const cancelDeviceAuth = () => {
  stopPolling()
  authSession.value = null
  codeCopied.value = false
}

const fetchYmAccount = async (force = false) => {
  try {
    await externalAccountsStore.fetchYandex(force)
  } catch (e) {
    console.error('Failed to fetch Yandex account:', e)
  }
}

const copyUserCode = async () => {
  const code = authSession.value?.user_code
  if (!code) return
  try {
    await navigator.clipboard.writeText(code)
    codeCopied.value = true
    uiStore.toast?.success('Скопировано', 'Код подтверждения скопирован в буфер обмена')
    if (copyResetTimer) clearTimeout(copyResetTimer)
    copyResetTimer = setTimeout(() => {
      codeCopied.value = false
    }, 2500)
  } catch (e) {
    console.error('Failed to copy code:', e)
    uiStore.toast?.error('Ошибка', 'Не удалось скопировать код')
  }
}

const startPolling = (deviceCode, expiresInSec = 300) => {
  stopPolling()
  const expiresAt = Date.now() + (expiresInSec || 300) * 1000
  let inFlight = false

  pollTimer = setInterval(async () => {
    if (inFlight) return
    if (Date.now() > expiresAt) {
      cancelDeviceAuth()
      ymConnectError.value = 'Время действия кода истекло. Попробуйте запросить новый код.'
      return
    }

    inFlight = true
    try {
      const res = await ingestionApi.pollYandexAuth(deviceCode)
      const data = res.data || {}

      if (data.status === 'authorized' || data.connected || data.account?.connected) {
        stopPolling()
        authSession.value = null
        if (data.account) {
          externalAccountsStore.setYandexAccount(data.account)
        } else if (data.connected) {
          externalAccountsStore.setYandexAccount(data)
        } else {
          await externalAccountsStore.fetchYandex(true)
        }
        ymConnectError.value = ''
        uiStore.toast?.success('Яндекс Музыка подключена', 'Аккаунт успешно привязан')
      } else if (data.status === 'expired' || data.status === 'denied' || data.status === 'error') {
        cancelDeviceAuth()
        ymConnectError.value = data.detail || data.error || data.message || 'Код подтверждения истёк или был отклонён.'
      }
    } catch (e) {
      const statusCode = e.response?.status
      const detail = e.response?.data?.detail || ''
      if (statusCode === 400 || statusCode === 401 || statusCode === 403 || statusCode === 410) {
        cancelDeviceAuth()
        ymConnectError.value = detail || 'Срок действия кода истёк. Запросите новый код.'
      }
    } finally {
      inFlight = false
    }
  }, 3000)
}

const handleStartDeviceAuth = async () => {
  if (isStartingAuth.value) return
  isStartingAuth.value = true
  ymConnectError.value = ''
  try {
    const res = await ingestionApi.startYandexAuth()
    const data = res.data || {}
    if (!data.device_code || !data.user_code) {
      throw new Error('Сервер не вернул код авторизации')
    }
    authSession.value = data
    codeCopied.value = false
    startPolling(data.device_code, data.expires_in)
  } catch (e) {
    console.error('Failed to start Yandex auth:', e)
    ymConnectError.value = e.response?.data?.detail || e.message || 'Не удалось начать авторизацию через Яндекс'
  } finally {
    isStartingAuth.value = false
  }
}

const handleConnectToken = async () => {
  const cleanToken = ymTokenInput.value.trim()
  if (!cleanToken || isConnectingToken.value) return
  isConnectingToken.value = true
  ymConnectError.value = ''
  try {
    cancelDeviceAuth()
    await externalAccountsStore.connectYandex({
      auth_token: cleanToken,
      token: cleanToken,
      username_or_url: 'oauth',
    })
    ymTokenInput.value = ''
    showTokenField.value = false
    uiStore.toast?.success('Яндекс Музыка подключена', 'Аккаунт успешно привязан')
  } catch (e) {
    console.error('Failed to connect Yandex via token:', e)
    ymConnectError.value = e.response?.data?.detail || 'Не удалось привязать аккаунт по токену'
  } finally {
    isConnectingToken.value = false
  }
}

const handleDisconnectYm = async () => {
  if (!confirm('Отвязать аккаунт Яндекс Музыки?')) return
  isDisconnectingYm.value = true
  try {
    await externalAccountsStore.disconnectYandex()
    uiStore.toast?.info('Отвязано', 'Аккаунт Яндекс Музыки отвязан')
  } catch (e) {
    console.error('Failed to disconnect Yandex:', e)
    uiStore.toast?.error('Ошибка', 'Не удалось отвязать аккаунт Яндекс Музыки')
  } finally {
    isDisconnectingYm.value = false
  }
}

const handleUpdateYmPrivacy = async (field, value) => {
  try {
    await externalAccountsStore.updatePrivacy('yandex', { [field]: value })
    uiStore.toast?.success('Настройки сохранены', 'Приватность Яндекс Музыки обновлена')
  } catch (err) {
    console.error('Failed to update Yandex privacy:', err)
    uiStore.toast?.error('Ошибка', 'Не удалось обновить настройки приватности')
  }
}

const goToYandexLikes = () => {
  router.push({ path: '/search', query: { tab: 'yandex', mode: 'likes' } })
}

const goToYandexPlaylists = () => {
  router.push({ path: '/search', query: { tab: 'yandex', mode: 'playlists' } })
}

onMounted(() => {
  fetchYmAccount()
})

onUnmounted(() => {
  stopPolling()
  if (copyResetTimer) {
    clearTimeout(copyResetTimer)
    copyResetTimer = null
  }
})
</script>

<style scoped>
.settings-section {
  margin-bottom: var(--sp-5);
  width: 100%;
  transition: all 0.3s ease;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  margin-bottom: 8px;
  padding: 0 2px;
}

.section-header h2 {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-3);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin: 0;
  line-height: 1.4;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 600;
  padding: 3px 8px;
  border-radius: var(--r-full);
  background: rgba(255, 255, 255, 0.05);
  color: var(--c-text-3);
  border: 1px solid rgba(255, 255, 255, 0.04);
  line-height: 1.2;
  flex-shrink: 0;
}

.status-pill.ym-status.connected {
  background: rgba(255, 204, 0, 0.14);
  color: #ffdb4d;
  border-color: rgba(255, 204, 0, 0.3);
}

.ym-logo-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #ffcc00;
  color: #0d0d0d;
  font-size: 10px;
  font-weight: 800;
  border-radius: 4px;
  padding: 1px 5px;
  line-height: 1.2;
}

.settings-card {
  background: var(--c-bg-2);
  border-radius: var(--r-lg);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.04));
  box-shadow:
    5px 5px 12px var(--sh-dark),
    -2px -2px 6px var(--sh-light);
  padding: 16px;
  width: 100%;
  box-sizing: border-box;
}

.service-loading-box {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--c-text-2);
  font-size: 14px;
  padding: 10px 0;
}

.service-profile-header {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 20px;
}

.service-avatar {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  object-fit: cover;
  border: 2px solid rgba(255, 204, 0, 0.35);
}

.service-avatar-placeholder {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: rgba(255, 204, 0, 0.1);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffcc00;
  border: 2px solid rgba(255, 204, 0, 0.25);
  flex-shrink: 0;
}

.service-user-details {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.service-user-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--c-text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.service-user-link {
  font-size: 13px;
  color: var(--c-text-2);
  text-decoration: none;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 2px;
}

.service-user-link:hover {
  text-decoration: underline;
}

.service-user-link.ym-link:hover {
  color: #ffdb4d;
}

.ym-stats-badges-box {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: flex-end;
}

.ym-likes-badge {
  display: flex;
  align-items: center;
  gap: 6px;
  background: var(--c-bg-1);
  padding: 5px 11px;
  border-radius: var(--r-md);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark),
    inset -1px -1px 2px var(--sh-inset-light);
}

.ym-badge-heart {
  color: #ffcc00;
}

.ym-likes-num {
  font-size: 14px;
  font-weight: 700;
  color: var(--c-text-1);
  font-variant-numeric: tabular-nums;
}

.ym-likes-label {
  font-size: 11px;
  color: var(--c-text-3);
  text-transform: uppercase;
}

.service-actions-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 10px;
  margin-bottom: 20px;
}

.action-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px 16px;
  border-radius: var(--r-full, 9999px);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.04));
  text-decoration: none;
  font-family: inherit;
  transition: transform var(--dur-fast, 150ms) var(--ease-out),
    background-color var(--dur-fast, 150ms) var(--ease-out),
    box-shadow var(--dur-fast, 150ms) var(--ease-out);
}

.action-btn:active:not(:disabled) {
  transform: scale(0.96);
}

.action-btn.ym-primary-btn {
  background: linear-gradient(145deg, #ffdb4d 0%, #f5be00 100%);
  color: #0d0d0d;
  border: none;
  box-shadow:
    4px 4px 10px var(--sh-dark),
    -2px -2px 5px var(--sh-light),
    0 0 12px rgba(255, 204, 0, 0.25);
}

.action-btn.ym-primary-btn:hover:not(:disabled) {
  background: linear-gradient(145deg, #ffe26a 0%, #ffcc00 100%);
  transform: translateY(-1px);
  box-shadow:
    5px 5px 12px var(--sh-dark),
    -2px -2px 5px var(--sh-light),
    0 0 16px rgba(255, 204, 0, 0.35);
}

.action-btn.ym-secondary-btn {
  background: var(--c-bg-3);
  color: #ffdb4d;
  border: 1px solid rgba(255, 204, 0, 0.22);
  box-shadow:
    3px 3px 7px var(--sh-dark),
    -2px -2px 4px var(--sh-light);
}

.action-btn.ym-secondary-btn:hover:not(:disabled) {
  background: rgba(255, 204, 0, 0.14);
}

.action-btn.danger-ghost {
  background: var(--c-bg-2);
  color: #ff5c5e;
  border: 1px solid rgba(255, 77, 79, 0.28);
  box-shadow:
    3px 3px 7px var(--sh-dark),
    -2px -2px 4px var(--sh-light);
}

.action-btn.danger-ghost:hover:not(:disabled) {
  background: rgba(255, 77, 79, 0.12);
}

.action-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.ym-auth-start-wrap {
  margin-bottom: 16px;
}

.ym-start-btn {
  width: 100%;
  min-height: 44px;
  font-size: 14px;
  font-weight: 700;
}

.dark-spinner {
  border-color: rgba(0, 0, 0, 0.2);
  border-top-color: #0d0d0d;
}

/* Device Auth Box */
.ym-device-box {
  background: var(--c-bg-1);
  border-radius: var(--r-md);
  border: 1px solid rgba(255, 204, 0, 0.2);
  box-shadow:
    inset 3px 3px 8px var(--sh-inset-dark),
    inset -2px -2px 4px var(--sh-inset-light);
  padding: 16px;
  margin-bottom: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ym-device-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.ym-device-status {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #ffdb4d;
}

.ym-spinner {
  border-top-color: #ffcc00;
}

.ym-cancel-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border-radius: var(--r-full);
  background: var(--c-bg-2);
  border: var(--border-neu);
  color: var(--c-text-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
  box-shadow:
    2px 2px 5px var(--sh-dark),
    -1px -1px 3px var(--sh-light);
}

.ym-cancel-btn:hover {
  color: var(--c-text-1);
  background: var(--c-bg-3);
}

.ym-device-instruction {
  margin: 0;
  font-size: 13px;
  color: var(--c-text-2);
  line-height: 1.4;
}

.ym-code-well {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border-radius: var(--r-md);
  background: var(--c-bg-0);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 3px 3px 7px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
}

.ym-user-code {
  font-family: var(--font-mono);
  font-size: 22px;
  font-weight: 800;
  letter-spacing: 0.16em;
  color: #ffdb4d;
  text-shadow: 0 0 10px rgba(255, 204, 0, 0.25);
  user-select: all;
}

.ym-copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border-radius: var(--r-sm);
  background: var(--c-bg-2);
  border: var(--border-neu);
  color: var(--c-text-1);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
  box-shadow:
    3px 3px 6px var(--sh-dark),
    -1px -1px 3px var(--sh-light);
  transition: transform var(--dur-fast) var(--ease-out), background-color var(--dur-fast) var(--ease-out);
  flex-shrink: 0;
}

.ym-copy-btn:hover {
  background: var(--c-bg-3);
}

.ym-copy-btn:active {
  transform: scale(0.96);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark),
    inset -1px -1px 2px var(--sh-inset-light);
}

.ym-verify-link {
  width: 100%;
  box-sizing: border-box;
  font-weight: 700;
}

/* Privacy Box */
.service-privacy-box {
  background: var(--c-bg-1);
  border-radius: var(--r-md);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 6px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.service-privacy-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-2);
  margin-bottom: 4px;
}

.setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-4);
  padding: 2px 0;
}

.setting-row.mini-setting-row {
  padding: 0;
}

.setting-info {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
  gap: 2px;
}

.setting-name {
  color: var(--c-text-1);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.4;
}

.setting-desc {
  color: var(--c-text-3);
  font-size: 12px;
  line-height: 1.4;
}

.toggle {
  position: relative;
  display: inline-block;
  width: 44px;
  height: 24px;
  flex-shrink: 0;
}

.toggle input {
  opacity: 0;
  width: 0;
  height: 0;
}

.toggle-slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--c-bg-4);
  transition: .3s cubic-bezier(0.4, 0.0, 0.2, 1);
  border-radius: 24px;
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.toggle-slider:before {
  position: absolute;
  content: "";
  height: 18px;
  width: 18px;
  left: 2px;
  bottom: 2px;
  background-color: var(--c-text-2);
  transition: .3s cubic-bezier(0.4, 0.0, 0.2, 1);
  border-radius: 50%;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
}

input:checked + .toggle-slider {
  background-color: var(--c-accent);
  border-color: var(--c-accent);
}

input:checked + .toggle-slider:before {
  transform: translateX(20px);
  background-color: #fff;
}

.service-desc {
  font-size: 14px;
  color: var(--c-text-2);
  margin: 0 0 16px 0;
  line-height: 1.5;
}

.service-input-row {
  display: flex;
  gap: 8px;
}

.service-text-input {
  flex: 1;
  background: var(--c-bg-1);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  border-radius: var(--r-md);
  padding: 10px 14px;
  color: var(--c-text-1);
  font-size: 14px;
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
  transition: all 0.2s;
  min-width: 0;
}

.service-text-input:focus {
  outline: none;
  border-color: rgba(255, 204, 0, 0.5);
  background: var(--c-bg-0);
}

.connect-submit-btn {
  min-width: 120px;
}

.token-foldout {
  background: var(--c-bg-1);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  border-radius: var(--r-md);
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
  overflow: hidden;
  margin-bottom: 12px;
}

.token-foldout-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  background: transparent;
  border: none;
  color: var(--c-text-2);
  font-size: 13px;
  cursor: pointer;
  text-align: left;
  font-family: inherit;
}

.token-foldout-toggle:hover {
  background: rgba(255, 255, 255, 0.02);
  color: var(--c-text-1);
}

.token-foldout-toggle svg.rotated {
  transform: rotate(180deg);
}

.token-foldout-toggle svg:last-child {
  margin-left: auto;
  transition: transform 0.2s;
}

.token-foldout-body {
  padding: 0 14px 14px;
}

.token-hint {
  display: block;
  font-size: 11px;
  color: var(--c-text-3);
  margin-top: 8px;
}

.service-error-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px;
  background: rgba(255, 77, 79, 0.1);
  border: 1px solid rgba(255, 77, 79, 0.25);
  border-radius: var(--r-md);
  color: #ff6b6d;
  font-size: 13px;
}

@media (max-width: 540px) {
  .service-actions-grid {
    grid-template-columns: 1fr 1fr;
  }
  .ym-unlink-btn {
    grid-column: 1 / -1;
  }
}

@media (max-width: 400px) {
  .service-actions-grid {
    grid-template-columns: 1fr;
  }
  .service-input-row {
    flex-direction: column;
  }
  .connect-submit-btn {
    width: 100%;
  }
  .ym-code-well {
    flex-direction: column;
    align-items: stretch;
    text-align: center;
  }
  .ym-copy-btn {
    justify-content: center;
  }
}
</style>
