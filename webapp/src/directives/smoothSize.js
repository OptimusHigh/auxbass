/**
 * Smooth Size Directive (v-smooth-size)
 *
 * Smoothly animates intrinsic-width button/pill size changes ONLY when
 * the element's own content actually changes during Vue re-renders.
 * Skips parent-stretched elements (width: 100%, flex-grow > 0) so they never snap.
 */

const prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches

const DURATION_MS = 240
const EASING = 'cubic-bezier(0.22, 1, 0.36, 1)'

const getContentSig = (el) => {
  const text = (el.textContent || '').replace(/\s+/g, ' ').trim()
  const childCount = el.children?.length || 0
  return `${childCount}:${text}`
}

export const smoothSize = {
  mounted(el) {
    el._smoothSig = getContentSig(el)
  },

  beforeUpdate(el) {
    if (prefersReducedMotion()) return
    el._prevSig = el._smoothSig ?? getContentSig(el)
    // Only record width if not mid-animation (or use current visual width)
    const rect = el.getBoundingClientRect()
    el._prevWidth = rect.width > 0 ? rect.width : 0
  },

  updated(el) {
    if (prefersReducedMotion()) return
    const curSig = getContentSig(el)
    const contentChanged = el._prevSig !== undefined && curSig !== el._prevSig
    el._smoothSig = curSig

    // Fast early exit on unrelated parent re-renders (avoids synchronous reflow!)
    if (!contentChanged) {
      return
    }

    const prevWidth = el._prevWidth
    if (!prevWidth || prevWidth <= 0) {
      return
    }

    // Do not hijack full-width or flex-stretched buttons
    const cs = window.getComputedStyle(el)
    const flexGrow = parseFloat(cs.flexGrow || '0')
    const parentWidth = el.parentElement ? el.parentElement.getBoundingClientRect().width : 0
    if (flexGrow > 0 || (parentWidth > 0 && Math.abs(prevWidth - parentWidth) <= 2 && cs.display === 'flex')) {
      el.classList.remove('smooth-size-content-fade')
      void el.offsetWidth
      el.classList.add('smooth-size-content-fade')
      return
    }

    if (el._smoothCleanup) {
      clearTimeout(el._smoothCleanup)
      el._smoothCleanup = null
    }

    // Measure natural target width
    const prevInlineTransition = el.style.transition
    el.style.transition = 'none'
    el.style.width = 'auto'
    const targetWidth = el.getBoundingClientRect().width

    if (!targetWidth || Math.abs(targetWidth - prevWidth) <= 0.5 || (parentWidth > 0 && targetWidth >= parentWidth - 1)) {
      el.style.width = ''
      el.style.transition = prevInlineTransition || ''
      el.classList.remove('smooth-size-content-fade')
      void el.offsetWidth
      el.classList.add('smooth-size-content-fade')
      return
    }

    // Lock starting width, force reflow, then animate to targetWidth
    el.style.width = `${prevWidth}px`
    el.style.overflow = 'hidden'
    void el.offsetWidth

    el.style.transition = ''
    const baseTransition = window.getComputedStyle(el).transition
    const widthRule = `width ${DURATION_MS}ms ${EASING}`
    el.style.transition =
      baseTransition && baseTransition !== 'all 0s ease 0s'
        ? `${baseTransition}, ${widthRule}`
        : widthRule

    el.classList.remove('smooth-size-content-fade')
    void el.offsetWidth
    el.classList.add('smooth-size-content-fade')

    el.style.width = `${targetWidth}px`

    const finish = () => {
      if (el._smoothCleanup) {
        clearTimeout(el._smoothCleanup)
        el._smoothCleanup = null
      }
      el.removeEventListener('transitionend', onEnd)
      el.style.width = ''
      el.style.overflow = ''
      el.style.transition = ''
      el.classList.remove('smooth-size-content-fade')
    }

    const onEnd = (e) => {
      if (e.target === el && e.propertyName === 'width') {
        finish()
      }
    }

    el.addEventListener('transitionend', onEnd)
    el._smoothCleanup = setTimeout(finish, DURATION_MS + 40)
  },

  unmounted(el) {
    if (el._smoothCleanup) {
      clearTimeout(el._smoothCleanup)
      el._smoothCleanup = null
    }
  },
}

export default smoothSize
