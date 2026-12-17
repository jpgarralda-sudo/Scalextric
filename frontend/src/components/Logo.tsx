// Two river courses joining in a V, with the point where a call is located
export function Logo({ size = 36 }: { size?: number }) {
  return (
    <svg className="logo-mark" width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <path className="logo-left" d="M6 8C14 14 17 26 24 40" strokeWidth="5" strokeLinecap="round" />
      <path className="logo-right" d="M42 8C34 14 31 26 24 40" strokeWidth="5" strokeLinecap="round" />
      <circle className="logo-dot" cx="24" cy="14" r="5" />
    </svg>
  )
}
