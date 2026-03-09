# 浏览历史采集系统

## 项目简介

智能浏览历史采集系统，使用 Chrome 插件采集浏览历史数据，并发送到后端进行存储和分析。

## 项目结构

```
browsing-history-system/
├── chrome-extension/          # Chrome插件文件夹
│   ├── manifest.json          # 插件配置文件
│   ├── background.js          # 后台脚本
│   ├── content_script.js      # 内容脚本
│   ├── popup.html             # 弹出页面
│   ├── popup.js               # 弹出页面脚本
│   └── icons/                 # 图标文件夹
│       ├── icon16.png
│       ├── icon48.png
│       └── icon128.png
├── backend/                   # 后端服务文件夹
│   ├── server.js              # 后端服务器
│   └── package.json           # 依赖配置
└── README.md                  # 项目说明文档
```

## 部署状态

✅ **后端服务已成功启动**
- 服务器地址: http://localhost:3000
- API端点: http://localhost:3000/api/history
- 统计信息: http://localhost:3000/api/stats
- 健康检查: http://localhost:3000/health

✅ **数据库连接正常**
- 数据库: browsing_history
- 表结构已初始化
- 服务正常响应

## 测试结果

### 健康检查
```
$ curl http://localhost:3000/health
{"success":true,"message":"服务器运行正常","timestamp":"2025-12-16T03:28:42.472Z"}
```

### 统计信息
```
$ curl http://localhost:3000/api/stats
{"success":true,"stats":{"total_records":0,"unique_urls":0,"first_visit":null,"last_visit":null,"total_batches":0,"synced_records":null}}
```

## 下一步操作

### 1. 安装Chrome插件

1. 打开Chrome浏览器
2. 访问 `chrome://extensions/`
3. 开启右上角的 **开发者模式**
4. 点击 **加载已解压的扩展程序**
5. 选择 `chrome-extension` 文件夹
6. 插件安装成功！

### 2. 测试系统

1. **浏览网页**：访问几个网站 (如 baidu.com, zhihu.com, github.com)
2. **查看插件状态**：点击插件图标，查看待发送记录数
3. **手动发送数据**：点击"立即发送"按钮，数据将发送到后端
4. **验证数据**：检查数据库中是否有新记录

### 3. 数据库查询

```sql
-- 查看记录
SELECT COUNT(*) FROM history_records;
SELECT url, title, visit_time FROM history_records ORDER BY visit_time DESC LIMIT 10;

-- 查看批次
SELECT * FROM sync_batches ORDER BY sync_time DESC LIMIT 5;
```

## 系统功能

### 🔍 数据采集
- 自动采集网页访问记录
- 提取网页标题、描述、内容等信息
- 支持各种网站类型

### 📦 数据存储
- 本地缓存机制
- 批量发送到后端
- MySQL数据库持久化

### 📊 数据分析
- 访问统计
- 域名分析
- 内容分类

### ⚡ 性能优化
- 防抖机制减少发送频率
- 批量处理提高效率
- 数据压缩减少网络传输

## 配置说明

### 插件配置 (background.js)
```javascript
const CONFIG = {
  API_ENDPOINT: 'http://localhost:3000/api/history',
  MAX_RECORDS: 10,      // 批次最大记录数
  MAX_SIZE_KB: 50,      // 批次最大大小
  MAX_CONTENT_LENGTH: 2000, // 内容截断长度
  DEBOUNCE_DELAY: 3000  // 防抖延迟
};
```

### 后端配置 (server.js)
```javascript
const pool = mysql.createPool({
  host: '192.168.128.130',
  user: 'root',
  password: '123456',
  database: 'browsing_history',
  waitForConnections: true,
  connectionLimit: 10,
  queueLimit: 0
});
```

## 常见问题

### Q: 插件无法加载
A: 检查 manifest.json 文件是否在 chrome-extension 根目录，JSON格式是否正确

### Q: 后端无法启动
A: 检查依赖是否安装，数据库连接信息是否正确

### Q: 数据无法发送
A: 检查后端服务是否运行，API地址是否正确，防火墙是否阻止连接

### Q: 数据库连接失败
A: 检查MySQL服务是否运行，用户名密码是否正确，用户是否有数据库权限

## 技术栈

- **前端**：Chrome Extension (Manifest V3), JavaScript
- **后端**：Node.js, Express.js
- **数据库**：MySQL
- **API**：RESTful API

## 安全建议

1. 生产环境中修改默认端口
2. 使用环境变量存储数据库密码
3. 启用HTTPS
4. 限制CORS来源
5. 定期备份数据库

## 扩展功能

- 添加用户认证系统
- 实现数据可视化看板
- 集成AI分析功能
- 支持多设备数据同步
- 添加数据导出功能

## 许可证

MIT License
