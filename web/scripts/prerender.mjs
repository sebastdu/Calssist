// Pré-render da landing: corre depois do `vite build`.
// 1) importa a build SSR (dist-ssr/prerender.js)  2) gera o HTML  3) mete-o dentro do #root de dist/index.html
import { readFile, writeFile, rm } from 'node:fs/promises'
import { fileURLToPath, pathToFileURL } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const htmlPath = `${root}dist/index.html`
const ssrDir = `${root}dist-ssr`

const { render } = await import(pathToFileURL(`${ssrDir}/prerender.js`).href)
const html = await readFile(htmlPath, 'utf8')
const marker = '<div id="root"></div>'
if (!html.includes(marker)) throw new Error('dist/index.html não tem <div id="root"></div>')

const out = html.replace(marker, `<div id="root">${render()}</div>`)
await writeFile(htmlPath, out)
await rm(ssrDir, { recursive: true, force: true })
console.log(`pré-render: dist/index.html (${(out.length / 1024).toFixed(1)} KB)`)
