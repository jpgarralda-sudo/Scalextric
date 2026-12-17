import { toggleTheme, useTheme } from '../data/theme'

export function ThemeToggle() {
  const theme = useTheme()
  return (
    <button type="button" onClick={toggleTheme}>
      {theme === 'dark' ? 'Tema claro' : 'Tema oscuro'}
    </button>
  )
}
