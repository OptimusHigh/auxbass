import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useUIStore = defineStore('ui', () => {
  // Library tab state: 'overview', 'tracks', 'albums', 'artists', or 'playlists'
  const libraryTab = ref(localStorage.getItem('library_active_tab') || 'overview')

  const setLibraryTab = (tab) => {
    libraryTab.value = tab
    localStorage.setItem('library_active_tab', tab)
  }

  // Toast notifications
  const toasts = ref([])
  let toastId = 0

  const showToast = (options) => {
    // Support both object and string arguments
    const toast = typeof options === 'string' 
      ? { title: options, type: 'info' }
      : options
    
    const id = ++toastId
    const newToast = {
      id,
      type: toast.type || 'info',
      title: toast.title,
      message: toast.message,
      duration: toast.duration || 4000,
    }
    
    toasts.value.push(newToast)
    
    if (newToast.duration > 0) {
      setTimeout(() => {
        removeToast(id)
      }, newToast.duration)
    }
    
    return id
  }

  const removeToast = (id) => {
    const index = toasts.value.findIndex(t => t.id === id)
    if (index !== -1) {
      toasts.value.splice(index, 1)
    }
  }

  // Shorthand methods
  const toast = {
    success: (title, message) => showToast({ type: 'success', title, message }),
    error: (title, message) => showToast({ type: 'error', title, message }),
    warning: (title, message) => showToast({ type: 'warning', title, message }),
    info: (title, message) => showToast({ type: 'info', title, message }),
  }

  // Persistent sidebar keys
  const SIDEBAR_COLLAPSED_KEY = 'tg_player_sidebar_collapsed'
  const NOW_PLAYING_VISIBLE_KEY = 'tg_player_now_playing_visible'

  const loadSavedBoolean = (key) => {
    try {
      const val = localStorage.getItem(key)
      if (val === 'true') return true
      if (val === 'false') return false
      return null
    } catch {
      return null
    }
  }

  const savedSidebarPref = loadSavedBoolean(SIDEBAR_COLLAPSED_KEY)
  const savedNowPlayingPref = loadSavedBoolean(NOW_PLAYING_VISIBLE_KEY)

  const getViewportWidth = () => {
    if (typeof window === 'undefined') return 1280
    return document.documentElement?.clientWidth || window.innerWidth || 1280
  }

  const isNarrowScreen = () => getViewportWidth() < 1200

  // Safe initial width for responsive defaults
  const initialWidth = getViewportWidth()
  const isNarrowInitial = initialWidth < 1200

  let initialSidebarCollapsed = savedSidebarPref !== null
    ? savedSidebarPref === true
    : initialWidth < 1000

  let initialNowPlayingVisible = savedNowPlayingPref !== null
    ? savedNowPlayingPref === true
    : initialWidth >= 1200

  let initialAutoCollapsed = false
  let initialRightAutoHidden = false

  // If initial viewport is narrow and user preferences would cause both sidebars to be open simultaneously,
  // enforce mutual exclusion on initial load:
  if (isNarrowInitial && !initialSidebarCollapsed && initialNowPlayingVisible) {
    if (savedNowPlayingPref === true && savedSidebarPref !== false) {
      initialSidebarCollapsed = true
      initialAutoCollapsed = true
    } else {
      initialNowPlayingVisible = false
      initialRightAutoHidden = true
    }
  }

  // Sidebar collapse state
  const isSidebarCollapsed = ref(initialSidebarCollapsed)
  const isAutoCollapsed = ref(initialAutoCollapsed)
  const userCollapsedPreference = ref(savedSidebarPref) // null = auto, true/false = explicit user choice
  const lastActiveSidebar = ref(
    savedNowPlayingPref === true && isNarrowInitial ? 'right' : 'left'
  )

  const setSidebarCollapsed = (collapsed, manual = false) => {
    isSidebarCollapsed.value = collapsed
    if (manual) {
      userCollapsedPreference.value = collapsed
      isAutoCollapsed.value = false
      try {
        localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(collapsed))
      } catch (_) {}

      if (!collapsed) {
        lastActiveSidebar.value = 'left'
      }

      // Narrow screen mutual exclusion / swapping:
      // If Left sidebar is expanded on narrow screen, Right sidebar cannot coexist and must yield
      if (!collapsed && isNarrowScreen()) {
        if (isNowPlayingSidebarVisible.value) {
          isNowPlayingSidebarVisible.value = false
          isRightAutoHidden.value = true
        }
      } else if (collapsed && isNarrowScreen()) {
        // If Left sidebar collapsed back to rail, and Right sidebar was auto-hidden, restore it
        if (isRightAutoHidden.value && userNowPlayingPreference.value === true) {
          isNowPlayingSidebarVisible.value = true
          isRightAutoHidden.value = false
        }
      }
    }
  }

  const toggleSidebarCollapse = () => {
    setSidebarCollapsed(!isSidebarCollapsed.value, true)
  }

  // Right NowPlayingSidebar visibility state
  const isNowPlayingSidebarVisible = ref(initialNowPlayingVisible)
  const isRightAutoHidden = ref(initialRightAutoHidden)
  const userNowPlayingPreference = ref(savedNowPlayingPref) // null = auto, boolean = explicit user choice

  const openNowPlayingSidebar = (manual = false) => {
    setNowPlayingSidebar(true, manual)
  }

  const closeNowPlayingSidebar = (manual = false) => {
    setNowPlayingSidebar(false, manual)
  }

  const toggleNowPlayingSidebar = () => {
    const next = !isNowPlayingSidebarVisible.value
    setNowPlayingSidebar(next, true)
  }

  const setNowPlayingSidebar = (visible, manual = false) => {
    isNowPlayingSidebarVisible.value = visible
    if (manual) {
      userNowPlayingPreference.value = visible
      isRightAutoHidden.value = false
      try {
        localStorage.setItem(NOW_PLAYING_VISIBLE_KEY, String(visible))
      } catch (_) {}

      if (visible) {
        lastActiveSidebar.value = 'right'
      }

      // Narrow screen mutual exclusion / swapping:
      // If Right sidebar is opened on narrow screen, Left sidebar cannot stay full and must yield to rail
      if (visible && isNarrowScreen()) {
        if (!isSidebarCollapsed.value) {
          isSidebarCollapsed.value = true
          isAutoCollapsed.value = true
        }
      } else if (!visible && isNarrowScreen()) {
        // If Right sidebar closed, and Left sidebar was auto-collapsed, restore full left sidebar
        if (isAutoCollapsed.value && userCollapsedPreference.value !== true) {
          isSidebarCollapsed.value = false
          isAutoCollapsed.value = false
        }
      }
    }
  }

  // Settings view active section: 'import' or 'settings'
  const settingsSection = ref('import')

  const setSettingsSection = (section) => {
    if (settingsSection.value !== section) {
      settingsSection.value = section
    }
  }

  // Pinned sidebar playlists (array of playlist IDs)
  const PINNED_PLAYLISTS_KEY = 'tg_player_pinned_playlists'
  const loadPinnedPlaylists = () => {
    try {
      const saved = localStorage.getItem(PINNED_PLAYLISTS_KEY)
      return saved ? JSON.parse(saved) : []
    } catch {
      return []
    }
  }
  const pinnedPlaylistIds = ref(loadPinnedPlaylists())

  const savePinnedPlaylists = () => {
    try {
      localStorage.setItem(PINNED_PLAYLISTS_KEY, JSON.stringify(pinnedPlaylistIds.value))
    } catch (_) {}
  }

  const isPlaylistPinned = (playlistId) => {
    if (!playlistId) return false
    return pinnedPlaylistIds.value.includes(Number(playlistId))
  }

  const pinPlaylist = (playlistId) => {
    const numId = Number(playlistId)
    if (!numId) return
    if (!pinnedPlaylistIds.value.includes(numId)) {
      pinnedPlaylistIds.value = [numId, ...pinnedPlaylistIds.value]
      savePinnedPlaylists()
    }
  }

  const unpinPlaylist = (playlistId) => {
    const numId = Number(playlistId)
    if (!numId) return
    pinnedPlaylistIds.value = pinnedPlaylistIds.value.filter(id => id !== numId)
    savePinnedPlaylists()
  }

  const togglePinPlaylist = (playlistId) => {
    const numId = Number(playlistId)
    if (!numId) return false
    if (isPlaylistPinned(numId)) {
      unpinPlaylist(numId)
      return false
    } else {
      pinPlaylist(numId)
      return true
    }
  }

  // Pinned Communities (max 5 slots in left sidebar)
  const PINNED_COMMUNITIES_KEY = 'tg_player_pinned_communities'
  const loadPinnedCommunities = () => {
    try {
      const saved = localStorage.getItem(PINNED_COMMUNITIES_KEY)
      return saved ? JSON.parse(saved) : []
    } catch {
      return []
    }
  }
  const pinnedCommunityIds = ref(loadPinnedCommunities())

  const savePinnedCommunities = () => {
    try {
      localStorage.setItem(PINNED_COMMUNITIES_KEY, JSON.stringify(pinnedCommunityIds.value))
    } catch (_) {}
  }

  const isCommunityPinned = (communityId) => {
    if (!communityId) return false
    return pinnedCommunityIds.value.includes(Number(communityId))
  }

  const pinCommunity = (communityId) => {
    const numId = Number(communityId)
    if (!numId) return
    if (!pinnedCommunityIds.value.includes(numId)) {
      pinnedCommunityIds.value = [numId, ...pinnedCommunityIds.value].slice(0, 5)
      savePinnedCommunities()
    }
  }

  const unpinCommunity = (communityId) => {
    const numId = Number(communityId)
    if (!numId) return
    pinnedCommunityIds.value = pinnedCommunityIds.value.filter(id => id !== numId)
    savePinnedCommunities()
  }

  const togglePinCommunity = (communityId) => {
    const numId = Number(communityId)
    if (!numId) return false
    if (isCommunityPinned(numId)) {
      unpinCommunity(numId)
      return false
    } else {
      pinCommunity(numId)
      return true
    }
  }

  return {
    libraryTab,
    setLibraryTab,
    // Settings view active section
    settingsSection,
    setSettingsSection,
    // Pinned Playlists
    pinnedPlaylistIds,
    isPlaylistPinned,
    pinPlaylist,
    unpinPlaylist,
    togglePinPlaylist,
    // Pinned Communities
    pinnedCommunityIds,
    isCommunityPinned,
    pinCommunity,
    unpinCommunity,
    togglePinCommunity,
    // Left Sidebar state
    isSidebarCollapsed,
    isAutoCollapsed,
    userCollapsedPreference,
    setSidebarCollapsed,
    toggleSidebarCollapse,
    // Right NowPlaying Sidebar state
    isNowPlayingSidebarVisible,
    isRightAutoHidden,
    userNowPlayingPreference,
    openNowPlayingSidebar,
    closeNowPlayingSidebar,
    toggleNowPlayingSidebar,
    setNowPlayingSidebar,
    lastActiveSidebar,
    isNarrowScreen,
    // Toast
    toasts,
    showToast,
    removeToast,
    toast
  }
})

