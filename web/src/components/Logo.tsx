import { useId } from 'react'

/** Logo Calssist (versão B): C + canto do campo + bola no arco. Usa currentColor para as linhas. */
export function Logo({ size = 30, title }: { size?: number; title?: string }) {
  const mask = useId()
  return (
    <svg viewBox="0 0 200 200" width={size} height={size} role={title ? 'img' : undefined} aria-hidden={title ? undefined : true} aria-label={title}>
      <defs>
        <mask id={mask} maskUnits="userSpaceOnUse" x="0" y="0" width="200" height="200">
          <rect width="200" height="200" fill="#fff" />
          <path d="M 52.50 101.09 A 72 72 0 0 1 110.91 159.50" stroke="#000" strokeWidth="20" fill="none" />
        </mask>
      </defs>
      <g fill="none" stroke="currentColor" strokeWidth="8">
        <path d="M 162.91 49.09 A 72 72 0 1 0 162.91 150.91 L 141.70 129.70 A 42 42 0 1 1 141.70 70.30 Z" mask={`url(#${mask})`} />
        <path d="M 40 28 L 40 172 L 112 172" />
        <path d="M 40 100 A 72 72 0 0 1 112 172" />
        <path d="M 40 142 A 30 30 0 0 1 70 172" />
        <circle cx="61.21" cy="150.79" r="9" fill="#1EE89D" stroke="none" />
      </g>
    </svg>
  )
}
