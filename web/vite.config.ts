import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Plugin } from 'vite'
import { fileURLToPath } from 'node:url'

const r = (p: string) => fileURLToPath(new URL(p, import.meta.url))

// Onde está a API em desenvolvimento. Por omissão a porta 8000. Para outra porta, de vez:
//   cria web/.env.local com a linha   CALSSIST_API=http://127.0.0.1:9002
// (ou só para uma vez, no cmd: set CALSSIST_API=http://127.0.0.1:9002 && npm run dev)
// 127.0.0.1 e não "localhost": no Windows o Node resolve localhost para ::1 (IPv6) e o uvicorn só escuta em IPv4.
const DEFAULT_API = 'http://127.0.0.1:8000'

/**
 * O dashboard usa rotas do lado do cliente (/app/dia/..., /app/sessao/...).
 * Em `dev` e `preview`, qualquer /app/* que não seja um ficheiro devolve app/index.html.
 * Em produção, o FastAPI/nginx tem de fazer o mesmo.
 */
const appFallback = (): Plugin => {
  const rewrite = (req: { url?: string }, _res: unknown, next: () => void) => {
    const url = req.url ?? ''
    if (/^\/app(\/|$)/.test(url) && !/\.[a-z0-9]+(\?|$)/i.test(url.split('?')[0]) && !url.startsWith('/app/index.html')) req.url = '/app/index.html'
    next()
  }
  return {
    name: 'calssist-app-fallback',
    configureServer: (s) => { s.middlewares.use(rewrite) },
    configurePreviewServer: (s) => { s.middlewares.use(rewrite) },
  }
}

// Duas entradas: a landing (/) e o dashboard (/app/).
// Partilham src/components e src/lib, mas a landing não carrega o código do dashboard.
export default defineConfig(({ mode }) => {
  // lê CALSSIST_API do ambiente ou dos ficheiros .env / .env.local (só aqui, nunca chega ao browser)
  const env = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), 'CALSSIST_')
  const API = (process.env.CALSSIST_API || env.CALSSIST_API || DEFAULT_API).trim()
  return {
  plugins: [react(), appFallback()],
  build: {
    rollupOptions: {
      input: { landing: r('./index.html'), app: r('./app/index.html') },
    },
  },
  // /api vai para o FastAPI local, tanto no `npm run dev` como no `npm run preview`.
  server: { proxy: { '/api': API } },
  preview: { proxy: { '/api': API } },
  }
})
