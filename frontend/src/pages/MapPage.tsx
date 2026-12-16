import { JilocaMap } from '../components/JilocaMap'
import { SectionList, type Section } from '../components/SectionList'
import { municipalities } from '../data/municipalities'

const SECTIONS: Section[] = [
  { icon: 'phone', title: 'Llamadas', description: 'Avisos recibidos y desde dónde se hacen.' },
  { icon: 'fire', title: 'Focos', description: 'Sin comprobar, confirmados o descartados.' },
  { icon: 'road', title: 'Cortes de carretera', description: 'Tramos afectados y su verificación.' },
  { icon: 'truck', title: 'Medios desplegados', description: 'Dónde está cada medio y en qué estado.' },
]

export function MapPage() {
  return (
    <>
      <h1>Mapa</h1>
      <p className="lead">Qué está pasando sobre el terreno.</p>
      <JilocaMap />
      <p className="map-summary">
        {municipalities.length} municipios del Jiloca. En amarillo, las bases (posición aproximada). Pasa el ratón o toca un punto para ver su nombre.
      </p>
      <SectionList sections={SECTIONS} />
    </>
  )
}
