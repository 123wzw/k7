import React, { useState, useEffect } from 'react';
import { Card, Row, Col, Statistic, Table, Button, Space, message } from 'antd';
import {
  TableOutlined,
  GitBranchOutlined,
  ReloadOutlined,
  DeleteOutlined,
  ArrowUpOutlined,
  ArrowDownOutlined
} from '@ant-design/icons';
import { lineageApi } from '../services/api';

function Dashboard() {
  const [stats, setStats] = useState({ table_count: 0, relationship_count: 0 });
  const [tables, setTables] = useState([]);
  const [loading, setLoading] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    try {
      const [statsRes, tablesRes] = await Promise.all([
        lineageApi.getStatistics(),
        lineageApi.getAllTables(),
      ]);
      setStats(statsRes.data);
      setTables(tablesRes.data.tables || []);
    } catch (error) {
      message.error('获取数据失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleClearAll = async () => {
    try {
      await lineageApi.clearAll();
      message.success('已清空所有数据');
      fetchData();
    } catch (error) {
      message.error('清空数据失败');
    }
  };

  const tableColumns = [
    {
      title: '表名',
      dataIndex: 'name',
      key: 'name',
      render: (text) => <code>{text}</code>,
    },
    {
      title: '数据库',
      dataIndex: 'database',
      key: 'database',
    },
  ];

  const tableData = tables.map((table, index) => ({
    key: index,
    name: table,
    database: table.includes('.') ? table.split('.')[0] : 'default',
  }));

  return (
    <div style={{ padding: 24, width: '100%', overflow: 'auto' }}>
      <Space style={{ marginBottom: 24 }}>
        <Button
          type="primary"
          icon={<ReloadOutlined />}
          onClick={fetchData}
          loading={loading}
        >
          刷新
        </Button>
        <Button
          danger
          icon={<DeleteOutlined />}
          onClick={handleClearAll}
        >
          清空所有数据
        </Button>
      </Space>

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} md={8}>
          <Card>
            <Statistic
              title="数据表数量"
              value={stats.table_count}
              prefix={<TableOutlined />}
              valueStyle={{ color: '#3f8600' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={8}>
          <Card>
            <Statistic
              title="血缘关系数"
              value={stats.relationship_count}
              prefix={<GitBranchOutlined />}
              valueStyle={{ color: '#1890ff' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={8}>
          <Card>
            <Statistic
              title="平均依赖数"
              value={stats.table_count > 0 ? (stats.relationship_count / stats.table_count).toFixed(2) : 0}
              valueStyle={{ color: '#722ed1' }}
            />
          </Card>
        </Col>
      </Row>

      <Card
        title="数据表列表"
        style={{ marginTop: 24 }}
        loading={loading}
      >
        <Table
          columns={tableColumns}
          dataSource={tableData}
          pagination={{ pageSize: 10 }}
          scroll={{ x: true }}
        />
      </Card>
    </div>
  );
}

export default Dashboard;
