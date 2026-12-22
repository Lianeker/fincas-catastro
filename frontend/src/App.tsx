import { useEffect, useRef, useState } from 'react'
import { listarFincas, verFinca, type Finca, type FincaResumen } from './api'
import { DetalleFinca } from './DetalleFinca'
import { formatoHa } from './formato'
import { FormularioAlta } from './FormularioAlta'

export default function App() {
  const [fincas, setFincas] = useState<FincaResumen[]>([])
  const [detalle, setDetalle] = useState<Finca | null>(null)
  const [error, setError] = useState<string | null>(null)
  const pedida = useRef<number | null>(null) // la última finca pedida, por si llegan respuestas cruzadas

  useEffect(() => {
    listarFincas()
      .then(setFincas)
      .catch((e: Error) => setError(e.message))
  }, [])

  async function seleccionar(id: number) {
    pedida.current = id
    setError(null)
    try {
      const finca = await verFinca(id)
      if (pedida.current === id) setDetalle(finca)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  function alDarDeAlta(finca: Finca) {
    pedida.current = finca.id
    setFincas((lista) => [...lista, { id: finca.id, nombre: finca.nombre, superficie_ha: finca.superficie_ha }])
    setDetalle(finca)
  }

  return (
    <div className="app">
      <header className="cabecera">
        <h1>Fincas sobre el Catastro</h1>
        <p>Dé de alta una finca con su límite y vea qué parcelas catastrales ocupa.</p>
      </header>
      <aside className="lateral">
        <FormularioAlta alDarDeAlta={alDarDeAlta} />
        <section className="lista">
          <h2>Fincas</h2>
          {fincas.length === 0 ? (
            <p className="nota">Todavía no hay fincas.</p>
          ) : (
            <ul>
              {fincas.map((f) => (
                <li key={f.id}>
                  <button
                    type="button"
                    className={f.id === detalle?.id ? 'elegida' : undefined}
                    onClick={() => seleccionar(f.id)}
                  >
                    <span>{f.nombre}</span>
                    <span className="nota">{formatoHa(f.superficie_ha)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </aside>
      <main className="principal">
        {error && (
          <p className="aviso error" role="alert">
            {error}
          </p>
        )}
        {detalle ? (
          <DetalleFinca finca={detalle} />
        ) : (
          <p className="nota">Elija una finca de la lista o dé de alta una nueva.</p>
        )}
      </main>
    </div>
  )
}
