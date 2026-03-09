// DOM元素
const elements = {
  pendingCount: document.getElementById('pending-count'),
  dataSize: document.getElementById('data-size'),
  apiUrl: document.getElementById('api-url'),
  sendNowBtn: document.getElementById('send-now'),
  clearRecordsBtn: document.getElementById('clear-records'),
  enabledToggle: document.getElementById('enabled-toggle'),
  message: document.getElementById('message')
};

// 显示消息
function showMessage(text, type = 'info') {
  elements.message.textContent = text;
  elements.message.className = `message ${type}`;
  elements.message.style.display = 'block';
  
  // 3秒后自动隐藏
  setTimeout(() => {
    elements.message.style.display = 'none';
  }, 3000);
}

// 计算数据大小的格式化
function formatDataSize(bytes) {
  if (bytes === 0) return '0 B';
  
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

// 更新状态显示
async function updateStatus() {
  try {
    const response = await chrome.runtime.sendMessage({
      action: 'GET_STATUS'
    });
    
    if (response) {
      elements.pendingCount.textContent = response.recordCount;
      elements.dataSize.textContent = formatDataSize(response.dataSize);
      elements.apiUrl.textContent = response.apiEndpoint;
    }
  } catch (error) {
    console.error('更新状态失败:', error);
    showMessage('获取状态失败', 'error');
  }
}

// 立即发送数据
async function sendNow() {
  elements.sendNowBtn.disabled = true;
  elements.sendNowBtn.textContent = '⏳ 发送中...';
  
  try {
    const response = await chrome.runtime.sendMessage({
      action: 'SEND_DATA'
    });
    
    if (response.success) {
      showMessage(response.message, 'success');
    } else {
      showMessage(response.message, 'error');
    }
  } catch (error) {
    showMessage('❌ 发送出错: ' + error.message, 'error');
  } finally {
    elements.sendNowBtn.disabled = false;
    elements.sendNowBtn.textContent = '📤 立即发送';
    // 更新状态
    await updateStatus();
  }
}

// 清空记录
async function clearRecords() {
  if (confirm('确定要清空所有待发送记录吗？')) {
    try {
      // 直接清空本地存储的记录
      await chrome.storage.local.set({ recordQueue: [] });
      showMessage('🗑️ 记录已清空', 'success');
      await updateStatus();
    } catch (error) {
      showMessage('❌ 清空失败: ' + error.message, 'error');
    }
  }
}

// 切换启用状态 - 暂时不实现，因为 background.js 中没有对应的配置管理
function toggleEnabled() {
  showMessage('此功能暂未实现', 'info');
}

// 初始化
async function init() {
  // 绑定事件
  elements.sendNowBtn.addEventListener('click', sendNow);
  elements.clearRecordsBtn.addEventListener('click', clearRecords);
  elements.enabledToggle.addEventListener('change', toggleEnabled);
  
  // 初始更新状态
  await updateStatus();
  
  // 监听后台发送的消息
  chrome.runtime.onMessage.addListener((message) => {
    if (message.type === 'SYNC_SUCCESS') {
      showMessage(message.message, 'success');
      updateStatus();
    } else if (message.type === 'SYNC_ERROR') {
      showMessage(message.message, 'error');
    }
  });
}

// 页面加载完成后初始化
window.addEventListener('DOMContentLoaded', init);
