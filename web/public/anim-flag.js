// Liga as animações de scroll antes do primeiro desenho (evita o "piscar").
// Está num ficheiro à parte (e não inline no HTML) para a Content-Security-Policy poder proibir scripts inline.
try {
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches && 'IntersectionObserver' in window) document.documentElement.classList.add('anim')
} catch { /* sem animações */ }
