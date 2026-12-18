// Every request to the backend goes through this file.

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

async function request(path, { method = 'GET', body } = {}) {
  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body && { 'Content-Type': 'application/json' },
      body: body && JSON.stringify(body),
    })
  } catch {
    throw new ApiError("Can't reach the server. Check that the backend is running.")
  }

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    // FastAPI sends a plain message for our own errors and a list for invalid input.
    // Without either, the reply came from the proxy because the backend is not running.
    let message = "Can't reach the server. Check that the backend is running."
    if (typeof data?.detail === 'string') message = data.detail
    else if (data) message = 'Please check what you entered and try again.'
    throw new ApiError(message, response.status)
  }
  return data
}

export const getHealth = () => request('/health')
export const getVoices = () => request('/voices')
export const getProject = (id) => request(`/projects/${id}`)
export const createProject = (body) => request('/projects', { method: 'POST', body })
export const editScene = (id, number, body) =>
  request(`/projects/${id}/scenes/${number}`, { method: 'PATCH', body })
export const newPicture = (id, number) =>
  request(`/projects/${id}/scenes/${number}/new-picture`, { method: 'POST' })
export const createAssets = (id) => request(`/projects/${id}/assets`, { method: 'POST' })
export const renderVideo = (id) => request(`/projects/${id}/render`, { method: 'POST' })
export const downloadUrl = (id) => `/api/projects/${id}/video`
