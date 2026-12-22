const hectareas = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 4, maximumFractionDigits: 4 })
const porcentaje = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export const formatoHa = (valor: number) => `${hectareas.format(valor)} ha`
export const formatoPct = (valor: number) => `${porcentaje.format(valor)} %`
