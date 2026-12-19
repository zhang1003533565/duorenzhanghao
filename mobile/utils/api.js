import { getServerUrl } from './config.js'

export function request(path, options = {}) {
  const { method = 'GET', data = null } = options
  return new Promise((resolve, reject) => {
    uni.request({
      url: `${getServerUrl()}${path}`,
      method,
      data,
      header: {
        'Content-Type': 'application/json'
      },
      timeout: 10000,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
        } else {
          const msg = (res.data && res.data.detail) || `请求失败 (${res.statusCode})`
          reject(new Error(msg))
        }
      },
      fail(err) {
        reject(new Error(err.errMsg || '网络连接失败，请检查服务器地址'))
      }
    })
  })
}

export const api = {
  health: () => request('/api/health'),
  listMembers: () => request('/api/members'),
  createMember: (payload) => request('/api/members', { method: 'POST', data: payload }),

  listAccounts: () => request('/api/accounts'),
  createAccount: (payload) => request('/api/accounts', { method: 'POST', data: payload }),
  updateAccountStatus: (id, status, reason = '') =>
    request(`/api/accounts/${id}/status`, { method: 'PATCH', data: { status, reason } }),
  deleteAccount: (id) => request(`/api/accounts/${id}`, { method: 'DELETE' }),

  listConversations: (query = '') => request(`/api/conversations${query ? `?${query}` : ''}`),
  getMessages: (convId, requestSync = false) =>
    request(`/api/conversations/${convId}/messages?request_sync=${requestSync}`),
  claimConversation: (convId, memberId) =>
    request(`/api/conversations/${convId}/claim`, { method: 'POST', data: { member_id: memberId } }),
  transferConversation: (convId, fromMemberId, toMemberId) =>
    request(`/api/conversations/${convId}/transfer`, {
      method: 'POST',
      data: { from_member_id: fromMemberId, to_member_id: toMemberId }
    }),
  releaseConversation: (convId, memberId) =>
    request(`/api/conversations/${convId}/release`, { method: 'POST', data: { member_id: memberId } }),
  replyConversation: (convId, payload) =>
    request(`/api/conversations/${convId}/reply`, { method: 'POST', data: payload }),

  listQuickReplies: () => request('/api/quick-replies'),
  simulateMessage: (payload = {}) =>
    request('/api/mock/simulate', { method: 'POST', data: payload })
}
