import { Icon, type IconName } from './Icon'

export type Section = { icon: IconName; title: string; description: string }

export function SectionList({ sections }: { sections: Section[] }) {
  return (
    <ul className="section-list">
      {sections.map((section) => (
        <li key={section.title}>
          <Icon name={section.icon} />
          <div>
            <h2>{section.title}</h2>
            <p>{section.description}</p>
          </div>
          <span className="status">En preparación</span>
        </li>
      ))}
    </ul>
  )
}
