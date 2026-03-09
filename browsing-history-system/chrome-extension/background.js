// 配置项
const CONFIG = {
  API_ENDPOINT: 'http://localhost:3000/api/history',
  MAX_RECORDS: 2,
  MAX_SIZE_KB: 50,
  MAX_CONTENT_LENGTH: 2000,
  DEBOUNCE_DELAY: 3000
};

let recordQueue = [];
let currentSize = 0;
let debounceTimer = null;

chrome.runtime.onInstalled.addListener(() => {
  console.log('浏览历史采集插件已安装');
  loadQueueFromStorage();
});

async function loadQueueFromStorage() {
  const result = await chrome.storage.local.get(['recordQueue']);
  if (result.recordQueue) {
    recordQueue = result.recordQueue;
    currentSize = calculateQueueSize();
    console.log(`从存储加载了 ${recordQueue.length} 条记录`);
  }
}

async function saveQueueToStorage() {
  await chrome.storage.local.set({ recordQueue });
}

function calculateQueueSize() {
  return new Blob([JSON.stringify(recordQueue)]).size;
}

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status === 'complete' && tab.url) {
    handlePageVisit(tabId, tab);
  }
});

chrome.tabs.onActivated.addListener((activeInfo) => {
  debounceSendData();
});

// 注释掉history监听器，因为没有history权限
// chrome.history.onVisited.addListener((historyItem) => {
//   console.log('历史记录访问:', historyItem.url);
// });

function isValidUrl(url) {
  try {
    new URL(url);
    return true;
  } catch (e) {
    return false;
  }
}

function truncateContent(content, maxLength = CONFIG.MAX_CONTENT_LENGTH) {
  if (!content) return '';
  return content.length > maxLength ? content.substring(0, maxLength) + '...' : content;
}

async function handlePageVisit(tabId, tab) {
  try {
    if (!isValidUrl(tab.url)) {
      return;
    }

    // 过滤规则1: URL必须包含查询参数
    const url = new URL(tab.url);
    if (url.searchParams.size === 0) {
      console.log('URL无查询参数，跳过采集:', tab.url);
      return;
    }

    console.log('处理页面访问:', tab.url);

    // 使用try-catch替代.catch()，更健壮的错误处理
    let response = null;
    try {
      response = await chrome.tabs.sendMessage(tabId, {
        action: 'extractContent'
      });
    } catch (err) {
      console.log('无法提取内容:', err.message);
      // 内容脚本可能已卸载或标签页已关闭，跳过此次采集
      return;
    }

    // 过滤规则2: 必须有用户输入
    if (!response?.hasUserInput) {
      console.log('未检测到用户输入，跳过采集:', tab.url);
      return;
    }

    const record = {
      url: tab.url,
      title: tab.title || '',
      visitTime: new Date().toISOString(),
      favicon: tab.favIconUrl || '',
      description: response?.description || '',
      content: response?.content ? truncateContent(response.content) : '',
      metadata: response?.metadata || {},
      timestamp: Date.now()
    };

    addToQueue(record);

  } catch (error) {
    console.error('处理页面访问失败:', error);
  }
}

function addToQueue(record) {
  recordQueue.push(record);
  currentSize = calculateQueueSize();

  console.log(`添加记录: ${record.url}`);
  console.log(`当前队列: ${recordQueue.length} 条, ${(currentSize / 1024).toFixed(2)} KB`);

  // 检查是否需要发送数据
  if (recordQueue.length >= CONFIG.MAX_RECORDS || currentSize >= CONFIG.MAX_SIZE_KB * 1024) {
    sendDataToBackend();
  } else {
    saveQueueToStorage();
  }
}

function debounceSendData() {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
  debounceTimer = setTimeout(() => {
    if (recordQueue.length > 0) {
      sendDataToBackend();
    }
  }, CONFIG.DEBOUNCE_DELAY);
}

async function sendDataToBackend() {
  if (recordQueue.length === 0) {
    return;
  }

  try {
    const metadata = {
      count: recordQueue.length,
      size: currentSize,
      timestamp: Date.now()
    };

    const response = await fetch(CONFIG.API_ENDPOINT, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        records: recordQueue,
        metadata: metadata
      })
    });

    if (response.ok) {
      const result = await response.json();
      console.log(`✅ 数据发送成功: ${result.recordsStored} 条记录`);
      
      // 清空队列
      recordQueue = [];
      currentSize = 0;
      await saveQueueToStorage();
      
      // 尝试发送成功消息到 popup（可能popup未打开，忽略错误）
      try {
        chrome.runtime.sendMessage({
          type: 'SYNC_SUCCESS',
          message: `成功发送 ${result.recordsStored} 条记录`
        });
      } catch (e) {
        // popup未打开或未监听消息，忽略错误
        console.log('Popup未打开，跳过成功消息通知');
      }
      
    } else {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.error || '服务器返回错误');
    }

  } catch (error) {
    console.error('❌ 发送数据失败:', error.message);
    
    // 尝试发送失败消息到 popup（可能popup未打开，忽略错误）
    try {
      chrome.runtime.sendMessage({
        type: 'SYNC_ERROR',
        message: `发送失败: ${error.message}`
      });
    } catch (e) {
      // popup未打开或未监听消息，忽略错误
      console.log('Popup未打开，跳过错误消息通知');
    }
  }
}

// 手动发送数据的函数，供 popup 调用
async function manualSendData() {
  if (recordQueue.length === 0) {
    return {
      success: true,
      message: '没有待发送的记录'
    };
  }
  
  await sendDataToBackend();
  return {
    success: true,
    message: '数据发送成功!'
  };
}

// 暴露给 popup 的 API
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.action === 'GET_STATUS') {
    sendResponse({
      recordCount: recordQueue.length,
      dataSize: currentSize,
      apiEndpoint: CONFIG.API_ENDPOINT
    });
  } else if (message.action === 'SEND_DATA') {
    manualSendData().then(result => {
      sendResponse(result);
    });
    return true; // 保持消息通道开放
  }
});
