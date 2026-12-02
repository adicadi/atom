/** Minimal geometric Atom Hex-A mark for the running Chat status. */
import css from './ChatView.module.css'

/**
 * Render the Atom Hex-A running status mark (kept under RunningWhaleTail export for internal compatibility).
 * @returns flat geometric Atom Hex-A SVG mark.
 */
export function RunningWhaleTail() {
  return (
    <span className={css.runningIcon} aria-hidden="true">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
        <polygon points="12,2.5 20.5,7.25 20.5,16.75 12,21.5 3.5,16.75 3.5,7.25" stroke="currentColor" strokeWidth={1.75} strokeLinejoin="round" />
        <path d="M12 6.8L16.8 16.5H14.5L13.5 14.3H10.5L9.5 16.5H7.2L12 6.8ZM11.3 12.5H12.7L12 10.7L11.3 12.5Z" fill="currentColor" />
      </svg>
    </span>
  )
}
