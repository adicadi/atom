/** Minimal geometric Atom mark for the running Chat status. */
import css from './ChatView.module.css'

/**
 * Render the Atom running status mark (kept under RunningWhaleTail export for internal compatibility).
 * @returns flat geometric Atom SVG mark.
 */
export function RunningWhaleTail() {
  return (
    <span className={css.runningIcon} aria-hidden="true">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
        <circle cx="12" cy="12" r="2.2" fill="currentColor" />
        <ellipse cx="12" cy="12" rx="9.2" ry="3.8" stroke="currentColor" strokeWidth={1.6} />
        <ellipse cx="12" cy="12" rx="9.2" ry="3.8" transform="rotate(60 12 12)" stroke="currentColor" strokeWidth={1.6} />
        <ellipse cx="12" cy="12" rx="9.2" ry="3.8" transform="rotate(120 12 12)" stroke="currentColor" strokeWidth={1.6} />
      </svg>
    </span>
  )
}
