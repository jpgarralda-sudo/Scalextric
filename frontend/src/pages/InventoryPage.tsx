import { SectionList, type Section } from '../components/SectionList'

const SECTIONS: Section[] = [
  { icon: 'people', title: 'Personal', description: 'Función, turno, estado y horas de servicio.' },
  { icon: 'box', title: 'Material', description: 'Existencias, entradas, salidas y mínimos.' },
  { icon: 'truck', title: 'Vehículos', description: 'Dotación, base y disponibilidad.' },
  { icon: 'wrench', title: 'Mantenimiento', description: 'Revisiones, averías e ITV.' },
]

export function InventoryPage() {
  return (
    <>
      <h1>Inventario</h1>
      <p className="lead">Con qué medios cuenta el centro ahora mismo.</p>
      <SectionList sections={SECTIONS} />
    </>
  )
}
