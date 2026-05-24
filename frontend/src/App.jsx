import React, { useState } from 'react';
import { Routes, Route, useLocation } from 'react-router-dom';
import { Menu } from 'antd';
import {
  ClusterOutlined,
  FileTextOutlined,
  DashboardOutlined
} from '@ant-design/icons';
import LineageGraph from './pages/LineageGraph';
import SqlParser from './pages/SqlParser';
import Dashboard from './pages/Dashboard';

function App() {
  const location = useLocation();

  const menuItems = [
    {
      key: '/',
      icon: <DashboardOutlined />,
      label: '概览',
    },
    {
      key: '/lineage',
      icon: <ClusterOutlined />,
      label: '血缘图谱',
    },
    {
      key: '/parser',
      icon: <FileTextOutlined />,
      label: 'SQL 解析',
    },
  ];

  return (
    <div className="app-container">
      <div className="app-header">
        <Menu
          mode="horizontal"
          selectedKeys={[location.pathname]}
          items={menuItems}
          onClick={({ key }) => {
            window.location.href = key;
          }}
        />
      </div>
      <div className="app-content">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/lineage" element={<LineageGraph />} />
          <Route path="/parser" element={<SqlParser />} />
        </Routes>
      </div>
    </div>
  );
}

export default App;
