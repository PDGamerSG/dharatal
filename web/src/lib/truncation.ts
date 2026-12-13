/** Text cut short with an ellipsis shows in full on hover: when the pointer enters an element whose text is clipped
 * and that names nothing itself, it gets its own text as a title. One listener covers every page. */
export function showClippedTextOnHover(root: Document = document) {
  root.addEventListener(
    "pointerover",
    (event) => {
      const target = event.target
      if (!(target instanceof HTMLElement)) return
      // The element itself, or the nearest one with an ellipsis or a line clamp.
      let el: HTMLElement | null = target
      for (let i = 0; el && i < 4; i++, el = el.parentElement) {
        const style = getComputedStyle(el)
        const clamps = style.textOverflow === "ellipsis" || style.webkitLineClamp !== "none"
        if (!clamps) continue
        const clipped = el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1
        if (clipped && !el.title && !el.closest("[title]")) {
          const text = el.innerText.trim()
          if (text) el.title = text
        }
        return
      }
    },
    { passive: true },
  )
}
