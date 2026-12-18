import { useCallback, useEffect, useRef, useState } from 'react'
import * as api from './api.js'

const POLL_MS = 1500
const STORAGE_KEY = 'current-project'

/** Holds the current project and keeps it up to date while the server is working. */
export function useProject() {
  const [project, setProject] = useState(null)
  const [requestError, setRequestError] = useState(null)
  const lastSave = useRef(Promise.resolve(true))

  // After a page refresh, carry on with the same project.
  useEffect(() => {
    // A link like ?project=<id> opens that project; otherwise carry on with this tab's one.
    const linked = new URLSearchParams(window.location.search).get('project')
    if (linked) sessionStorage.setItem(STORAGE_KEY, linked)
    const id = linked ?? sessionStorage.getItem(STORAGE_KEY)
    if (!id) return
    api.getProject(id).then(setProject, (error) => {
      if (error.status === 404) sessionStorage.removeItem(STORAGE_KEY)
      else setRequestError(error.message)
    })
  }, [])

  const id = project?.id
  const busy = project?.busy ?? false

  useEffect(() => {
    if (!busy) return
    let active = true
    let timer
    const poll = async () => {
      try {
        const latest = await api.getProject(id)
        if (!active) return
        setProject(latest)
        setRequestError(null)
      } catch (error) {
        if (!active) return
        setRequestError(error.message)
        if (error.status === 404) {
          sessionStorage.removeItem(STORAGE_KEY)
          setProject(null)
          return
        }
      }
      timer = setTimeout(poll, POLL_MS)
    }
    timer = setTimeout(poll, POLL_MS)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [id, busy])

  const send = useCallback(async (action) => {
    try {
      const latest = await action()
      setProject(latest)
      setRequestError(null)
      return true
    } catch (error) {
      setRequestError(error.message)
      return false
    }
  }, [])

  const create = (details) =>
    send(async () => {
      const created = await api.createProject(details)
      sessionStorage.setItem(STORAGE_KEY, created.id)
      return created
    })

  const saveScene = (number, changes) => {
    const save = send(() => api.editScene(id, number, changes))
    lastSave.current = save
    return save
  }

  // Clicking a button right after typing saves the text first. Wait for that save, so the
  // video is never made from the old text.
  const afterSaving = async (action) => {
    const saved = await lastSave.current
    lastSave.current = Promise.resolve(true)
    if (!saved) return false
    return send(() => action(id))
  }

  return {
    project,
    requestError,
    create,
    saveScene,
    uploadClip: (number, file) => afterSaving((projectId) => api.uploadClip(projectId, number, file)),
    removeClip: (number) => afterSaving((projectId) => api.removeClip(projectId, number)),
    newPicture: (number) => afterSaving((projectId) => api.newPicture(projectId, number)),
    updateAssets: () => afterSaving(api.createAssets),
    render: () => afterSaving(api.renderVideo),
  }
}
