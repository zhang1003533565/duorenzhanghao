<template>
  <view class="chat-page">
    <!-- 顶部商品与协同锁栏 -->
    <view class="context-bar" v-if="conversation">
      <view class="item-row">
        <view class="item-meta">
          <text class="acc-label">{{ conversation.account_nickname }}</text>
          <text class="item-name">{{ conversation.item_title || '未关联商品' }}</text>
        </view>
        <text class="price" v-if="conversation.item_price">¥{{ conversation.item_price }}</text>
      </view>

      <view class="collab-row">
        <text class="owner-info">
          当前状态：{{ ownerLabel }}
        </text>
        <view class="collab-actions">
          <button
            v-if="!conversation.claimed_by"
            size="mini"
            class="btn-claim"
            @click="handleClaim"
          >抢单认领</button>
          <template v-else-if="conversation.claimed_by === currentMemberId">
            <button size="mini" class="btn-sub" @click="handleTransfer">转交</button>
            <button size="mini" class="btn-sub" @click="handleRelease">释放</button>
          </template>
        </view>
      </view>
    </view>

    <!-- 消息流 -->
    <scroll-view scroll-y class="msg-list" :scroll-into-view="bottomAnchor">
      <view
        v-for="msg in messages"
        :key="msg.id"
        class="msg-row"
        :class="msg.sender_type"
      >
        <view v-if="msg.sender_type === 'system'" class="sys-tip">
          <text>{{ msg.content }}</text>
        </view>
        <view v-else class="bubble-wrap">
          <text class="sender-label">{{ msg.sender_name }} · {{ formatTime(msg.created_at) }}</text>
          <view class="bubble" :class="msg.sender_type">
            <text selectable>{{ msg.content }}</text>
          </view>
        </view>
      </view>
      <view id="msg-bottom" style="height: 20rpx;"></view>
    </scroll-view>

    <!-- 快捷话术抽屉 -->
    <view class="quick-panel" v-if="showQuickReplies">
      <view class="quick-title">快捷话术（点击填入）</view>
      <view
        v-for="qr in quickReplies"
        :key="qr.id"
        class="quick-item"
        @click="useQuickReply(qr.content)"
      >
        <text class="qr-name">{{ qr.title }}</text>
        <text class="qr-text">{{ qr.content }}</text>
      </view>
    </view>

    <!-- 底部回复栏 -->
    <view class="input-bar">
      <view v-if="lockedByOther" class="locked-banner">
        该会话正由【{{ conversation.claimed_by_name }}】跟进中，已锁定防重复回复
      </view>
      <template v-else>
        <button class="qr-toggle" size="mini" @click="showQuickReplies = !showQuickReplies">话术</button>
        <input
          class="msg-input"
          v-model="draft"
          placeholder="输入回复内容（未认领时发送将自动认领）"
          confirm-type="send"
          @confirm="sendReply"
        />
        <button class="send-btn" size="mini" @click="sendReply">发送</button>
      </template>
    </view>
  </view>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { onLoad, onUnload } from '@dcloudio/uni-app'
import { api } from '../../utils/api.js'
import { getCurrentMemberId } from '../../utils/config.js'
import { subscribeWS } from '../../utils/ws.js'

const convId = ref('')
const currentMemberId = ref(getCurrentMemberId())
const conversation = ref(null)
const messages = ref([])
const quickReplies = ref([])
const members = ref([])
const draft = ref('')
const showQuickReplies = ref(false)
const bottomAnchor = ref('')

let unsubscribe = null

const lockedByOther = computed(() => {
  return Boolean(
    conversation.value &&
      conversation.value.claimed_by &&
      conversation.value.claimed_by !== currentMemberId.value
  )
})

const ownerLabel = computed(() => {
  if (!conversation.value) return ''
  if (!conversation.value.claimed_by) return '待认领（所有人可见）'
  if (conversation.value.claimed_by === currentMemberId.value) return '我已认领'
  return `${conversation.value.claimed_by_name || conversation.value.claimed_by} 跟进中`
})

function formatTime(str) {
  return str ? str.slice(11, 16) : ''
}

function scrollToBottom() {
  bottomAnchor.value = ''
  nextTick(() => {
    bottomAnchor.value = 'msg-bottom'
  })
}

async function loadData(requestSync = false) {
  try {
    const [msgRes, qrRes, memRes] = await Promise.all([
      api.getMessages(convId.value, requestSync),
      api.listQuickReplies(),
      api.listMembers()
    ])
    conversation.value = msgRes.conversation
    messages.value = msgRes.messages || []
    quickReplies.value = qrRes.items || []
    members.value = memRes.items || []
    if (conversation.value) {
      uni.setNavigationBarTitle({ title: conversation.value.buyer_name })
    }
    scrollToBottom()
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
  }
}

async function handleClaim() {
  try {
    const res = await api.claimConversation(convId.value, currentMemberId.value)
    conversation.value = res.conversation
    uni.showToast({ title: '认领成功', icon: 'success' })
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
    loadData()
  }
}

async function handleRelease() {
  try {
    const res = await api.releaseConversation(convId.value, currentMemberId.value)
    conversation.value = res.conversation
    uni.showToast({ title: '已释放回抢单池', icon: 'none' })
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
  }
}

function handleTransfer() {
  const others = members.value.filter((m) => m.id !== currentMemberId.value)
  if (others.length === 0) {
    uni.showToast({ title: '暂无其他团队成员', icon: 'none' })
    return
  }
  uni.showActionSheet({
    itemList: others.map((m) => `${m.avatar} ${m.name}`),
    success: async (res) => {
      const target = others[res.tapIndex]
      try {
        const ret = await api.transferConversation(convId.value, currentMemberId.value, target.id)
        conversation.value = ret.conversation
        uni.showToast({ title: `已转交给 ${target.name}`, icon: 'success' })
        loadData()
      } catch (err) {
        uni.showToast({ title: err.message, icon: 'none' })
      }
    }
  })
}

function useQuickReply(content) {
  draft.value = content
  showQuickReplies.value = false
}

async function sendReply() {
  const text = draft.value.trim()
  if (!text) return
  draft.value = ''
  try {
    const res = await api.replyConversation(convId.value, {
      member_id: currentMemberId.value,
      content: text,
      msg_type: 'text'
    })
    conversation.value = res.conversation
    // 防止 WS 重复插入
    if (!messages.value.some((m) => m.id === res.message.id)) {
      messages.value.push(res.message)
      scrollToBottom()
    }
  } catch (err) {
    draft.value = text
    uni.showToast({ title: err.message, icon: 'none' })
    loadData()
  }
}

onLoad((opts) => {
  convId.value = decodeURIComponent(opts.convId || '')
  currentMemberId.value = getCurrentMemberId()
  loadData(true)

  unsubscribe = subscribeWS((payload) => {
    if (payload.event === 'new_message' && payload.conversation && payload.conversation.id === convId.value) {
      conversation.value = payload.conversation
      if (payload.message && !messages.value.some((m) => m.id === payload.message.id)) {
        messages.value.push(payload.message)
        scrollToBottom()
      }
    }
    if (payload.event === 'conversation_updated' && payload.conversation && payload.conversation.id === convId.value) {
      conversation.value = payload.conversation
      loadData(false)
    }
  })
})

onUnload(() => {
  if (unsubscribe) {
    unsubscribe()
    unsubscribe = null
  }
})
</script>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  height: 100vh;
}
.context-bar {
  background: #ffffff;
  padding: 20rpx 24rpx;
  border-bottom: 1rpx solid #ebedf0;
}
.item-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14rpx;
}
.item-meta {
  display: flex;
  align-items: center;
  flex: 1;
}
.acc-label {
  background: #fff7cc;
  color: #8c6200;
  font-size: 22rpx;
  padding: 4rpx 10rpx;
  border-radius: 6rpx;
  margin-right: 12rpx;
}
.item-name {
  font-size: 26rpx;
  font-weight: 600;
  color: #1f2329;
}
.price {
  color: #f54a45;
  font-weight: 700;
  font-size: 28rpx;
}
.collab-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.owner-info {
  font-size: 24rpx;
  color: #646a73;
}
.collab-actions {
  display: flex;
  gap: 12rpx;
}
.btn-claim {
  margin: 0;
  background: #ffda00;
  color: #111111;
  font-weight: 600;
}
.btn-sub {
  margin: 0;
  background: #f2f3f5;
  color: #1f2329;
}
.msg-list {
  flex: 1;
  padding: 20rpx 24rpx;
  box-sizing: border-box;
  overflow-y: auto;
  background: #ffffff;
}
.msg-row {
  margin-bottom: 24rpx;
  display: flex;
}
.msg-row.agent {
  justify-content: flex-end;
}
.msg-row.system {
  justify-content: center;
}
.sys-tip {
  background: #f2f3f5;
  color: #646a73;
  font-size: 22rpx;
  padding: 6rpx 18rpx;
  border-radius: 20rpx;
}
.bubble-wrap {
  max-width: 78%;
  display: flex;
  flex-direction: column;
}
.msg-row.agent .bubble-wrap {
  align-items: flex-end;
}
.sender-label {
  font-size: 22rpx;
  color: #9aa1ad;
  margin-bottom: 8rpx;
}
.bubble {
  padding: 18rpx 24rpx;
  font-size: 28rpx;
  line-height: 1.5;
  word-break: break-all;
}
.bubble.buyer {
  background: #f2f3f5;
  color: #1f2329;
  border-radius: 8rpx 24rpx 24rpx 24rpx;
}
.bubble.agent {
  background: #ffe60f;
  color: #111111;
  border-radius: 24rpx 8rpx 24rpx 24rpx;
}
.quick-panel {
  background: #ffffff;
  border-top: 1rpx solid #ebedf0;
  max-height: 360rpx;
  overflow-y: auto;
  padding: 16rpx 24rpx;
}
.quick-title {
  font-size: 24rpx;
  color: #8f959e;
  margin-bottom: 12rpx;
}
.quick-item {
  padding: 14rpx 0;
  border-bottom: 1rpx solid #f2f3f5;
}
.qr-name {
  display: block;
  font-size: 26rpx;
  font-weight: 600;
  margin-bottom: 4rpx;
}
.qr-text {
  font-size: 24rpx;
  color: #646a73;
}
.input-bar {
  display: flex;
  align-items: center;
  padding: 16rpx 20rpx;
  background: #ffffff;
  border-top: 1rpx solid #ebedf0;
  gap: 12rpx;
}
.locked-banner {
  flex: 1;
  text-align: center;
  padding: 16rpx;
  background: #f2f3f5;
  color: #86909c;
  border-radius: 12rpx;
  font-size: 24rpx;
}
.qr-toggle {
  margin: 0;
  background: #f2f3f5;
  color: #1f2329;
}
.msg-input {
  flex: 1;
  background: #f5f6f8;
  height: 70rpx;
  padding: 0 20rpx;
  border-radius: 12rpx;
  font-size: 28rpx;
}
.send-btn {
  margin: 0;
  background: #1f2329;
  color: #ffda00;
  font-weight: 600;
}
</style>
