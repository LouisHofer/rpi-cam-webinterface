import { useEffect, useState } from 'react'

import { useStore } from './store/useStore'

import { LiveStream } from './components/LiveStream'
import { ReadingDisplay } from './components/ReadingDisplay'
import { ThresholdSlider } from './components/ThresholdSlider'
import { FpsControl } from './components/FpsControl'
import { CalibrationPanel } from './components/CalibrationPanel'

function App() {
  const [calibrationMode, setCalibrationMode] = useState(false)
  const { state, fetchState } = useStore()

  useEffect(() => {
    const interval = setInterval(fetchState, 500)
    return () => clearInterval(interval)
  }, [fetchState])

  return (
    <div className="app">

      {/* HEADER */}
      <header className="header">
        <h1>Multimeter Reader</h1>

        <div className="status">
          <span className={`badge ${state.calibrated ? 'ok' : 'warning'}`}>
            {state.calibrated ? '✓ Ready' : '⚠ Not calibrated'}
          </span>
        </div>
      </header>

      {/* MAIN GRID */}
      <div className="main-container">

        {/* LEFT: STREAM */}
        <div className="left-panel">
          <LiveStream />

          {calibrationMode && (
            <div className="calibration-overlay">
              <CalibrationPanel onDone={() => setCalibrationMode(false)} />
            </div>
          )}
        </div>

        {/* RIGHT: DASHBOARD */}
        <div className="right-panel">

          <div className="reading-section">
            <ReadingDisplay reading={state.reading} />
          </div>

          <div className="card">
            <h3>Controls</h3>
            <ThresholdSlider />
            <FpsControl />
          </div>

          <div className="card">
            <button
              className={`btn btn-calibrate ${calibrationMode ? 'active' : ''}`}
              onClick={() => setCalibrationMode(!calibrationMode)}
            >
              {calibrationMode ? 'Finish Calibration' : 'Calibrate Segments'}
            </button>
          </div>

        </div>
      </div>
    </div>
  )
}

export default App
