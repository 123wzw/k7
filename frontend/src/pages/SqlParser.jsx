import React, { useState } from 'react';
import {
  Card,
  Input,
  Button,
  Select,
  Tag,
  Space,
  message,
  Divider,
  Alert
} from 'antd';
import { PlayCircleOutlined, SaveOutlined } from '@ant-design/icons';
import { lineageApi } from '../services/api';

const { TextArea } = Input;
const { Option } = Select;

const SAMPLE_SQL = `-- 示例 SQL: 创建用户行为分析表
CREATE TABLE dws.user_behavior_daily AS
SELECT
    u.user_id,
    u.user_name,
    count(o.order_id) AS order_count,
    sum(o.order_amount) AS total_amount
FROM
    dwd.user_info u
LEFT JOIN
    dwd.order_info o ON u.user_id = o.user_id
WHERE
    u.is_active = 1
GROUP BY
    u.user_id,
    u.user_name;

INSERT INTO dws.user_retention_analysis
SELECT * FROM dwd.user_retention_detail;`;

function SqlParser() {
  const [sql, setSql] = useState(SAMPLE_SQL);
  const [dialect, setDialect] = useState('hive');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);

  const handleParse = async () => {
    if (!sql.trim()) {
      message.warning('请输入 SQL 语句');
      return;
    }

    setLoading(true);
    try {
      const response = await lineageApi.parseSql(sql, dialect);
      setResult(response.data);
      message.success('解析成功');
    } catch (error) {
      message.error('解析失败: ' + (error.response?.data?.error || error.message));
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async () => {
    if (!result) {
      message.warning('请先解析 SQL');
      return;
    }

    try {
      await lineageApi.addLineage({
        source_tables: result.source_tables,
        target_tables: result.target_tables,
        sql_type: result.sql_type,
        raw_sql: sql
      });
      message.success('血缘关系已保存到数据库');
    } catch (error) {
      message.error('保存失败');
    }
  };

  return (
    <div className="sql-parser-container">
      <Card
        title="SQL 血缘解析器"
        extra={
          <Space>
            <Select
              value={dialect}
              onChange={setDialect}
              style={{ width: 120 }}
            >
              <Option value="hive">Hive SQL</Option>
              <Option value="spark">Spark SQL</Option>
              <Option value="mysql">MySQL</Option>
              <Option value="postgres">PostgreSQL</Option>
            </Select>
            <Button
              type="primary"
              icon={<PlayCircleOutlined />}
              onClick={handleParse}
              loading={loading}
            >
              解析
            </Button>
            <Button
              icon={<SaveOutlined />}
              onClick={handleSave}
              disabled={!result}
            >
              保存血缘
            </Button>
          </Space>
        }
      >
        <TextArea
          className="sql-input"
          value={sql}
          onChange={(e) => setSql(e.target.value)}
          placeholder="请输入 SQL 语句..."
          rows={12}
          style={{ fontFamily: 'Consolas, Monaco, monospace', fontSize: 13 }}
        />
      </Card>

      {result && (
        <Card title="解析结果">
          <Alert
            message={`SQL 类型: ${result.sql_type || '未知'}`}
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
          />

          <div className="lineage-tables">
            <div className="lineage-section">
              <div className="lineage-title">
                📥 源表 ({result.source_tables?.length || 0})
              </div>
              {result.source_tables?.length > 0 ? (
                result.source_tables.map(table => (
                  <Tag
                    key={table}
                    color="green"
                    className="lineage-tag"
                  >
                    {table}
                  </Tag>
                ))
              ) : (
                <span style={{ color: '#8c8c8c' }}>无</span>
              )}
            </div>

            <Divider type="vertical" style={{ height: 'auto' }} />

            <div className="lineage-section">
              <div className="lineage-title">
                📤 目标表 ({result.target_tables?.length || 0})
              </div>
              {result.target_tables?.length > 0 ? (
                result.target_tables.map(table => (
                  <Tag
                    key={table}
                    color="orange"
                    className="lineage-tag"
                  >
                    {table}
                  </Tag>
                ))
              ) : (
                <span style={{ color: '#8c8c8c' }}>无</span>
              )}
            </div>

            <Divider type="vertical" style={{ height: 'auto' }} />

            <div className="lineage-section">
              <div className="lineage-title">
                📝 CTE 临时表 ({result.cte_tables?.length || 0})
              </div>
              {result.cte_tables?.length > 0 ? (
                result.cte_tables.map(table => (
                  <Tag
                    key={table}
                    color="blue"
                    className="lineage-tag"
                  >
                    {table}
                  </Tag>
                ))
              ) : (
                <span style={{ color: '#8c8c8c' }}>无</span>
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}

export default SqlParser;
