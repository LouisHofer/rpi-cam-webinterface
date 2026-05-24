import { useState } from 'react'
import { useStore } from '../store/useStore'

export function FpsControl() {
  const { state, setFps } = useStore()
  const [loading, setLoading] = useState(false)

  const handleSetFps = async (fps: number) => {
    setLoading(true)
    try {
      const res = await fetch('/api/fps', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fps }),
      })
      if (res.ok) {
        await setFps(fps)
      }
    } catch (e) {
      console.error('Failed to set FPS:', e)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <div style={{ marginBottom: '0.5rem', color: '#bbb' }}>
        Camera FPS: <strong>{state.fps}</strong>
      </div>
      <div className="fps-control">
        {[1, 2, 3, 5].map((fps) => (
          <button
            key={fps}
            className={state.fps === fps ? 'active' : ''}
            onClick={() => handleSetFps(fps)}
            disabled={loading}
          >
            {fps}
          </button>
        ))}
      </div>
    </div>
  )
}
