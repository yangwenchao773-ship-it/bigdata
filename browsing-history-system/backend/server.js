const express = require('express');
const mysql = require('mysql2/promise');
const cors = require('cors');

const app = express();
const PORT = 3000;

app.use(cors());
app.use(express.json({ limit: '10mb' }));

const pool = mysql.createPool({
  host: '192.168.128.130',
  user: 'root',
  password: '123456',
  database: 'browsing_history',
  waitForConnections: true,
  connectionLimit: 10,
  queueLimit: 0
});

async function initDatabase() {
  const connection = await pool.getConnection();
  
  try {
    await connection.query(`CREATE DATABASE IF NOT EXISTS browsing_history`);
    await connection.query(`USE browsing_history`);
    
    // 先删除旧表，确保表结构正确
    await connection.query(`DROP TABLE IF EXISTS sync_batches`);
    await connection.query(`DROP TABLE IF EXISTS history_records`);
    
    await connection.query(`
      CREATE TABLE IF NOT EXISTS history_records (
        id INT AUTO_INCREMENT PRIMARY KEY,
        url VARCHAR(2048) NOT NULL,
        title VARCHAR(500),
        visit_time DATETIME NOT NULL,
        favicon TEXT,
        description TEXT,
        content TEXT,
        metadata JSON,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_visit_time (visit_time),
        INDEX idx_url (url(255)),
        INDEX idx_created_at (created_at)
      ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    `);

    await connection.query(`
      CREATE TABLE IF NOT EXISTS sync_batches (
        id INT AUTO_INCREMENT PRIMARY KEY,
        record_count INT NOT NULL,
        data_size INT NOT NULL,
        sync_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status ENUM('success', 'failed') DEFAULT 'success',
        INDEX idx_sync_time (sync_time)
      ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    `);

    console.log('✅ 数据库表初始化成功');
    
  } catch (error) {
    console.error('❌ 数据库初始化失败:', error);
    throw error;
  } finally {
    connection.release();
  }
}

app.post('/api/history', async (req, res) => {
  const { records, metadata } = req.body;

  if (!records || !Array.isArray(records)) {
    return res.status(400).json({
      success: false,
      error: '无效的数据格式'
    });
  }

  const connection = await pool.getConnection();
  
  try {
    await connection.beginTransaction();

    const [batchResult] = await connection.query(
      'INSERT INTO sync_batches (record_count, data_size) VALUES (?, ?)',
      [metadata.count, metadata.size]
    );
    
    const batchId = batchResult.insertId;

    if (records.length > 0) {
      const values = records.map(record => [
        record.url,
        record.title,
        new Date(record.visitTime),
        record.favicon,
        record.description,
        record.content,
        JSON.stringify(record.metadata || {})
      ]);

      const placeholders = values.map(() => '(?, ?, ?, ?, ?, ?, ?)').join(',');
      const flatValues = values.flat();

      await connection.query(
        `INSERT INTO history_records 
         (url, title, visit_time, favicon, description, content, metadata) 
         VALUES ${placeholders}`,
        flatValues
      );
    }

    await connection.commit();

    console.log(`✅ 成功存储 ${records.length} 条记录 (批次ID: ${batchId})`);

    res.json({
      success: true,
      batchId,
      recordsStored: records.length,
      message: '数据存储成功'
    });

  } catch (error) {
    await connection.rollback();
    console.error('❌ 存储数据失败:', error);

    try {
      await connection.query(
        'INSERT INTO sync_batches (record_count, data_size, status) VALUES (?, ?, ?)',
        [metadata.count, metadata.size, 'failed']
      );
    } catch (e) {
      console.error('记录失败批次时出错:', e);
    }

    res.status(500).json({
      success: false,
      error: '数据存储失败: ' + error.message
    });

  } finally {
    connection.release();
  }
});

app.get('/api/stats', async (req, res) => {
  try {
    const [stats] = await pool.query(`
      SELECT 
        COUNT(*) as total_records,
        COUNT(DISTINCT url) as unique_urls,
        MIN(visit_time) as first_visit,
        MAX(visit_time) as last_visit,
        (SELECT COUNT(*) FROM sync_batches) as total_batches,
        (SELECT SUM(record_count) FROM sync_batches WHERE status='success') as synced_records
      FROM history_records
    `);

    res.json({
      success: true,
      stats: stats[0]
    });

  } catch (error) {
    console.error('获取统计信息失败:', error);
    res.status(500).json({
      success: false,
      error: error.message
    });
  }
});

app.get('/api/history', async (req, res) => {
  const { page = 1, limit = 20, search = '' } = req.query;
  const offset = (page - 1) * limit;

  try {
    let query = 'SELECT * FROM history_records';
    let countQuery = 'SELECT COUNT(*) as total FROM history_records';
    const params = [];

    if (search) {
      query += ' WHERE title LIKE ? OR url LIKE ? OR description LIKE ?';
      countQuery += ' WHERE title LIKE ? OR url LIKE ? OR description LIKE ?';
      const searchPattern = `%${search}%`;
      params.push(searchPattern, searchPattern, searchPattern);
    }

    query += ' ORDER BY visit_time DESC LIMIT ? OFFSET ?';
    params.push(parseInt(limit), parseInt(offset));

    const [records] = await pool.query(query, params);
    const [countResult] = await pool.query(countQuery, search ? params.slice(0, 3) : []);

    res.json({
      success: true,
      data: records,
      pagination: {
        page: parseInt(page),
        limit: parseInt(limit),
        total: countResult[0].total
      }
    });

  } catch (error) {
    console.error('获取历史记录失败:', error);
    res.status(500).json({
      success: false,
      error: error.message
    });
  }
});

app.get('/health', (req, res) => {
  res.json({
    success: true,
    message: '服务器运行正常',
    timestamp: new Date().toISOString()
  });
});

async function startServer() {
  try {
    await initDatabase();
    app.listen(PORT, () => {
      console.log(`🚀 服务器运行在 http://localhost:${PORT}`);
      console.log(`📊 API端点: http://localhost:${PORT}/api/history`);
      console.log(`📈 统计信息: http://localhost:${PORT}/api/stats`);
    });
  } catch (error) {
    console.error('❌ 服务器启动失败:', error);
    process.exit(1);
  }
}

startServer();
