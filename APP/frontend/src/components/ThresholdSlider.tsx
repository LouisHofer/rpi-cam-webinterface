import React, { useState } from 'react'
import { useStore } from '../store/useStore'

export function ThresholdSlider() {
  const { state, setThreshold } = useStore()
  const [localValue, setLocalValue] = useState(state.threshold)

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = parseInt(e.target.value, 10)
    setLocalValue(value)
    setThreshold(value)
  }

  return (
    <div className="slider-container">
      <div className="slider-label">
        Pixel Threshold: <span className="slider-value">{localValue}</span>
      </div>
      <input
        type="range"
        min="0"
        max="255"
        value={localValue}
        onChange={handleChange}
      />
      <small style={{ color: '#888' }}>
        Lower = darker pixels ON | Higher = lighter pixels ON
      </small>
    </div>
  )
}
