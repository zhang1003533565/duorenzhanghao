const { app, BrowserWindow, ipcMain, session } = require('electron')
const fs = require('fs')
const path = require('path')

const CONFIG_PATH = path.join(app.getPath('userData'), 'xianyu_slots.json')

// 按当前操作系统自动选择标准桌面 Chrome UA（支持 Windows / macOS / Linux）
const CHROME_UA =
  process.platform === 'win32'
    ? 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
    : process.platform === 'linux'
      ? 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
      : 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

const DEFAULT_CONFIG = {
  hubUrl: 'http://127.0.0.1:8000',
  slots: [
    { id: 'slot_1', accountId: 'acc_01', name: '闲鱼一号-主力', partition: 'persist:xy_slot_1', url: 'https://www.goofish.com/im' },
    { id: 'slot_2', accountId: 'acc_02', name: '闲鱼二号-备用', partition: 'persist:xy_slot_2', url: 'https://www.goofish.com/im' }
  ]
}

function readConfig() {
  try {
    if (fs.existsSync(CONFIG_PATH)) {
      return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf-8'))
    }
  } catch (_) {}
  return DEFAULT_CONFIG
}

function writeConfig(cfg) {
  fs.writeFileSync(CONFIG_PATH, JSON.stringify(cfg, null, 2), 'utf-8')
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1460,
    height: 900,
    minWidth: 1080,
    minHeight: 700,
    title: '闲鱼多开工作台 · Xianyu-Hub Desktop',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      webviewTag: true
    }
  })

  win.loadFile(path.join(__dirname, 'renderer.html'))
}

app.whenReady().then(() => {
  app.userAgentFallback = CHROME_UA

  ipcMain.handle('config:load', () => readConfig())
  ipcMain.handle('config:save', (_, cfg) => {
    writeConfig(cfg)
    return true
  })
  ipcMain.handle('partition:clear', async (_, partitionName) => {
    const ses = session.fromPartition(partitionName)
    await ses.clearStorageData()
    await ses.clearCache()
    return true
  })

  createWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})
