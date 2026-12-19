<template>
  <view class="page">
    <view class="card">
      <text class="section-title">服务器地址配置</text>
      <text class="hint">真机调试或团队成员连接时，填入你部署后端的公网或局域网地址</text>
      <input class="input" v-model="serverUrl" placeholder="http://192.168.1.100:8000" />
      <button class="primary-btn" @click="saveServer">保存并重连</button>
    </view>

    <view class="card">
      <text class="section-title">切换当前接单成员（模拟多人手机）</text>
      <view
        v-for="m in members"
        :key="m.id"
        class="member-row"
        :class="{ active: m.id === currentMemberId }"
        @click="switchMember(m.id)"
      >
        <view class="member-left">
          <text class="avatar">{{ m.avatar }}</text>
          <text class="name">{{ m.name }}</text>
        </view>
        <view class="member-right">
          <text class="online-tag" :class="m.online ? 'on' : 'off'">
            {{ m.online ? '在线' : '离线' }}
          </text>
          <text v-if="m.id === currentMemberId" class="cur-tag">当前</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { api } from '../../utils/api.js'
import {
  getCurrentMemberId,
  getServerUrl,
  setCurrentMemberId,
  setServerUrl
} from '../../utils/config.js'
import { connectWS } from '../../utils/ws.js'

const serverUrl = ref(getServerUrl())
const currentMemberId = ref(getCurrentMemberId())
const members = ref([])

async function loadMembers() {
  try {
    const res = await api.listMembers()
    members.value = res.items || []
  } catch (err) {
    uni.showToast({ title: err.message, icon: 'none' })
  }
}

function saveServer() {
  setServerUrl(serverUrl.value)
  connectWS(currentMemberId.value)
  uni.showToast({ title: '已保存并重新连接', icon: 'success' })
  loadMembers()
}

function switchMember(id) {
  currentMemberId.value = id
  setCurrentMemberId(id)
  connectWS(id)
  uni.showToast({ title: '已切换成员身份', icon: 'success' })
  setTimeout(() => loadMembers(), 300)
}

onShow(() => {
  serverUrl.value = getServerUrl()
  currentMemberId.value = getCurrentMemberId()
  loadMembers()
})
</script>

<style scoped>
.page {
  padding: 24rpx;
}
.card {
  background: #ffffff;
  border-radius: 18rpx;
  padding: 24rpx;
  margin-bottom: 24rpx;
}
.section-title {
  display: block;
  font-size: 30rpx;
  font-weight: 700;
  margin-bottom: 10rpx;
}
.hint {
  display: block;
  font-size: 24rpx;
  color: #8f959e;
  margin-bottom: 16rpx;
}
.input {
  background: #f5f6f8;
  height: 76rpx;
  padding: 0 20rpx;
  border-radius: 12rpx;
  margin-bottom: 18rpx;
  font-size: 26rpx;
}
.primary-btn {
  background: #ffda00;
  color: #111111;
  font-size: 28rpx;
  font-weight: 600;
}
.member-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20rpx 16rpx;
  border-radius: 12rpx;
  margin-top: 12rpx;
  background: #f7f8fa;
}
.member-row.active {
  background: #fff9d6;
  border: 2rpx solid #ffda00;
}
.member-left {
  display: flex;
  align-items: center;
}
.avatar {
  margin-right: 14rpx;
  font-size: 34rpx;
}
.name {
  font-size: 28rpx;
  font-weight: 600;
}
.member-right {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.online-tag {
  font-size: 22rpx;
  padding: 4rpx 12rpx;
  border-radius: 16rpx;
}
.online-tag.on {
  background: #e8ffea;
  color: #00b42a;
}
.online-tag.off {
  background: #e5e6eb;
  color: #86909c;
}
.cur-tag {
  font-size: 22rpx;
  color: #8c6200;
  font-weight: 700;
}
</style>
