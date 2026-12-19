const SERVER_KEY = 'xianyu_hub_server_url'
const MEMBER_KEY = 'xianyu_hub_member_id'

// 真机调试时请在“我的设置”页改成你电脑或云服务器的局域网/公网 IP，例如 http://192.168.1.100:8000
const DEFAULT_SERVER = 'http://127.0.0.1:8000'
const DEFAULT_MEMBER = 'm_agent1'

export function getServerUrl() {
  return (uni.getStorageSync(SERVER_KEY) || DEFAULT_SERVER).replace(/\/+$/, '')
}

export function setServerUrl(url) {
  uni.setStorageSync(SERVER_KEY, (url || DEFAULT_SERVER).trim().replace(/\/+$/, ''))
}

export function getWsBaseUrl() {
  const httpUrl = getServerUrl()
  return httpUrl.replace(/^https:/, 'wss:').replace(/^http:/, 'ws:')
}

export function getCurrentMemberId() {
  return uni.getStorageSync(MEMBER_KEY) || DEFAULT_MEMBER
}

export function setCurrentMemberId(memberId) {
  uni.setStorageSync(MEMBER_KEY, memberId || DEFAULT_MEMBER)
}
