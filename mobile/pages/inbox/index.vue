<template>
  <view class="page">
    <!-- 顶部连接状态栏 -->
    <view class="top-bar">
      <view class="status-pill">
        <view class="dot" :class="wsConnected ? 'online' : 'offline'"></view>
        <text class="status-text">{{ currentMemberName }} · {{ wsConnected ? '实时推送已连接' : '重连中...' }}</text>
      </view>
    </view>

    <!-- 会话状态筛选 -->
    <view class="filter-tabs">
      <view
        v-for="tab in tabs"
        :key="tab.value"
        class="tab-item"
        :class="{ active: activeTab === tab.value }"
        @click="switchTab(tab.value)"
      >
        <text>{{ tab.label }}</text>
      </view>
    </view>

    <!-- 按闲鱼账号筛选 -->
    <scroll-view scroll-x class="account-strip" v-if="accounts.length > 0">
      <view
        class="acc-chip"
        :class="{ active: selectedAccountId === '' }"
        @click="selectAccount('')"
      >全部账号</view>
      <view
        v-for="acc in accounts"
        :key="acc.id"
        class="acc-chip"
        :class="{ active: selectedAccountId === acc.id }"
        @click="selectAccount(acc.id)"
      >
        {{ acc.nickname }}
      </view>
    </scroll-view>

    <!-- 消息列表 -->
    <view class="list-wrap">
      <view v-if="conversations.length === 0" class="empty-box">
        <text class="empty-title">暂无会话消息</text>
        <text class="empty-sub">在电脑端登录闲鱼消息中心后，新消息会自动同步到这里</text>
      </view>

      <view
        v-for="conv in conversations"
        :key="conv.id"
        class="conv-card"
        @click="openChat(conv)"
      >
        <view class="conv-header">
          <view class="conv-left">
            <text class="acc-tag">{{ conv.account_nickname || conv.account_id }}</text>
            <text class="buyer-name">{{ conv.buyer_name }}</text>
          </view>
          <text class="time-text">{{ formatTime(conv.last_message_at) }}</text>
        </view>

        <view class="item-line" v-if="conv.item_title">
          <text class="item-title">商品：{{ conv.item_title }}</text>
          <text class="item-price" v-if="conv.item_price">¥{{ conv.item_price }}</text>
        </view>

        <view class="conv-footer">
          <text class="last-msg">{{ conv.last_message }}</text>
          <view class="badges">
            <text
              class="claim-badge"
              :class="conv.claimed_by ? (conv.claimed_by === currentMemberId ? 'mine' : 'other') : 'free'"
            >
              {{ conv.claimed_by ? (conv.claimed_by === currentMemberId ? '我跟进' : `${conv.claimed_by_name}跟进`) : '待认领' }}
            </text>
            <view class="unread-badge" v-if="conv.unread_count > 0">{{ conv.unread_count }}</view>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow, onHide, onPullDownRefresh } from '@dcloudio/uni-app'
import { api } from '../../utils/api.js'
import { getCurrentMemberId } from '../../utils/config.js'
import { connectWS, getWsStatus, subscribeWS } from '../../utils/ws.js'

const tabs = [
  { label: '全部消息', value: 'all' },
  { label: '待认领池', value: 'unclaimed' },
  { label: '我跟进的', value: 'mine' }
]

const activeTab = ref('all')
const selectedAccountId = ref('')
const accounts = ref([])
const conversations = ref([])
const members = ref([])
const currentMemberId = ref(getCurrentMemberId())
const currentMemberName = ref('客服')
const wsConnected = ref(getWsStatus())

let unsubscribe = null

function formatTime(str) {
  if (!str) return ''
  return str.slice(11, 16)
}

async function loadAll() {
  currentMemberId.value = getCurrentMemberId()
  try {
    const [accRes, memRes] = await Promise.all([api.listAccounts(), api.listMembers()])
    accounts.value = accRes.items || []
    members.value = memRes.items || []
    const me = members.value.find((m) => m.id === currentMemberId.value)
    currentMemberName.value = me ? me.name : currentMemberId.value
    await loadConversations()
  } catch (err) {
    uni.showToast({ title: err.message || '加载失败', icon: 'none' })
  } finally {
    uni.stopPullDownRefresh()
  }
}

async function loadConversations() {
  const params = []
  if (selectedAccountId.value) params.push(`account_id=${encodeURIComponent(selectedAccountId.value)}`)
  if (activeTab.value === 'unclaimed') params.push('status=unclaimed')
  if (activeTab.value === 'mine') params.push(`claimed_by=${encodeURIComponent(currentMemberId.value)}`)
  const res = await api.listConversations(params.join('&'))
  conversations.value = res.items || []
}

function switchTab(val) {
  activeTab.value = val
  loadConversations()
}

function selectAccount(accId) {
  selectedAccountId.value = accId
  loadConversations()
}

function openChat(conv) {
  uni.navigateTo({
    url: `/pages/chat/index?convId=${encodeURIComponent(conv.id)}`
  })
}

async function simulateIncoming() {
  try {
    await api.simulateMessage(selectedAccountId.value ? { account_id: selectedAccountId.value } : {})
    uni.showToast({ title: '已触发模拟新消息', icon: 'none' })
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
  }
}

onShow(() => {
  currentMemberId.value = getCurrentMemberId()
  connectWS(currentMemberId.value)
  wsConnected.value = getWsStatus()
  loadAll()

  unsubscribe = subscribeWS((payload) => {
    if (payload.event === '_ws_status') {
      wsConnected.value = payload.connected
      return
    }
    if (payload.event === 'new_message' || payload.event === 'conversation_updated') {
      loadConversations()
    }
    if (payload.event === 'account_status' && payload.account && payload.account.status !== 'online') {
      uni.showModal({
        title: '账号掉线告警',
        content: `闲鱼账号【${payload.account.nickname}】状态变为 ${payload.account.status}，请及时重新授权！`,
        showCancel: false
      })
    }
  })
})

onHide(() => {
  if (unsubscribe) {
    unsubscribe()
    unsubscribe = null
  }
})

onPullDownRefresh(() => {
  loadAll()
})
</script>

<style scoped>
.page {
  padding-bottom: 30rpx;
}
.top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20rpx 24rpx;
  background: #ffffff;
  border-bottom: 1rpx solid #ebedf0;
}
.status-pill {
  display: flex;
  align-items: center;
}
.dot {
  width: 16rpx;
  height: 16rpx;
  border-radius: 50%;
  margin-right: 12rpx;
}
.dot.online {
  background: #00b42a;
}
.dot.offline {
  background: #f54a45;
}
.status-text {
  font-size: 26rpx;
  font-weight: 600;
}
.sim-btn {
  margin: 0;
  background: #ffda00;
  color: #111111;
  font-weight: 600;
  border-radius: 30rpx;
}
.filter-tabs {
  display: flex;
  background: #ffffff;
  padding: 12rpx 24rpx 0;
}
.tab-item {
  flex: 1;
  text-align: center;
  padding: 18rpx 0;
  color: #646a73;
  font-size: 28rpx;
  border-bottom: 4rpx solid transparent;
}
.tab-item.active {
  color: #111111;
  font-weight: 700;
  border-bottom-color: #ffda00;
}
.account-strip {
  white-space: nowrap;
  padding: 18rpx 24rpx 8rpx;
}
.acc-chip {
  display: inline-block;
  padding: 10rpx 24rpx;
  margin-right: 16rpx;
  border-radius: 30rpx;
  background: #ffffff;
  color: #646a73;
  font-size: 24rpx;
}
.acc-chip.active {
  background: #1f2329;
  color: #ffda00;
  font-weight: 600;
}
.list-wrap {
  padding: 16rpx 24rpx;
}
.empty-box {
  text-align: center;
  padding: 120rpx 40rpx;
  color: #8f959e;
}
.empty-title {
  display: block;
  font-size: 32rpx;
  font-weight: 600;
  margin-bottom: 12rpx;
}
.empty-sub {
  font-size: 24rpx;
}
.conv-card {
  background: #ffffff;
  border-radius: 20rpx;
  padding: 24rpx;
  margin-bottom: 20rpx;
  box-shadow: 0 4rpx 16rpx rgba(0, 0, 0, 0.04);
}
.conv-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12rpx;
}
.conv-left {
  display: flex;
  align-items: center;
}
.acc-tag {
  background: #fff7cc;
  color: #8c6200;
  font-size: 22rpx;
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
  margin-right: 12rpx;
}
.buyer-name {
  font-size: 30rpx;
  font-weight: 700;
}
.time-text {
  font-size: 22rpx;
  color: #8f959e;
}
.item-line {
  display: flex;
  justify-content: space-between;
  background: #f7f8fa;
  padding: 10rpx 16rpx;
  border-radius: 10rpx;
  margin-bottom: 14rpx;
  font-size: 24rpx;
  color: #4e5969;
}
.item-price {
  color: #f54a45;
  font-weight: 700;
}
.conv-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.last-msg {
  flex: 1;
  color: #646a73;
  font-size: 26rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-right: 16rpx;
}
.badges {
  display: flex;
  align-items: center;
}
.claim-badge {
  font-size: 22rpx;
  padding: 4rpx 14rpx;
  border-radius: 20rpx;
  margin-right: 10rpx;
}
.claim-badge.free {
  background: #fff0f0;
  color: #f54a45;
  font-weight: 600;
}
.claim-badge.mine {
  background: #e8ffea;
  color: #00b42a;
}
.claim-badge.other {
  background: #f2f3f5;
  color: #86909c;
}
.unread-badge {
  min-width: 36rpx;
  height: 36rpx;
  line-height: 36rpx;
  text-align: center;
  border-radius: 18rpx;
  background: #f54a45;
  color: #ffffff;
  font-size: 22rpx;
  padding: 0 8rpx;
}
</style>
