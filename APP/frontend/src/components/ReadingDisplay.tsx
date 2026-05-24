interface ReadingDisplayProps {
  reading: string
}

export function ReadingDisplay({ reading }: ReadingDisplayProps) {
  return (
    <div className="reading-display">
      <div className="label">Current Reading</div>
      <div className="value">{reading || '...'}</div>
    </div>
  )
}
