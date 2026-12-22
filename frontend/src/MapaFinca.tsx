import { geoJSON } from 'leaflet'
import { GeoJSON, LayersControl, MapContainer, TileLayer, Tooltip, WMSTileLayer } from 'react-leaflet'
import type { Finca } from './api'
import { formatoHa, formatoPct } from './formato'

// Colores para distinguir las parcelas vecinas
const COLORES = ['#1b9e77', '#d95f02', '#7570b3', '#e7298a', '#66a61e', '#e6ab02', '#a6761d', '#1f78b4']

export function MapaFinca({ finca }: { finca: Finca }) {
  // Leaflet trabaja en latitud y longitud WGS84; ETRS89 coincide con él a efectos de dibujo
  const limites = geoJSON(finca.geometria).getBounds()
  return (
    // key: un mapa nuevo por finca, centrado en ella
    <MapContainer key={finca.id} bounds={limites} boundsOptions={{ padding: [30, 30] }} maxZoom={20} className="mapa">
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="Mapa (OpenStreetMap)">
          <TileLayer
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            maxNativeZoom={19}
            maxZoom={20}
          />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Ortofoto (PNOA)">
          <WMSTileLayer
            url="https://www.ign.es/wms-inspire/pnoa-ma"
            params={{ layers: 'OI.OrthoimageCoverage', format: 'image/jpeg' }}
            attribution="PNOA &copy; Instituto Geográfico Nacional"
            maxZoom={20}
          />
        </LayersControl.BaseLayer>
        <LayersControl.Overlay name="Parcelas del Catastro (para comparar)">
          <WMSTileLayer
            url="https://ovc.catastro.meh.es/Cartografia/WMS/ServidorWMS.aspx"
            params={{ layers: 'Catastro', format: 'image/png', transparent: true }}
            attribution="Dirección General del Catastro"
            maxZoom={20}
          />
        </LayersControl.Overlay>
      </LayersControl>
      {finca.parcelas.map((parcela, i) => (
        <GeoJSON
          key={parcela.refcat}
          data={parcela.geometria}
          style={{ color: COLORES[i % COLORES.length], weight: 1, fillOpacity: 0.45 }}
        >
          <Tooltip sticky>
            <strong>{parcela.refcat}</strong>
            <br />
            {formatoHa(parcela.ha_dentro)} dentro de la finca
            <br />
            {formatoPct(parcela.pct_finca)} de la finca, {formatoPct(parcela.pct_parcela)} de la parcela
          </Tooltip>
        </GeoJSON>
      ))}
      <GeoJSON data={finca.geometria} style={{ color: '#111', weight: 3, fill: false }} interactive={false} />
    </MapContainer>
  )
}
