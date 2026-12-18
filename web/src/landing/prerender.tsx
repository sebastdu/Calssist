/** Entrada usada só na build: gera o HTML da landing no Node (ver scripts/prerender.mjs). */
import { StrictMode } from 'react'
import { renderToString } from 'react-dom/server'
import { Landing } from './Landing'

export function render() {
  return renderToString(
    <StrictMode>
      <Landing />
    </StrictMode>,
  )
}
