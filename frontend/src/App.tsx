import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './components/Layout'
import { InventoryPage } from './pages/InventoryPage'
import { MapPage } from './pages/MapPage'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/inventory" replace />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="map" element={<MapPage />} />
        <Route path="*" element={<Navigate to="/inventory" replace />} />
      </Route>
    </Routes>
  )
}