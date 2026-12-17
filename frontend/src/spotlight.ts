import type { PointerEvent } from 'react'

export function spotlight(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== 'mouse' || !(event.target instanceof Element)) return
  const card = event.target.closest<HTMLElement>('.spotlight')
  if (!card) return
  const bounds = card.getBoundingClientRect()
  card.style.setProperty('--mouse-x', `${event.clientX - bounds.left}px`)
  card.style.setProperty('--mouse-y', `${event.clientY - bounds.top}px`)
}
