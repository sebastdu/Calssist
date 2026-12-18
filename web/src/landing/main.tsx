import { StrictMode } from 'react'
import { createRoot, hydrateRoot } from 'react-dom/client'
import '../styles/base.css'
import '../styles/components.css'
import './landing.css'
import { Landing } from './Landing'

const root = document.getElementById('root')!
const app = (
  <StrictMode>
    <Landing />
  </StrictMode>
)

// Na build o HTML já vem pré-renderizado (scripts/prerender.mjs): o React só "acorda" a página.
// Em `npm run dev` o #root vem vazio e renderiza do zero.
if (root.hasChildNodes()) hydrateRoot(root, app)
else createRoot(root).render(app)
