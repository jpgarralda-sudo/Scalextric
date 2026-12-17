import { EquipmentList } from '../components/EquipmentList'
import { SectionList, type Section } from '../components/SectionList'
import { VehicleList } from '../components/VehicleList'

const SECTIONS: Section[] = [
  { icon: 'people', title: 'Personal', description: 'Función, turno, estado y horas de servicio.' },
  { icon: 'wrench', title: 'Mantenimiento', description: 'Revisiones, averías e ITV.' },
]

export function InventoryPage() {
  return (
    <>
      <h1>Inventario</h1>
      <p className="lead">Con qué medios cuenta el centro ahora mismo.</p>
      <VehicleList />
      <EquipmentList />
      <SectionList sections={SECTIONS} />
    </>
  )
}
