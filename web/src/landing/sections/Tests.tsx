import { Chalk } from '../../components/Chalk'
import { TESTS } from '../tests'

/** Resultados reais dos testes do protótipo (a lista está em landing/tests.ts). */
export function Tests() {
  return (
    <section className="band has-chalk" id="testes">
      <Chalk left="satellite" right="upload" />
      <div className="wrap">
        <h2 className="rv">Testado no campo.</h2>
        <p className="lead rv">Resultados reais do protótipo, atualizados à medida que o projeto avança.</p>
        <div className="tests">
          {TESTS.map((t, i) => (
            <article key={`${t.date}-${t.test}`} className={`test rv test-${t.state}`} style={{ '--d': `${i * 0.08}s` } as React.CSSProperties}>
              <header>
                <span className="test-name">{t.test}</span>
                <time>{t.date}</time>
              </header>
              <p className="test-result">{t.result}</p>
              <p className="test-note">{t.note}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
