import { useState, type FormEvent } from 'react'
import { darDeAlta, type Finca } from './api'

// Sistemas de coordenadas habituales en España; «Otro» admite cualquier código que entienda la API
const SISTEMAS = [
  ['EPSG:25830', 'ETRS89 / UTM huso 30 (centro peninsular)'],
  ['EPSG:25829', 'ETRS89 / UTM huso 29 (oeste peninsular)'],
  ['EPSG:25831', 'ETRS89 / UTM huso 31 (este peninsular y Baleares)'],
  ['EPSG:25828', 'ETRS89 / UTM huso 28 (Canarias)'],
  ['EPSG:23030', 'ED50 / UTM huso 30 (planos y escrituras antiguos)'],
  ['EPSG:23029', 'ED50 / UTM huso 29 (planos y escrituras antiguos)'],
  ['EPSG:23031', 'ED50 / UTM huso 31 (planos y escrituras antiguos)'],
  ['EPSG:4258', 'ETRS89 en grados (longitud y latitud)'],
  ['EPSG:4326', 'WGS84 en grados (GPS)'],
] as const
const OTRO = 'otro'

const EJEMPLO = {
  nombre: 'Los Pinarejos',
  sistema: 'EPSG:23030',
  geometria:
    'POLYGON ((577778.48 4455865.50, 578228.48 4455865.50, 578228.48 4456065.50, 578008.48 4456065.50, ' +
    '578008.48 4456265.50, 577778.48 4456265.50, 577778.48 4455865.50))',
}

export function FormularioAlta({ alDarDeAlta }: { alDarDeAlta: (finca: Finca) => void }) {
  const [nombre, setNombre] = useState('')
  const [sistema, setSistema] = useState('') // vacío: sin elegir, no se supone ninguno
  const [otroSistema, setOtroSistema] = useState('')
  const [geometria, setGeometria] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function enviar(evento: FormEvent) {
    evento.preventDefault()
    setEnviando(true)
    setError(null)
    const crs = (sistema === OTRO ? otroSistema : sistema).trim() || null
    try {
      alDarDeAlta(await darDeAlta({ nombre, geometria, crs }))
      setNombre('')
      setSistema('')
      setOtroSistema('')
      setGeometria('')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setEnviando(false)
    }
  }

  function rellenarEjemplo() {
    setNombre(EJEMPLO.nombre)
    setSistema(EJEMPLO.sistema)
    setGeometria(EJEMPLO.geometria)
    setError(null)
  }

  return (
    <form className="formulario" onSubmit={enviar}>
      <h2>Nueva finca</h2>
      <label>
        Nombre
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={200} />
      </label>
      <label>
        Sistema de coordenadas del límite
        <select value={sistema} onChange={(e) => setSistema(e.target.value)}>
          <option value="">Elija uno</option>
          {SISTEMAS.map(([codigo, nombreSistema]) => (
            <option key={codigo} value={codigo}>
              {codigo}: {nombreSistema}
            </option>
          ))}
          <option value={OTRO}>Otro (escriba el código)</option>
        </select>
      </label>
      {sistema === OTRO && (
        <label>
          Código del sistema
          <input value={otroSistema} onChange={(e) => setOtroSistema(e.target.value)} placeholder="EPSG:3042" />
        </label>
      )}
      <label>
        Límite de la finca (WKT)
        <textarea
          value={geometria}
          onChange={(e) => setGeometria(e.target.value)}
          rows={5}
          placeholder="POLYGON ((x1 y1, x2 y2, x3 y3, x1 y1))"
          spellCheck={false}
        />
      </label>
      {error && (
        <p className="aviso error" role="alert">
          {error}
        </p>
      )}
      <div className="botones">
        <button type="submit" disabled={enviando}>
          {enviando ? 'Consultando el Catastro…' : 'Dar de alta'}
        </button>
        <button type="button" className="secundario" onClick={rellenarEjemplo} disabled={enviando}>
          Rellenar con el ejemplo
        </button>
      </div>
    </form>
  )
}
