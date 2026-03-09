console.log('内容提取脚本已加载');

// 检测用户输入状态
let hasUserInput = false;

// 监听用户输入事件
const inputEventTypes = ['input', 'change', 'keydown', 'keyup', 'paste'];
inputEventTypes.forEach(eventType => {
  document.addEventListener(eventType, () => {
    hasUserInput = true;
    console.log('检测到用户输入');
  }, true);
});

chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.action === 'extractContent') {
    try {
      const content = extractPageContent();
      // 添加用户输入状态
      content.hasUserInput = hasUserInput;
      sendResponse(content);
    } catch (error) {
      console.error('提取内容失败:', error);
      sendResponse({ error: error.message });
    }
  }
  return true;
});

function extractPageContent() {
  const content = {
    description: extractDescription(),
    content: extractMainContent(),
    metadata: extractMetadata()
  };
  
  return content;
}

function extractDescription() {
  const metaSelectors = [
    'meta[name="description"]',
    'meta[property="og:description"]',
    'meta[name="twitter:description"]',
    'meta[itemprop="description"]'
  ];

  for (const selector of metaSelectors) {
    const meta = document.querySelector(selector);
    if (meta && meta.content) {
      return meta.content.trim();
    }
  }

  const firstParagraph = document.querySelector('p');
  if (firstParagraph) {
    const text = firstParagraph.textContent.trim();
    return text.substring(0, 200);
  }

  return '';
}

function extractMainContent() {
  const contentSelectors = [
    'article',
    'main',
    '[role="main"]',
    '.article-content',
    '.post-content',
    '.content',
    '#content',
    'body'
  ];

  let contentElement = null;
  for (const selector of contentSelectors) {
    contentElement = document.querySelector(selector);
    if (contentElement) break;
  }

  if (!contentElement) {
    contentElement = document.body;
  }

  let text = extractTextFromElement(contentElement);
  
  text = text
    .replace(/\s+/g, ' ')
    .replace(/\n+/g, '\n')
    .trim();

  return text;
}

function extractTextFromElement(element) {
  const clone = element.cloneNode(true);

  const unwantedSelectors = [
    'script',
    'style',
    'noscript',
    'iframe',
    'svg',
    'nav',
    'header',
    'footer',
    '.advertisement',
    '.ads',
    '.sidebar',
    '.comments'
  ];

  unwantedSelectors.forEach(selector => {
    const elements = clone.querySelectorAll(selector);
    elements.forEach(el => el.remove());
  });

  return clone.textContent || clone.innerText || '';
}

function extractMetadata() {
  const metadata = {
    author: '',
    publishDate: '',
    keywords: [],
    language: document.documentElement.lang || 'zh',
    articleType: ''
  };

  const authorMeta = document.querySelector('meta[name="author"]') ||
                     document.querySelector('meta[property="og:author"]');
  if (authorMeta) {
    metadata.author = authorMeta.content;
  }

  const dateMeta = document.querySelector('meta[property="article:published_time"]') ||
                   document.querySelector('meta[name="publish_date"]') ||
                   document.querySelector('time[datetime]');
  if (dateMeta) {
    metadata.publishDate = dateMeta.content || dateMeta.getAttribute('datetime') || '';
  }

  const keywordsMeta = document.querySelector('meta[name="keywords"]');
  if (keywordsMeta && keywordsMeta.content) {
    metadata.keywords = keywordsMeta.content.split(',').map(k => k.trim());
  }

  const typeMeta = document.querySelector('meta[property="og:type"]');
  if (typeMeta) {
    metadata.articleType = typeMeta.content;
  }

  return metadata;
}

let lastUrl = location.href;
const observer = new MutationObserver(() => {
  if (location.href !== lastUrl) {
    lastUrl = location.href;
    console.log('URL变化检测到:', lastUrl);
  }
});

observer.observe(document.body, {
  childList: true,
  subtree: true
});