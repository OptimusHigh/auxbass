/**
 * Smooth Size Directive (v-smooth-size)
 *
 * Smoothly animates button/pill width changes whenever its inner content
 * (text, spinner, badge, icon) changes size during Vue re-renders.
 * Also applies a subtle content reveal transition without layout shift.
 */

const prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches

const DURATION_MS = 240
const EASING = 'cubic-bezier(0.22, 1, 0.36, 1)'

export const smoothSize = {
  mounted(el) {
    el._smoothSig = (el.textContent || '').trim()
  },

  beforeUpdate(el) {
    if (prefersReducedMotion()) return
    const rect = el.getBoundingClientRect()
    if (rect.width > 0) {
      el._prevWidth = rect.width
    }
    el._prevSig = (el.textContent || '').trim()
  },

  updated(el) {
    if (prefersReducedMotion()) return
    const prevWidth = el._prevWidth
    if (!prevWidth || prevWidth <= 0) return

    if (el._smoothCleanup) {
      clearTimeout(el._smoothCleanup)
      el._smoothCleanup = null
    }

    const curSig = (el.textContent || '').trim()
    const contentChanged = el._prevSig !== undefined && curSig !== el._prevSig

    // Measure natural target width with transition temporarily disabled
    el.style.transition = 'none'
    el.style.width = 'auto'
    const targetWidth = el.getBoundingClientRect().width

    if (!targetWidth || Math.abs(targetWidth - prevWidth) <= 0.5) {
      el.style.transition = ''
      el.style.width = ''
      if (contentChanged) {
        el.classList.remove('smooth-size-content-fade')
        void el.offsetWidth
        el.classList.add('smooth-size-content-fade')
      }
      return
    }

    // Lock starting width and overflow, force reflow, then animate to targetWidth
    el.style.width = `${prevWidth}px`
    el.style.overflow = 'hidden'
    void el.offsetWidth

    // Read base CSS transition (now that inline 'none' is cleared)
    el.style.transition = ''
    const baseTransition = window.getComputedStyle(el).transition
    const widthRule = `width ${DURATION_MS}ms ${EASING}`
    el.style.transition =
      baseTransition && baseTransition !== 'all 0s ease 0s'
        ? `${baseTransition}, ${widthRule}`
        : widthRule

    if (contentChanged) {
      el.classList.remove('smooth-size-content-fade')
      void el.offsetWidth
      el.classList.add('smooth-size-content-fade')
    }

    el.style.width = `${targetWidth}px`

    el._smoothCleanup = setTimeout(() => {
      el.style.width = ''
      el.style.overflow = ''
      el.style.transition = ''
      el.classList.remove('smooth-size-content-fade')
      el._smoothCleanup = null
    }, DURATION_MS + 30)
  },

  unmounted(el) {
    if (el._smoothCleanup) {
      clearTimeout(el._smoothCleanup)
      el._smoothCleanup = null
    }
  },
}

export default smoothSize
