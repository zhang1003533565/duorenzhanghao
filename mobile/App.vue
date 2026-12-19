<script>
import { connectWS } from './utils/ws.js'
import { getCurrentMemberId } from './utils/config.js'

export default {
  onLaunch() {
    connectWS(getCurrentMemberId())
  },
  onShow() {
    connectWS(getCurrentMemberId())
  }
}
</script>

<style>
page {
  background-color: #f5f6f8;
  color: #1f2329;
  font-size: 28rpx;
  font-family: -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Helvetica Neue', sans-serif;
}
</style>
