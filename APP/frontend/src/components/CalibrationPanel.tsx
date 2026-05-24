import React, { useEffect, useRef, useState } from 'react'
import { useStore } from '../store/useStore'

interface CalibrationPanelProps {
  onDone: () => void
}

interface SegmentPoint {
  segment: string
  digit?: number
  x: number
  y: number
}

type CalibrationMode = 'roi' | 'digits' | 'minus' | 'points' | 'done'

const CANVAS_WIDTH = 1920
const CANVAS_HEIGHT = 1080
const DIGIT_SEGMENTS = ['a', 'b', 'c', 'd', 'e', 'f', 'g']
const POINT_SEGMENTS = ['p', 'q', 'r']
const TOTAL_DIGITS = 4

export function CalibrationPanel({ onDone }: CalibrationPanelProps) {
  const overlayCanvasRef = useRef<HTMLCanvasElement>(null)
  const [mode, setMode] = useState<CalibrationMode>('roi')
  const [roiPoints, setRoiPoints] = useState<Array<[number, number]>>([])
  const [digitPoints, setDigitPoints] = useState<SegmentPoint[]>([])
  const [minusPoint, setMinusPoint] = useState<SegmentPoint | null>(null)
  const [decimalPoints, setDecimalPoints] = useState<SegmentPoint[]>([])
  const [currentDigit, setCurrentDigit] = useState(0)
  const [currentSegmentIndex, setCurrentSegmentIndex] = useState(0)
  const { saveConfig } = useStore()

  const currentSegment =
    mode === 'digits'
      ? DIGIT_SEGMENTS[currentSegmentIndex]
      : mode === 'points'
        ? POINT_SEGMENTS[currentSegmentIndex]
        : mode === 'minus'
          ? 'm'
          : '-'

  const totalCollected =
    roiPoints.length + digitPoints.length + (minusPoint ? 1 : 0) + decimalPoints.length

  useEffect(() => {
    const canvas = overlayCanvasRef.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return

    ctx.clearRect(0, 0, canvas.width, canvas.height)

    ctx.strokeStyle = 'rgba(233, 69, 96, 0.2)'
    ctx.lineWidth = 1
    for (let x = 0; x < canvas.width; x += 50) {
      ctx.beginPath()
      ctx.moveTo(x, 0)
      ctx.lineTo(x, canvas.height)
      ctx.stroke()
    }
    for (let y = 0; y < canvas.height; y += 50) {
      ctx.beginPath()
      ctx.moveTo(0, y)
      ctx.lineTo(canvas.width, y)
      ctx.stroke()
    }

    if (roiPoints.length > 0) {
      ctx.fillStyle = '#4ade80'
      roiPoints.forEach(([x, y], index) => {
        ctx.beginPath()
        ctx.arc(x, y, 8, 0, Math.PI * 2)
        ctx.fill()
        ctx.fillText(`ROI ${index + 1}`, x + 12, y - 8)
      })
    }

    if (roiPoints.length === 2) {
      const [first, second] = roiPoints
      const x = Math.min(first[0], second[0])
      const y = Math.min(first[1], second[1])
      const width = Math.abs(first[0] - second[0])
      const height = Math.abs(first[1] - second[1])
      ctx.strokeStyle = '#38bdf8'
      ctx.lineWidth = 4
      ctx.strokeRect(x, y, width, height)
    }

    const drawPoint = (point: SegmentPoint, color: string) => {
      ctx.fillStyle = color
      ctx.beginPath()
      ctx.arc(point.x, point.y, 8, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = '#fff'
      ctx.font = 'bold 18px Arial'
      const prefix = point.digit !== undefined ? `${point.digit + 1}` : ''
      ctx.fillText(`${prefix}${point.segment}`, point.x + 12, point.y - 8)
    }

    digitPoints.forEach((point) => drawPoint(point, '#facc15'))
    if (minusPoint) drawPoint(minusPoint, '#22c55e')
    decimalPoints.forEach((point) => drawPoint(point, '#d946ef'))

    ctx.fillStyle = '#fff'
    ctx.font = 'bold 28px Arial'
    let label = ''
    if (mode === 'roi') {
      label = `Click 2 ROI corners (${roiPoints.length}/2)`
    } else if (mode === 'digits') {
      label = `Digit ${currentDigit + 1}/${TOTAL_DIGITS} segment ${currentSegment}`
    } else if (mode === 'minus') {
      label = 'Click minus segment m'
    } else if (mode === 'points') {
      label = `Click decimal point ${currentSegment}`
    } else {
      label = 'Calibration complete - click Save'
    }
    ctx.fillText(label, 24, 42)
  }, [roiPoints, digitPoints, minusPoint, decimalPoints, mode, currentDigit, currentSegment])

  const getCanvasPoint = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = overlayCanvasRef.current
    if (!canvas) return null

    const rect = canvas.getBoundingClientRect()
    return {
      x: Math.round((e.clientX - rect.left) * (CANVAS_WIDTH / rect.width)),
      y: Math.round((e.clientY - rect.top) * (CANVAS_HEIGHT / rect.height)),
    }
  }

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const point = getCanvasPoint(e)
    if (!point || mode === 'done') return

    if (mode === 'roi') {
      const nextRoiPoints: Array<[number, number]> = [...roiPoints, [point.x, point.y]]
      setRoiPoints(nextRoiPoints)
      if (nextRoiPoints.length === 2) {
        setMode('digits')
        setCurrentDigit(0)
        setCurrentSegmentIndex(0)
      }
      return
    }

    if (mode === 'digits') {
      setDigitPoints((previous) => [
        ...previous,
        {
          digit: currentDigit,
          segment: DIGIT_SEGMENTS[currentSegmentIndex],
          x: point.x,
          y: point.y,
        },
      ])

      if (currentSegmentIndex < DIGIT_SEGMENTS.length - 1) {
        setCurrentSegmentIndex((index) => index + 1)
      } else if (currentDigit < TOTAL_DIGITS - 1) {
        setCurrentDigit((digit) => digit + 1)
        setCurrentSegmentIndex(0)
      } else {
        setMode('minus')
        setCurrentSegmentIndex(0)
      }
      return
    }

    if (mode === 'minus') {
      setMinusPoint({ segment: 'm', x: point.x, y: point.y })
      setMode('points')
      setCurrentSegmentIndex(0)
      return
    }

    if (mode === 'points') {
      setDecimalPoints((previous) => [
        ...previous,
        {
          segment: POINT_SEGMENTS[currentSegmentIndex],
          x: point.x,
          y: point.y,
        },
      ])

      if (currentSegmentIndex < POINT_SEGMENTS.length - 1) {
        setCurrentSegmentIndex((index) => index + 1)
      } else {
        setMode('done')
      }
    }
  }

  const handleSave = async () => {
    const digits = Array.from({ length: TOTAL_DIGITS }, () =>
      Object.fromEntries(DIGIT_SEGMENTS.map((segment) => [segment, [] as number[][]])),
    )

    digitPoints.forEach((point) => {
      if (point.digit === undefined) return
      digits[point.digit][point.segment].push([point.x, point.y])
    })

    const sortedRoi =
      roiPoints.length === 2
        ? {
            start_point: [
              Math.min(roiPoints[0][0], roiPoints[1][0]),
              Math.min(roiPoints[0][1], roiPoints[1][1]),
            ],
            end_point: [
              Math.max(roiPoints[0][0], roiPoints[1][0]),
              Math.max(roiPoints[0][1], roiPoints[1][1]),
            ],
          }
        : { start_point: [0, 0], end_point: [CANVAS_WIDTH, CANVAS_HEIGHT] }

    const newConfig = {
      num_digits: TOTAL_DIGITS,
      num_decimal_points: POINT_SEGMENTS.length,
      stable_frames_before_reading: 6,
      frame_spacing_between_readings: 4,
      read_burst: {
        interval_s: 0.2,
        count: 6,
      },
      digits,
      minus: {
        m: minusPoint ? [[minusPoint.x, minusPoint.y]] : [],
      },
      points: Object.fromEntries(
        POINT_SEGMENTS.map((segment) => {
          const point = decimalPoints.find((item) => item.segment === segment)
          return [segment, point ? [[point.x, point.y]] : []]
        }),
      ),
      roi: sortedRoi,
      stream: {
        enabled: true,
        method: 'udp',
        host: '239.0.0.1',
        port: 5000,
        fps: 5,
        quality: 80,
      },
    }

    try {
      await saveConfig(newConfig)
      alert(`Saved ${totalCollected} calibration points.`)
      onDone()
    } catch (e) {
      alert('Failed to save: ' + (e as Error).message)
    }
  }

  const handleClearAll = () => {
    setMode('roi')
    setRoiPoints([])
    setDigitPoints([])
    setMinusPoint(null)
    setDecimalPoints([])
    setCurrentDigit(0)
    setCurrentSegmentIndex(0)
  }

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        zIndex: 100,
      }}
    >
      <canvas
        ref={overlayCanvasRef}
        width={CANVAS_WIDTH}
        height={CANVAS_HEIGHT}
        onClick={handleCanvasClick}
        style={{
          position: 'absolute',
          inset: 0,
          cursor: mode === 'done' ? 'default' : 'crosshair',
          width: '100%',
          height: '100%',
        }}
      />

      {mode === 'done' && (
        <div
          style={{
            position: 'absolute',
            top: 20,
            right: 20,
            background: '#4ade80',
            color: '#000',
            padding: '10px 14px',
            borderRadius: '8px',
            fontWeight: 'bold',
            zIndex: 200,
          }}
        >
          Calibration COMPLETE
        </div>
      )}

      <div className="calibration-panel" style={{ zIndex: 101 }}>
        <h4>Calibration Mode</h4>

        <div className="calibration-info">
          <div className="calibration-info-item">
            <label>Phase</label>
            <div className="value">{mode}</div>
          </div>
          <div className="calibration-info-item">
            <label>Segment</label>
            <div className="value">{currentSegment}</div>
          </div>
          <div className="calibration-info-item">
            <label>Digit</label>
            <div className="value">{mode === 'digits' ? currentDigit + 1 : '-'}</div>
          </div>
          <div className="calibration-info-item">
            <label>Points</label>
            <div className="value">{totalCollected}</div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            className="btn btn-primary"
            onClick={handleSave}
            disabled={mode !== 'done'}
            style={{ flex: 1, minWidth: '100px' }}
          >
            Save Config
          </button>
          <button
            className="btn"
            onClick={handleClearAll}
            style={{ flex: 1, minWidth: '100px', background: '#666' }}
          >
            Clear All
          </button>
          <button
            className="btn"
            onClick={onDone}
            style={{ flex: 1, minWidth: '100px', background: '#666' }}
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  )
}
