import { useEffect, useMemo, useRef, useState } from 'react'

const digitSegments = ['a', 'b', 'c', 'd', 'e', 'f', 'g']
const pointSegments = ['p', 'q', 'r']
const numDigits = 4
const workingWidth = 1920
const workingHeight = 1080
const maxCalibrationFileSize = 256 * 1024

function createEmptyConfig() {
  return {
    num_digits: numDigits,
    num_decimal_points: pointSegments.length,
    digits: Array.from({ length: numDigits }, () =>
      Object.fromEntries(digitSegments.map((segment) => [segment, []])),
    ),
    minus: { m: [] },
    points: Object.fromEntries(pointSegments.map((segment) => [segment, []])),
    roi: {
      start_point: [0, 0],
      end_point: [0, 0],
    },
  }
}

function buildCalibrationSteps() {
  const steps = []

  for (let digitIndex = 0; digitIndex < numDigits; digitIndex += 1) {
    for (const segment of digitSegments) {
      steps.push({
        label: `Digit ${digitIndex + 1} Segment ${segment}`,
        type: 'digit',
        digitIndex,
        segment,
      })
    }
  }

  steps.push({ label: 'Minuszeichen', type: 'minus', segment: 'm' })

  for (const segment of pointSegments) {
    steps.push({ label: `Dezimalpunkt ${segment}`, type: 'point', segment })
  }

  return steps
}

const calibrationSteps = buildCalibrationSteps()

const defaultState = {
  reading: '...',
  decimal_value: null,
  segment_states: {},
  threshold: 100,
  fps: 5,
  calibrated: false,
  frame_id: 0,
  frame_timestamp: null,
  reading_frame_id: 0,
  reading_timestamp: null,
}

function App() {
  const [state, setState] = useState(defaultState)
  const [status, setStatus] = useState('Server wird verbunden...')
  const [calibrationConfig, setCalibrationConfig] = useState(createEmptyConfig)
  const [calibrationIndex, setCalibrationIndex] = useState(0)
  const [calibrationActive, setCalibrationActive] = useState(false)
  const [fpsBusy, setFpsBusy] = useState(false)
  const [syncRevision, setSyncRevision] = useState(0)
  const [frameRevision, setFrameRevision] = useState(Date.now())
  const streamImageRef = useRef(null)
  const fileInputRef = useRef(null)
  const lastStateSignatureRef = useRef('')
  const streamUrl = import.meta.env.VITE_STREAM_URL || (import.meta.env.DEV ? 'http://localhost:5000/stream' : '/stream')
  const frameUrl = import.meta.env.VITE_FRAME_URL || streamUrl.replace(/\/stream(?:\?.*)?$/, '/frame.jpg')
  const imageUrl = `${frameUrl}${frameUrl.includes('?') ? '&' : '?'}t=${frameRevision}`
  const decimalValueText =
    state.decimal_value === null || state.decimal_value === undefined ? '' : String(state.decimal_value)

  const badgeClass = useMemo(
    () => (state.calibrated ? 'badge badgeOk' : 'badge badgeWarn'),
    [state.calibrated],
  )

  const currentPoints = calibrationPoints()

  useEffect(() => {
    let active = true

    async function loadServerCalibration() {
      try {
        const response = await fetch('/api/config')
        if (!response.ok) {
          return
        }
        const config = await response.json()
        if (active) {
          setCalibrationConfig(normalizeConfig(config))
        }
      } catch {
        // The app can still run without an initial calibration overlay.
      }
    }

    async function loadState() {
      try {
        const response = await fetch('/api/state')
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`)
        }
        const nextState = await response.json()
        if (active) {
          const signature = [
            nextState.reading_frame_id,
            nextState.reading,
            nextState.decimal_value,
            nextState.threshold,
            nextState.fps,
            nextState.calibrated,
          ].join('|')

          if (signature !== lastStateSignatureRef.current) {
            lastStateSignatureRef.current = signature
            setState(nextState)
          }

          setStatus('Verbunden')
        }
      } catch {
        if (active) {
          setStatus('Server nicht erreichbar')
        }
      }
    }

    loadServerCalibration()
    loadState()
    const timer = window.setInterval(loadState, 50)

    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [])

  useEffect(() => {
    if (syncRevision === 0) {
      return undefined
    }

    const timeoutId = window.setTimeout(() => {
      syncCalibrationToBackend(calibrationConfig, true)
    }, 120)

    return () => {
      window.clearTimeout(timeoutId)
    }
  }, [calibrationConfig, syncRevision])

  useEffect(() => {
    const fps = Math.max(1, Number(state.fps) || 1)
    const intervalMs = Math.max(100, Math.round(1000 / (fps * 2)))
    const timer = window.setInterval(() => {
      setFrameRevision(Date.now())
    }, intervalMs)

    return () => {
      window.clearInterval(timer)
    }
  }, [state.fps])

  useEffect(() => {
    function handleKeyDown(event) {
      const target = event.target
      const isTyping =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement ||
        target?.isContentEditable

      if (isTyping) {
        return
      }

      const step = event.shiftKey ? 10 : 1

      if (event.key === 'ArrowLeft') {
        event.preventDefault()
        moveCalibration(-step, 0)
      } else if (event.key === 'ArrowRight') {
        event.preventDefault()
        moveCalibration(step, 0)
      } else if (event.key === 'ArrowUp') {
        event.preventDefault()
        moveCalibration(0, -step)
      } else if (event.key === 'ArrowDown') {
        event.preventDefault()
        moveCalibration(0, step)
      } else if (event.key === '+' || event.key === '=') {
        event.preventDefault()
        zoomCalibration(event.shiftKey ? 1.01 : 1.002)
      } else if (event.key === '-' || event.key === '_') {
        event.preventDefault()
        zoomCalibration(event.shiftKey ? 0.99 : 0.998)
      } else if (event.key.toLowerCase() === 'q') {
        event.preventDefault()
        rotateCalibration(event.shiftKey ? -0.5 : -0.1)
      } else if (event.key.toLowerCase() === 'e') {
        event.preventDefault()
        rotateCalibration(event.shiftKey ? 0.5 : 0.1)
      } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
        event.preventDefault()
        undoCalibrationPoint()
      }
    }

    window.addEventListener('keydown', handleKeyDown)

    return () => {
      window.removeEventListener('keydown', handleKeyDown)
    }
  })

  async function updateThreshold(value) {
    setState((current) => ({ ...current, threshold: value }))
    await fetch('/api/threshold', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ threshold: value }),
    })
  }

  async function updateFps(value) {
    if (fpsBusy) {
      return
    }

    const previousFps = state.fps
    setFpsBusy(true)
    setState((current) => ({ ...current, fps: value }))

    try {
      const response = await fetch('/api/fps', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fps: value }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.error || `HTTP ${response.status}`)
      }

      setState((current) => ({ ...current, fps: data.fps }))
      setStatus(`FPS auf ${data.fps} gesetzt`)
    } catch (error) {
      setState((current) => ({ ...current, fps: previousFps }))
      setStatus(`FPS konnte nicht gesetzt werden: ${error.message}`)
    } finally {
      setFpsBusy(false)
    }
  }

  function normalizeConfig(config) {
    const nextConfig = createEmptyConfig()
    const cleanPoint = (point) => {
      if (!Array.isArray(point) || point.length < 2) {
        return []
      }

      const x = Number(point[0])
      const y = Number(point[1])
      if (!Number.isFinite(x) || !Number.isFinite(y)) {
        return []
      }

      return [
        Math.max(0, Math.min(workingWidth - 1, Math.round(x))),
        Math.max(0, Math.min(workingHeight - 1, Math.round(y))),
      ]
    }
    const cleanPointList = (points) => {
      if (!Array.isArray(points) || points.length === 0) {
        return []
      }

      const point = cleanPoint(points[0])
      return point.length === 2 ? [point] : []
    }

    nextConfig.num_digits = numDigits
    nextConfig.num_decimal_points = Math.max(
      0,
      Math.min(pointSegments.length, Number(config.num_decimal_points) || pointSegments.length),
    )
    nextConfig.roi = {
      start_point: cleanPoint(config.roi?.start_point),
      end_point: cleanPoint(config.roi?.end_point),
    }

    for (let digitIndex = 0; digitIndex < numDigits; digitIndex += 1) {
      const sourceDigit = config.digits?.[digitIndex] || {}
      for (const segment of digitSegments) {
        nextConfig.digits[digitIndex][segment] = cleanPointList(sourceDigit[segment])
      }
    }

    nextConfig.minus.m = cleanPointList(config.minus?.m)

    for (const segment of pointSegments) {
      nextConfig.points[segment] = cleanPointList(config.points?.[segment])
    }

    return fitConfigToWorkingResolution(nextConfig)
  }

  function markCalibrationDirty() {
    setSyncRevision((revision) => revision + 1)
  }

  async function syncCalibrationToBackend(config, silent = false) {
    try {
      const response = await fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
      })

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`)
      }

      setState((current) => ({ ...current, calibrated: true }))
      if (!silent) {
        setStatus('Kalibration angewendet')
      }
    } catch (error) {
      setStatus(`Kalibration konnte nicht angewendet werden: ${error.message}`)
    }
  }

  function fitConfigToWorkingResolution(config) {
    const points = []

    for (const digit of config.digits) {
      for (const segment of digitSegments) {
        if (digit[segment]?.[0]) {
          points.push(digit[segment][0])
        }
      }
    }

    if (config.minus.m?.[0]) {
      points.push(config.minus.m[0])
    }

    for (const segment of pointSegments) {
      if (config.points[segment]?.[0]) {
        points.push(config.points[segment][0])
      }
    }

    const maxX = Math.max(0, ...points.map(([x]) => x))
    const maxY = Math.max(0, ...points.map(([, y]) => y))

    if (maxX <= workingWidth && maxY <= workingHeight) {
      return config
    }

    const scaleX = workingWidth / Math.max(maxX, workingWidth)
    const scaleY = workingHeight / Math.max(maxY, workingHeight)
    const nextConfig = structuredClone(config)
    const scalePoint = ([x, y]) => [Math.round(x * scaleX), Math.round(y * scaleY)]

    for (const digit of nextConfig.digits) {
      for (const segment of digitSegments) {
        if (digit[segment]?.[0]) {
          digit[segment][0] = scalePoint(digit[segment][0])
        }
      }
    }

    if (nextConfig.minus.m?.[0]) {
      nextConfig.minus.m[0] = scalePoint(nextConfig.minus.m[0])
    }

    for (const segment of pointSegments) {
      if (nextConfig.points[segment]?.[0]) {
        nextConfig.points[segment][0] = scalePoint(nextConfig.points[segment][0])
      }
    }

    setStatus('JSON wurde automatisch auf 1920x1080 skaliert')
    return nextConfig
  }

  function downloadCalibration() {
    syncCalibrationToBackend(calibrationConfig, true)

    const blob = new Blob([JSON.stringify(calibrationConfig, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'Fluke177.json'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
    setStatus('JSON lokal heruntergeladen')
  }

  function openCalibrationFilePicker() {
    fileInputRef.current?.click()
  }

  async function loadCalibrationFile(event) {
    const file = event.target.files?.[0]
    event.target.value = ''

    if (!file) {
      return
    }

    if (file.size > maxCalibrationFileSize) {
      setStatus('JSON-Datei ist zu gross')
      return
    }

    try {
      const text = await file.text()
      const config = JSON.parse(text)
      setCalibrationConfig(normalizeConfig(config))
      setCalibrationIndex(0)
      setCalibrationActive(false)
      markCalibrationDirty()
      setStatus(`${file.name} lokal geladen`)
    } catch {
      setStatus('Lokale JSON-Datei konnte nicht geladen werden')
    }
  }

  function resetCalibration() {
    setCalibrationConfig(createEmptyConfig())
    setCalibrationIndex(0)
    setCalibrationActive(true)
    markCalibrationDirty()
    setStatus('Kalibration gestartet')
  }

  function undoCalibrationPoint() {
    if (calibrationIndex <= 0) {
      return
    }

    const previousIndex = calibrationIndex - 1
    const previousStep = calibrationSteps[previousIndex]

    setCalibrationConfig((currentConfig) => {
      const nextConfig = structuredClone(currentConfig)

      if (previousStep.type === 'digit') {
        nextConfig.digits[previousStep.digitIndex][previousStep.segment] = []
      } else if (previousStep.type === 'minus') {
        nextConfig.minus[previousStep.segment] = []
      } else {
        nextConfig.points[previousStep.segment] = []
      }

      return nextConfig
    })

    setCalibrationIndex(previousIndex)
    setCalibrationActive(true)
    markCalibrationDirty()
  }

  function transformCalibrationPoints(transformPoint) {
    setCalibrationConfig((currentConfig) => {
      const nextConfig = structuredClone(currentConfig)
      const maxX = workingWidth - 1
      const maxY = workingHeight - 1
      const clampPoint = (point) => [
        Math.max(0, Math.min(maxX, point[0])),
        Math.max(0, Math.min(maxY, point[1])),
      ]

      for (const digit of nextConfig.digits) {
        for (const segment of digitSegments) {
          if (digit[segment]?.[0]) {
            digit[segment][0] = clampPoint(transformPoint(digit[segment][0]))
          }
        }
      }

      if (nextConfig.minus.m?.[0]) {
        nextConfig.minus.m[0] = clampPoint(transformPoint(nextConfig.minus.m[0]))
      }

      for (const segment of pointSegments) {
        if (nextConfig.points[segment]?.[0]) {
          nextConfig.points[segment][0] = clampPoint(transformPoint(nextConfig.points[segment][0]))
        }
      }

      return nextConfig
    })
    markCalibrationDirty()
  }

  function moveCalibration(dx, dy) {
    transformCalibrationPoints(([x, y]) => [Math.round(x + dx), Math.round(y + dy)])
  }

  function zoomCalibration(factor) {
    const points = currentPoints.map(({ point }) => point)
    if (points.length === 0) {
      setStatus('Keine Kalibrationspunkte zum Skalieren')
      return
    }

    const centerX = points.reduce((sum, [x]) => sum + x, 0) / points.length
    const centerY = points.reduce((sum, [, y]) => sum + y, 0) / points.length

    transformCalibrationPoints(([x, y]) => [
      centerX + (x - centerX) * factor,
      centerY + (y - centerY) * factor,
    ])
  }

  function rotateCalibration(degrees) {
    const points = currentPoints.map(({ point }) => point)
    if (points.length === 0) {
      setStatus('Keine Kalibrationspunkte zum Rotieren')
      return
    }

    const centerX = points.reduce((sum, [x]) => sum + x, 0) / points.length
    const centerY = points.reduce((sum, [, y]) => sum + y, 0) / points.length
    const radians = (degrees * Math.PI) / 180
    const cos = Math.cos(radians)
    const sin = Math.sin(radians)

    transformCalibrationPoints(([x, y]) => {
      const dx = x - centerX
      const dy = y - centerY

      return [
        centerX + dx * cos - dy * sin,
        centerY + dx * sin + dy * cos,
      ]
    })
  }

  function getImageCoordinate(event) {
    const image = streamImageRef.current
    if (!image || !image.naturalWidth || !image.naturalHeight) {
      return null
    }

    const rect = image.getBoundingClientRect()
    const naturalRatio = image.naturalWidth / image.naturalHeight
    const elementRatio = rect.width / rect.height

    let renderedWidth = rect.width
    let renderedHeight = rect.height
    let offsetX = 0
    let offsetY = 0

    if (elementRatio > naturalRatio) {
      renderedWidth = rect.height * naturalRatio
      offsetX = (rect.width - renderedWidth) / 2
    } else {
      renderedHeight = rect.width / naturalRatio
      offsetY = (rect.height - renderedHeight) / 2
    }

    const xInImage = event.clientX - rect.left - offsetX
    const yInImage = event.clientY - rect.top - offsetY

    if (xInImage < 0 || yInImage < 0 || xInImage > renderedWidth || yInImage > renderedHeight) {
      return null
    }

    return [
      Math.round((xInImage / renderedWidth) * workingWidth),
      Math.round((yInImage / renderedHeight) * workingHeight),
    ]
  }

  function handleStreamClick(event) {
    if (!calibrationActive || calibrationIndex >= calibrationSteps.length) {
      return
    }

    const point = getImageCoordinate(event)
    if (!point) {
      setStatus('Bitte direkt ins Videobild klicken')
      return
    }

    const step = calibrationSteps[calibrationIndex]

    setCalibrationConfig((currentConfig) => {
      const nextConfig = structuredClone(currentConfig)

      if (step.type === 'digit') {
        nextConfig.digits[step.digitIndex][step.segment] = [point]
      } else if (step.type === 'minus') {
        nextConfig.minus[step.segment] = [point]
      } else {
        nextConfig.points[step.segment] = [point]
      }

      return nextConfig
    })

    const nextIndex = calibrationIndex + 1
    setCalibrationIndex(nextIndex)
    markCalibrationDirty()

    if (nextIndex >= calibrationSteps.length) {
      setCalibrationActive(false)
      setStatus('Kalibration komplett, jetzt speichern')
    } else {
      setStatus(`${step.label} gespeichert`)
    }
  }

  function calibrationPoints() {
    const points = []

    calibrationConfig.digits.forEach((digit, digitIndex) => {
      for (const segment of digitSegments) {
        const point = digit[segment]?.[0]
        if (point) {
          points.push({ key: `d${digitIndex}-${segment}`, point, label: segment })
        }
      }
    })

    const minusPoint = calibrationConfig.minus.m?.[0]
    if (minusPoint) {
      points.push({ key: 'minus-m', point: minusPoint, label: 'm' })
    }

    for (const segment of pointSegments) {
      const point = calibrationConfig.points[segment]?.[0]
      if (point) {
        points.push({ key: `point-${segment}`, point, label: segment })
      }
    }

    return points
  }

  function pointStyle(point) {
    const image = streamImageRef.current
    if (!image || !image.naturalWidth || !image.naturalHeight) {
      return { display: 'none' }
    }

    const rect = image.getBoundingClientRect()
    const naturalRatio = image.naturalWidth / image.naturalHeight
    const elementRatio = rect.width / rect.height

    let renderedWidth = rect.width
    let renderedHeight = rect.height
    let offsetX = 0
    let offsetY = 0

    if (elementRatio > naturalRatio) {
      renderedWidth = rect.height * naturalRatio
      offsetX = (rect.width - renderedWidth) / 2
    } else {
      renderedHeight = rect.width / naturalRatio
      offsetY = (rect.height - renderedHeight) / 2
    }

    const rawX = offsetX + (point[0] / workingWidth) * renderedWidth
    const rawY = offsetY + (point[1] / workingHeight) * renderedHeight
    const pointInset = 8
    const left = Math.max(offsetX + pointInset, Math.min(offsetX + renderedWidth - pointInset, rawX))
    const top = Math.max(offsetY + pointInset, Math.min(offsetY + renderedHeight - pointInset, rawY))
    const isNearTop = top - offsetY < 18
    const isNearRight = offsetX + renderedWidth - left < 26

    return {
      left: `${left}px`,
      top: `${top}px`,
      '--point-state-left': isNearRight ? '-16px' : '8px',
      '--point-state-top': isNearTop ? '13px' : '-7px',
    }
  }

  async function copyDecimalValue() {
    if (!decimalValueText) {
      return
    }

    try {
      await navigator.clipboard.writeText(decimalValueText)
      setStatus('Dezimalwert kopiert')
    } catch {
      const textArea = document.createElement('textarea')
      textArea.value = decimalValueText
      textArea.style.position = 'fixed'
      textArea.style.opacity = '0'
      document.body.appendChild(textArea)
      textArea.select()
      document.execCommand('copy')
      document.body.removeChild(textArea)
      setStatus('Dezimalwert kopiert')
    }
  }

  return (
    <main className="appShell">
      <header className="topbar">
        <div>
          <h1>Multimeter Web App</h1>
          <p>{status}</p>
        </div>
        <span className={badgeClass}>{state.calibrated ? 'Kalibriert' : 'Nicht kalibriert'}</span>
      </header>

      <section className="workspace">
        <div className="streamPanel">
          <img
            alt="Live stream der Multimeteranzeige"
            onClick={handleStreamClick}
            ref={streamImageRef}
            src={imageUrl}
          />
          {currentPoints.map(({ key, point, label }) => (
            <span className="calibrationPoint" key={key} style={pointStyle(point)}>
              <span className="pointLabel">{label}</span>
              <span className="pointState">{state.segment_states?.[key] ?? 0}</span>
            </span>
          ))}
        </div>

        <aside className="controlPanel">
          <section className="readingBox">
            <span>Messwert</span>
            <strong>{state.reading}</strong>
          </section>

          <section className="decimalBox">
            <div>
              <span>Dezimalwert</span>
              <strong>{decimalValueText || '...'}</strong>
            </div>
            <button type="button" onClick={copyDecimalValue} disabled={!decimalValueText}>
              Kopieren
            </button>
          </section>

          <label className="control">
            <span>Threshold: {state.threshold}</span>
            <input
              min="0"
              max="255"
              type="range"
              value={state.threshold}
              onChange={(event) => updateThreshold(Number(event.target.value))}
            />
          </label>

          <section className="fpsBox">
            <span>FPS: {state.fps}</span>
            <div className="fpsButtons">
              {[1, 2, 3, 5].map((fps) => (
                <button
                  className={state.fps === fps ? 'activeButton' : ''}
                  disabled={fpsBusy}
                  key={fps}
                  type="button"
                  onClick={() => updateFps(fps)}
                >
                  {fps}
                </button>
              ))}
            </div>
          </section>

          <section className="calibrationBox">
            <span>Kalibration</span>
            <strong>
              {calibrationIndex >= calibrationSteps.length
                ? 'Komplett'
                : calibrationSteps[calibrationIndex].label}
            </strong>
            <small>
              {calibrationActive
                ? 'Klicke im Videobild auf die angezeigte Position.'
                : 'Starte oder lade eine Kalibration.'}
            </small>
            <div className="buttonRow">
              <button type="button" onClick={resetCalibration}>
                Neu
              </button>
              <button type="button" onClick={undoCalibrationPoint} disabled={calibrationIndex === 0}>
                Zurück
              </button>
            </div>
            <div className="buttonRow">
              <button type="button" onClick={openCalibrationFilePicker}>
                JSON laden
              </button>
              <button type="button" onClick={downloadCalibration}>
                JSON speichern
              </button>
            </div>
            <input
              accept="application/json,.json"
              className="hiddenFileInput"
              onChange={loadCalibrationFile}
              ref={fileInputRef}
              type="file"
            />
          </section>
        </aside>
      </section>

      <section className="transformBar">
        <span>Keys: Pfeile, Shift+Pfeile, +/-, Q/E</span>
        <button type="button" onClick={() => moveCalibration(-1, 0)}>
          Left
        </button>
        <button type="button" onClick={() => moveCalibration(1, 0)}>
          Right
        </button>
        <button type="button" onClick={() => moveCalibration(0, -1)}>
          Up
        </button>
        <button type="button" onClick={() => moveCalibration(0, 1)}>
          Down
        </button>
        <button type="button" onClick={() => zoomCalibration(1.002)}>
          Zoom In
        </button>
        <button type="button" onClick={() => zoomCalibration(0.998)}>
          Zoom Out
        </button>
        <button type="button" onClick={() => rotateCalibration(-0.1)}>
          Rotate Left
        </button>
        <button type="button" onClick={() => rotateCalibration(0.1)}>
          Rotate Right
        </button>
      </section>
    </main>
  )
}

export default App
