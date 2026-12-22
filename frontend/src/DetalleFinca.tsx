import type { Capa, Finca } from './api'
import { formatoHa, formatoPct } from './formato'
import { MapaFinca } from './MapaFinca'

export function DetalleFinca({ finca }: { finca: Finca }) {
  const catastro = finca.capas.find((capa) => capa.capa === 'catastro')
  const sumaHa = finca.parcelas.reduce((suma, p) => suma + p.ha_dentro, 0)
  const sumaPct = finca.parcelas.reduce((suma, p) => suma + p.pct_finca, 0)
  return (
    <article className="detalle">
      <header>
        <h2>{finca.nombre}</h2>
        <p className="superficie">{formatoHa(finca.superficie_ha)}</p>
      </header>
      {catastro && <EstadoCatastro capa={catastro} parcelas={finca.parcelas.length} />}
      <MapaFinca finca={finca} />
      {finca.parcelas.length > 0 && (
        <table>
          <caption>Parcelas catastrales que ocupa la finca</caption>
          <thead>
            <tr>
              <th scope="col">Referencia catastral</th>
              <th scope="col">Dentro de la finca</th>
              <th scope="col">% de la finca</th>
              <th scope="col">% de la parcela</th>
            </tr>
          </thead>
          <tbody>
            {finca.parcelas.map((p) => (
              <tr key={p.refcat}>
                <td>{p.refcat}</td>
                <td>{formatoHa(p.ha_dentro)}</td>
                <td>{formatoPct(p.pct_finca)}</td>
                <td>{formatoPct(p.pct_parcela)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Total</th>
              <td>{formatoHa(sumaHa)}</td>
              <td>{formatoPct(sumaPct)}</td>
              <td></td>
            </tr>
          </tfoot>
        </table>
      )}
      <Cobertura finca={finca} />
      <details>
        <summary>Datos técnicos</summary>
        <dl>
          <dt>Sistema de coordenadas del límite</dt>
          <dd>{finca.crs}</dd>
          <dt>Paso a ETRS89, el sistema del Catastro</dt>
          <dd>
            {finca.transformacion}
            {finca.precision_transformacion_m !== null && ` (precisión de ${finca.precision_transformacion_m} m)`}
          </dd>
          <dt>Superficie medida en</dt>
          <dd>ETRS89 / UTM huso {finca.huso_utm}, como el Catastro</dd>
          <dt>Superficie sobre el elipsoide (comprobación)</dt>
          <dd>{formatoHa(finca.superficie_geodesica_ha)}</dd>
          <dt>Dada de alta</dt>
          <dd>{new Date(finca.creada).toLocaleString('es-ES')}</dd>
        </dl>
      </details>
    </article>
  )
}

function EstadoCatastro({ capa, parcelas }: { capa: Capa; parcelas: number }) {
  if (capa.estado === 'ok') {
    return (
      <p className="aviso ok">
        Datos del Catastro: la finca ocupa {parcelas} {parcelas === 1 ? 'parcela' : 'parcelas'}.
        {capa.motivo && ` ${capa.motivo}`}
      </p>
    )
  }
  if (capa.estado === 'vacio') {
    return <p className="aviso">El Catastro no tiene parcelas en la zona de esta finca.</p>
  }
  return (
    <p className="aviso error">
      No se ha podido consultar el Catastro. {capa.motivo} La finca se ha guardado igualmente, pero sin el
      cruce con sus parcelas.
    </p>
  )
}

function Cobertura({ finca }: { finca: Finca }) {
  // Más de 1 m² sin parcela o en dos parcelas a la vez merece un aviso
  const avisos = []
  if (finca.parcelas.length > 0 && finca.sin_parcela_ha !== null && finca.sin_parcela_ha >= 0.0001) {
    avisos.push(`${formatoHa(finca.sin_parcela_ha)} de la finca no caen en ninguna parcela del Catastro.`)
  }
  if (finca.solape_ha !== null && finca.solape_ha >= 0.0001) {
    avisos.push(`${formatoHa(finca.solape_ha)} figuran en dos parcelas a la vez.`)
  }
  if (avisos.length === 0) return null
  return <p className="aviso">{avisos.join(' ')} Por eso los porcentajes de la finca no suman 100 %.</p>
}
