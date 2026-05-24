import { create } from 'zustand'

interface State {
  threshold: number
  fps: number
  reading: string
  calibrated: boolean
  config: any
}

interface StoreState {
  state: State
  fetchState: () => Promise<void>
  setThreshold: (value: number) => Promise<void>
  setFps: (fps: number) => Promise<void>
  saveConfig: (config: any) => Promise<void>
}

export const useStore = create<StoreState>((set) => ({
  state: {
    threshold: 100,
    fps: 5,
    reading: '...',
    calibrated: false,
    config: {},
  },

  fetchState: async () => {
    try {
      const res = await fetch('/api/state')
      if (res.ok) {
        const data = await res.json()
        set((state) => ({
          state: {
            ...state.state,
            ...data,
          },
        }))
      }
    } catch (e) {
      console.error('Failed to fetch state:', e)
    }
  },

  setThreshold: async (threshold: number) => {
    try {
      const res = await fetch('/api/threshold', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ threshold }),
      })
      if (res.ok) {
        set((state) => ({
          state: { ...state.state, threshold },
        }))
      }
    } catch (e) {
      console.error('Failed to set threshold:', e)
    }
  },

  setFps: async (fps: number) => {
    try {
      const res = await fetch('/api/fps', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fps }),
      })
      if (res.ok) {
        set((state) => ({
          state: { ...state.state, fps },
        }))
      }
    } catch (e) {
      console.error('Failed to set FPS:', e)
    }
  },

  saveConfig: async (config: any) => {
    try {
      const res = await fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
      })
      if (res.ok) {
        set((state) => ({
          state: { ...state.state, config, calibrated: true },
        }))
      }
    } catch (e) {
      console.error('Failed to save config:', e)
      throw e
    }
  },
}))
