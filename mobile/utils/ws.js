import { getWsBaseUrl } from './config.js'

let socketTask = null
let heartbeatTimer = null
let reconnectTimer = null
let currentMember = ''
let isConnected = false
const listeners = new Set()

function notifyListeners(payload) {
  listeners.forEach((fn) => {
    try {
      fn(payload)
    } catch (e) {
      console.error('WS listener error:', e)
    }
  })
}

export function getWsStatus() {
  return isConnected
}

export function subscribeWS(handler) {
  listeners.add(handler)
  return () => listeners.delete(handler)
}

export function disconnectWS() {
  clearInterval(heartbeatTimer)
  clearTimeout(reconnectTimer)
  heartbeatTimer = null
  reconnectTimer = null
  isConnected = false
  if (socketTask) {
    try {
      socketTask.close({})
    } catch (_) {}
    socketTask = null
  }
  notifyListeners({ event: '_ws_status', connected: false })
}

export function connectWS(memberId) {
  if (!memberId) return
  if (socketTask && isConnected && currentMember === memberId) return

  disconnectWS()
  currentMember = memberId
  const url = `${getWsBaseUrl()}/ws/${encodeURIComponent(memberId)}`

  socketTask = uni.connectSocket({
    url,
    complete: () => {}
  })

  socketTask.onOpen(() => {
    isConnected = true
    notifyListeners({ event: '_ws_status', connected: true })
    heartbeatTimer = setInterval(() => {
      if (socketTask && isConnected) {
        socketTask.send({ data: 'ping' })
      }
    }, 20000)
  })

  socketTask.onMessage((res) => {
    try {
      const payload = JSON.parse(res.data)
      if (payload.event === 'new_message' && payload.message && payload.message.sender_type === 'buyer') {
        // 收到买家新消息时震动提醒
        uni.vibrateShort({ fail: () => {} })
      }
      notifyListeners(payload)
    } catch (_) {}
  })

  socketTask.onClose(() => {
    isConnected = false
    clearInterval(heartbeatTimer)
    notifyListeners({ event: '_ws_status', connected: false })
    scheduleReconnect()
  })

  socketTask.onError(() => {
    isConnected = false
    clearInterval(heartbeatTimer)
    notifyListeners({ event: '_ws_status', connected: false })
    scheduleReconnect()
  })
}

function scheduleReconnect() {
  if (reconnectTimer || !currentMember) return
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null
    connectWS(currentMember)
  }, 4000)
}
