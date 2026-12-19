<template>
  <view class="page">
    <view class="header-bar">
      <text class="title">已挂载闲鱼账号 ({{ accounts.length }})</text>
      <button size="mini" class="add-btn" @click="showAdd = !showAdd">
        {{ showAdd ? '取消' : '+ 添加账号' }}
      </button>
    </view>

    <!-- 添加账号表单 -->
    <view class="form-card" v-if="showAdd">
      <input class="field" v-model="form.nickname" placeholder="账号备注名（如：闲鱼三号-设计）" />
      <input class="field" v-model="form.remark" placeholder="业务说明（可选）" />
      <button class="submit-btn" @click="submitAccount">确认添加</button>
    </view>

    <!-- 账号卡片列表 -->
    <view class="acc-list">
      <view v-for="acc in accounts" :key="acc.id" class="acc-card">
        <view class="acc-top">
          <view>
            <text class="acc-name">{{ acc.nickname }}</text>
          </view>
          <text class="status-tag" :class="acc.status">{{ statusLabel(acc.status) }}</text>
        </view>
        <text class="remark" v-if="acc.remark">{{ acc.remark }}</text>
        <view class="acc-actions">
          <button size="mini" class="act-btn danger" @click="removeAccount(acc)">移除</button>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import { api } from '../../utils/api.js'
import { getServerUrl } from '../../utils/config.js'

const accounts = ref([])
const showAdd = ref(false)
const form = ref({
  nickname: '',
  channel_type: 'desktop_sync',
  remark: ''
})

function statusLabel(s) {
  if (s === 'online') return '在线同步'
  if (s === 'auth_expired') return '授权过期'
  return '已离线'
}

async function loadAccounts() {
  try {
    const res = await api.listAccounts()
    accounts.value = res.items || []
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
  } finally {
    uni.stopPullDownRefresh()
  }
}

async function submitAccount() {
  if (!form.value.nickname.trim()) {
    uni.showToast({ title: '请填写账号名称', icon: 'none' })
    return
  }
  try {
    await api.createAccount(form.value)
    showAdd.value = false
    form.value = { nickname: '', channel_type: 'mock', app_key: '', remark: '' }
    channelIdx.value = 0
    uni.showToast({ title: '添加成功', icon: 'success' })
    loadAccounts()
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
  }
}

function copyWebhook(acc) {
  const fullUrl = `${getServerUrl()}/api/webhooks/${acc.channel_type}/${acc.id}`
  uni.setClipboardData({
    data: fullUrl,
    success: () => uni.showToast({ title: '已复制 Webhook 地址', icon: 'none' })
  })
}

async function toggleStatus(acc) {
  const next = acc.status === 'online' ? 'auth_expired' : 'online'
  const reason = next === 'online' ? '' : '登录凭证已过期，请重新扫码授权'
  try {
    await api.updateAccountStatus(acc.id, next, reason)
    loadAccounts()
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
  }
}

function removeAccount(acc) {
  uni.showModal({
    title: '确认移除',
    content: `确定移除【${acc.nickname}】及其会话记录吗？`,
    success: async (res) => {
      if (!res.confirm) return
      try {
        await api.deleteAccount(acc.id)
        loadAccounts()
      } catch (err) {
        uni.showToast({ title: err.message, icon: 'none' })
      }
    }
  })
}

onShow(() => loadAccounts())
onPullDownRefresh(() => loadAccounts())
</script>

<style scoped>
.page {
  padding: 24rpx;
}
.header-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20rpx;
}
.title {
  font-size: 32rpx;
  font-weight: 700;
}
.add-btn {
  margin: 0;
  background: #ffda00;
  color: #111111;
  font-weight: 600;
}
.form-card {
  background: #ffffff;
  border-radius: 18rpx;
  padding: 24rpx;
  margin-bottom: 24rpx;
}
.field {
  background: #f5f6f8;
  height: 76rpx;
  line-height: 76rpx;
  padding: 0 20rpx;
  border-radius: 12rpx;
  margin-bottom: 16rpx;
  font-size: 26rpx;
}
.picker-field {
  color: #1f2329;
}
.submit-btn {
  background: #1f2329;
  color: #ffda00;
  font-size: 28rpx;
  font-weight: 600;
}
.acc-card {
  background: #ffffff;
  border-radius: 18rpx;
  padding: 24rpx;
  margin-bottom: 20rpx;
}
.acc-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10rpx;
}
.acc-name {
  font-size: 30rpx;
  font-weight: 700;
  margin-right: 12rpx;
}
.channel-tag {
  font-size: 22rpx;
  background: #f2f3f5;
  color: #4e5969;
  padding: 4rpx 10rpx;
  border-radius: 8rpx;
}
.status-tag {
  font-size: 22rpx;
  padding: 4rpx 14rpx;
  border-radius: 20rpx;
}
.status-tag.online {
  background: #e8ffea;
  color: #00b42a;
}
.status-tag.auth_expired,
.status-tag.offline {
  background: #fff0f0;
  color: #f54a45;
}
.remark {
  display: block;
  font-size: 24rpx;
  color: #646a73;
  margin-bottom: 10rpx;
}
.webhook-line {
  display: block;
  font-size: 22rpx;
  color: #3370ff;
  background: #f0f5ff;
  padding: 10rpx 14rpx;
  border-radius: 8rpx;
  margin-bottom: 16rpx;
  word-break: break-all;
}
.acc-actions {
  display: flex;
  gap: 16rpx;
}
.act-btn {
  margin: 0;
  background: #f2f3f5;
  color: #1f2329;
}
.act-btn.danger {
  color: #f54a45;
}
</style>
