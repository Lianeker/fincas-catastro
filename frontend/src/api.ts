import type { Geometry } from 'geojson'

// Tipos de la API (backend/fincas/api.py). Las geometrías van en GeoJSON, longitud y latitud ETRS89.

export interface FincaResumen {
  id: number
  nombre: string
  superficie_ha: number
}

export interface Parcela {
  refcat: string
  ha_dentro: number
  pct_finca: number
  pct_parcela: number
  superficie_parcela_ha: number
  superficie_catastro_m2: number
  geometria: Geometry
}

export interface Capa {
  capa: 'catastro'
  estado: 'ok' | 'vacio' | 'fallida'
  motivo: string | null
}

export interface Finca extends FincaResumen {
  parcelas: Parcela[]
  capas: Capa[]
  crs: string
  huso_utm: number
  transformacion: string
  precision_transformacion_m: number | null
  superficie_geodesica_ha: number
  sin_parcela_ha: number | null
  solape_ha: number | null
  geometria: Geometry
  creada: string
}

export interface FincaNueva {
  nombre: string
  geometria: string
  crs: string | null
}

export const listarFincas = () => pedir<FincaResumen[]>('/fincas')
export const verFinca = (id: number) => pedir<Finca>(`/fincas/${id}`)
export const darDeAlta = (finca: FincaNueva) =>
  pedir<Finca>('/fincas', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(finca),
  })

const SIN_SERVIDOR = 'No se ha podido contactar con el servidor. Inténtelo de nuevo en unos minutos.'

async function pedir<T>(ruta: string, opciones?: RequestInit): Promise<T> {
  let respuesta: Response
  try {
    respuesta = await fetch(`/api${ruta}`, opciones)
  } catch {
    throw new Error(SIN_SERVIDOR)
  }
  const cuerpo = await respuesta.json().catch(() => null)
  if (!respuesta.ok) {
    // La API explica cada error en {"detail": "texto"}; sin ese texto, la API no ha contestado
    throw new Error(typeof cuerpo?.detail === 'string' ? cuerpo.detail : SIN_SERVIDOR)
  }
  return cuerpo as T
}
