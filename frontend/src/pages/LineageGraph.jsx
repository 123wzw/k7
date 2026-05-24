import React, { useState, useEffect, useCallback, useMemo } from 'react';
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
  MarkerType,
  ReactFlowProvider,
} from 'reactflow';
import {
  Input,
  Button,
  Slider,
  Spin,
  Empty,
  message,
  Tooltip,
  Switch,
  Modal,
  Tag,
  List,
  Card,
  Space,
  Alert,
  Tabs,
} from 'antd';
import {
  SearchOutlined,
  ReloadOutlined,
  ApartmentOutlined,
  WarningOutlined,
  RadarChartOutlined,
  ArrowDownOutlined,
  ArrowUpOutlined,
  CloseOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import { lineageApi } from '../services/api';

const TableNode = ({ data, selected }) => {
  const nodeClass = data.type || 'default';
  const impactedClass = data.isImpactSource ? 'impact-source' : 
                        data.isImpacted ? 'impacted' : '';
  return (
    <div className={`node-table ${nodeClass} ${impactedClass} ${selected ? 'selected' : ''}`}>
      <div className="node-table-name">{data.label}</div>
      <div className="node-table-db">{data.database || 'default'}</div>
      {data.isImpactSource && (
        <div className="node-impact-badge source">
          <ThunderboltOutlined /> 变更源
        </div>
      )}
      {data.isImpacted && !data.isImpactSource && (
        <div className="node-impact-badge impacted">
          <WarningOutlined /> 受影响
        </div>
      )}
    </div>
  );
};

const nodeTypes = {
  tableNode: TableNode,
};

function LineageGraphContent() {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [tables, setTables] = useState([]);
  const [searchText, setSearchText] = useState('');
  const [selectedTable, setSelectedTable] = useState(null);
  const [depth, setDepth] = useState(3);
  const [loading, setLoading] = useState(false);
  const [viewMode, setViewMode] = useState('full');
  
  const [impactMode, setImpactMode] = useState(false);
  const [impactData, setImpactData] = useState(null);
  const [impactDirection, setImpactDirection] = useState('downstream');
  const [impactDepth, setImpactDepth] = useState(10);
  const [showImpactModal, setShowImpactModal] = useState(false);

  const filteredTables = useMemo(() => {
    if (!searchText) return tables;
    return tables.filter(table =>
      table.toLowerCase().includes(searchText.toLowerCase())
    );
  }, [tables, searchText]);

  const layoutNodes = useCallback((nodeData, edgeData, centerNode = null, impactInfo = null) => {
    const nodeMap = new Map();
    nodeData.forEach(node => nodeMap.set(node.id, node));

    const upstreamNodes = new Set();
    const downstreamNodes = new Set();

    if (centerNode) {
      const visited = new Set();
      const queue = [centerNode];
      while (queue.length > 0) {
        const current = queue.shift();
        if (visited.has(current)) continue;
        visited.add(current);
        edgeData.forEach(edge => {
          if (edge.target === current && !visited.has(edge.source)) {
            upstreamNodes.add(edge.source);
            queue.push(edge.source);
          }
        });
      }

      visited.clear();
      queue.push(centerNode);
      while (queue.length > 0) {
        const current = queue.shift();
        if (visited.has(current)) continue;
        visited.add(current);
        edgeData.forEach(edge => {
          if (edge.source === current && !visited.has(edge.target)) {
            downstreamNodes.add(edge.target);
            queue.push(edge.target);
          }
        });
      }
    }

    const impactedTables = new Set();
    const impactSource = impactInfo?.sourceTable || null;
    if (impactInfo?.impactedTables) {
      impactInfo.impactedTables.forEach(t => impactedTables.add(t));
    }

    const impactedEdges = new Set();
    if (impactInfo?.impactedPaths) {
      impactInfo.impactedPaths.forEach(path => {
        const nodes = path.path_nodes || [];
        for (let i = 0; i < nodes.length - 1; i++) {
          impactedEdges.add(`${nodes[i]}-${nodes[i + 1]}`);
        }
      });
    }

    const nodeWidth = 200;
    const nodeHeight = 80;
    const horizontalGap = 250;
    const verticalGap = 100;

    const upstreamList = Array.from(upstreamNodes);
    const downstreamList = Array.from(downstreamNodes);

    const positionedNodes = nodeData.map(node => {
      let x = 0, y = 0;
      let type = 'default';

      if (node.id === centerNode) {
        x = 600;
        y = 400;
        type = 'center';
      } else if (upstreamNodes.has(node.id)) {
        const col = Math.floor(upstreamList.indexOf(node.id) / 3);
        const row = upstreamList.indexOf(node.id) % 3;
        x = 600 - (col + 1) * horizontalGap;
        y = 400 + (row - 1) * verticalGap;
        type = 'source';
      } else if (downstreamNodes.has(node.id)) {
        const col = Math.floor(downstreamList.indexOf(node.id) / 3);
        const row = downstreamList.indexOf(node.id) % 3;
        x = 600 + (col + 1) * horizontalGap;
        y = 400 + (row - 1) * verticalGap;
        type = 'target';
      } else {
        const index = nodeData.indexOf(node);
        const cols = Math.ceil(Math.sqrt(nodeData.length));
        const col = index % cols;
        const row = Math.floor(index / cols);
        x = col * (nodeWidth + horizontalGap) + 100;
        y = row * (nodeHeight + verticalGap) + 100;
      }

      return {
        ...node,
        type: 'tableNode',
        position: { x, y },
        data: {
          ...node.data,
          type: type,
          isImpactSource: node.id === impactSource,
          isImpacted: impactedTables.has(node.id),
        }
      };
    });

    const styledEdges = edgeData.map(edge => {
      const isImpacted = impactedEdges.has(edge.id);
      return {
        ...edge,
        type: 'smoothstep',
        animated: isImpacted,
        style: { 
          stroke: isImpacted ? '#ff4d4f' : '#1890ff', 
          strokeWidth: isImpacted ? 4 : 2,
          opacity: impactInfo && !isImpacted ? 0.3 : 1,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: isImpacted ? '#ff4d4f' : '#1890ff',
        },
      };
    });

    setNodes(positionedNodes);
    setEdges(styledEdges);
  }, [setNodes, setEdges]);

  const fetchFullLineage = useCallback(async () => {
    setLoading(true);
    try {
      const response = await lineageApi.getFullLineage();
      const { nodes: nodeData, edges: edgeData } = response.data;
      layoutNodes(nodeData, edgeData, null, impactMode ? {
        sourceTable: impactData?.source_table,
        impactedTables: impactData?.impacted_tables?.map(t => t.name),
        impactedPaths: impactData?.paths,
      } : null);
    } catch (error) {
      message.error('获取血缘数据失败');
    } finally {
      setLoading(false);
    }
  }, [layoutNodes, impactMode, impactData]);

  const fetchTableLineage = useCallback(async (tableName) => {
    setLoading(true);
    try {
      const response = await lineageApi.getTableLineage(tableName, depth);
      const { nodes, edges } = response.data;
      
      const nodeData = nodes.map(name => ({
        id: name,
        data: { 
          label: name,
          database: name.includes('.') ? name.split('.')[0] : 'default'
        }
      }));

      layoutNodes(nodeData, edges, tableName, impactMode ? {
        sourceTable: impactData?.source_table,
        impactedTables: impactData?.impacted_tables?.map(t => t.name),
        impactedPaths: impactData?.paths,
      } : null);
    } catch (error) {
      message.error('获取表血缘数据失败');
    } finally {
      setLoading(false);
    }
  }, [depth, layoutNodes, impactMode, impactData]);

  const fetchTables = useCallback(async () => {
    try {
      const response = await lineageApi.getAllTables();
      setTables(response.data.tables || []);
    } catch (error) {
      message.error('获取表列表失败');
    }
  }, []);

  const runImpactAnalysis = useCallback(async (tableName, direction = 'downstream') => {
    setLoading(true);
    try {
      let response;
      if (direction === 'downstream') {
        response = await lineageApi.getDownstreamImpact(tableName, impactDepth);
      } else {
        response = await lineageApi.getUpstreamImpact(tableName, impactDepth);
      }
      
      if (response.data.success) {
        setImpactData(response.data);
        setImpactMode(true);
        setImpactDirection(direction);
        message.success(`影响范围分析完成，共影响 ${response.data.total_impacted_tables || response.data.total_upstream_tables} 张表`);
        setShowImpactModal(true);
        fetchFullLineage();
      } else {
        message.error(response.data.error || '影响范围分析失败');
      }
    } catch (error) {
      message.error('影响范围分析失败');
    } finally {
      setLoading(false);
    }
  }, [impactDepth, fetchFullLineage]);

  const clearImpactAnalysis = () => {
    setImpactMode(false);
    setImpactData(null);
    fetchFullLineage();
  };

  useEffect(() => {
    fetchTables();
    fetchFullLineage();
  }, []);

  useEffect(() => {
    if (selectedTable && viewMode === 'table') {
      fetchTableLineage(selectedTable);
    }
  }, [selectedTable, depth, viewMode, fetchTableLineage]);

  const handleTableClick = (tableName) => {
    setSelectedTable(tableName);
    setViewMode('table');
  };

  const handleViewModeChange = (checked) => {
    setViewMode(checked ? 'table' : 'full');
    if (!checked) {
      setSelectedTable(null);
      fetchFullLineage();
    }
  };

  const handleRefresh = () => {
    if (viewMode === 'full' || !selectedTable) {
      fetchFullLineage();
    } else {
      fetchTableLineage(selectedTable);
    }
  };

  const ImpactAnalysisPanel = () => (
    <div className="impact-analysis-panel">
      <div className="panel-header">
        <span style={{ fontWeight: 600 }}><RadarChartOutlined /> 影响范围分析</span>
        {impactMode && (
          <Button 
            type="text" 
            size="small" 
            icon={<CloseOutlined />} 
            onClick={clearImpactAnalysis}
          />
        )}
      </div>
      
      {!impactMode ? (
        <div className="panel-content">
          <p style={{ fontSize: 12, color: '#8c8c8c', marginBottom: 12 }}>
            选择一张表，分析其结构变更的影响范围
          </p>
          <div style={{ marginBottom: 12 }}>
            <div style={{ fontSize: 12, color: '#8c8c8c', marginBottom: 8 }}>
              分析深度: {impactDepth}
            </div>
            <Slider
              min={1}
              max={20}
              value={impactDepth}
              onChange={setImpactDepth}
              marks={{ 5: '5', 10: '10', 15: '15', 20: '20' }}
            />
          </div>
          <Space direction="vertical" style={{ width: '100%' }}>
            <Button
              type="primary"
              danger
              icon={<ArrowDownOutlined />}
              disabled={!selectedTable}
              onClick={() => runImpactAnalysis(selectedTable, 'downstream')}
              block
            >
              分析下游影响
            </Button>
            <Button
              type="default"
              icon={<ArrowUpOutlined />}
              disabled={!selectedTable}
              onClick={() => runImpactAnalysis(selectedTable, 'upstream')}
              block
            >
              分析上游依赖
            </Button>
          </Space>
        </div>
      ) : (
        <div className="panel-content">
          <Alert
            message="变更影响分析"
            description={`源表: ${impactData?.source_table || impactData?.target_table}`}
            type="warning"
            showIcon
            style={{ marginBottom: 12 }}
          />
          
          <div style={{ marginBottom: 12 }}>
            <div style={{ fontSize: 12, color: '#8c8c8c', marginBottom: 8 }}>影响统计</div>
            <Space wrap>
              <Tag color="red">
                受影响表: {impactData?.total_impacted_tables || impactData?.total_upstream_tables || 0}
              </Tag>
              {impactData?.total_impacted_tasks !== undefined && (
                <Tag color="orange">受影响任务: {impactData.total_impacted_tasks}</Tag>
              )}
              {impactData?.total_impacted_dags !== undefined && (
                <Tag color="blue">受影响DAG: {impactData.total_impacted_dags}</Tag>
              )}
            </Space>
          </div>

          <Button 
            type="link" 
            onClick={() => setShowImpactModal(true)}
            style={{ padding: 0 }}
          >
            查看详细影响分析报告 →
          </Button>
        </div>
      )}
    </div>
  );

  const ImpactDetailModal = () => (
    <Modal
      title="影响范围分析报告"
      open={showImpactModal}
      onCancel={() => setShowImpactModal(false)}
      footer={[
        <Button key="close" onClick={() => setShowImpactModal(false)}>
          关闭
        </Button>
      ]}
      width={800}
    >
      {impactData && (
        <div>
          <Alert
            message={impactDirection === 'downstream' ? '下游影响分析' : '上游依赖分析'}
            description={`源表: ${impactData.source_table || impactData.target_table}，分析深度: ${impactDepth}`}
            type="warning"
            showIcon
            style={{ marginBottom: 16 }}
          />

          <Tabs
            items={[
              {
                key: 'tables',
                label: `受影响表 (${impactData.impacted_tables?.length || impactData.upstream_tables?.length || 0})`,
                children: (
                  <List
                    dataSource={impactData.impacted_tables || impactData.upstream_tables || []}
                    renderItem={(item) => (
                      <List.Item key={typeof item === 'string' ? item : item.name}>
                        <List.Item.Meta
                          title={<Tag color="red">{typeof item === 'string' ? item : item.name}</Tag>}
                          description={
                            typeof item === 'object' && item.tasks?.length > 0 
                              ? `相关任务: ${item.tasks.join(', ')}`
                              : '数据库: ' + (typeof item === 'object' ? item.database : 'default')
                          }
                        />
                      </List.Item>
                    )}
                  />
                )
              },
              impactData.impacted_tasks && {
                key: 'tasks',
                label: `受影响任务 (${impactData.impacted_tasks?.length || 0})`,
                children: (
                  <List
                    dataSource={impactData.impacted_tasks || []}
                    renderItem={(task) => (
                      <List.Item key={task}>
                        <Tag color="orange">{task}</Tag>
                      </List.Item>
                    )}
                  />
                )
              },
              impactData.impacted_dags && {
                key: 'dags',
                label: `受影响DAG (${impactData.impacted_dags?.length || 0})`,
                children: (
                  <List
                    dataSource={impactData.impacted_dags || []}
                    renderItem={(dag) => (
                      <List.Item key={dag}>
                        <Tag color="blue">{dag}</Tag>
                      </List.Item>
                    )}
                  />
                )
              },
              {
                key: 'paths',
                label: '影响路径',
                children: (
                  <List
                    dataSource={impactData.paths || []}
                    renderItem={(path, index) => (
                      <List.Item key={index}>
                        <Space direction="vertical" style={{ width: '100%' }}>
                          <div>
                            <span style={{ fontWeight: 500 }}>路径 {index + 1}:</span>
                            <span style={{ marginLeft: 8, color: '#8c8c8c' }}>
                              ({path.path_length} 跳)
                            </span>
                          </div>
                          <Space wrap>
                            {path.path_nodes?.map((node, i) => (
                              <React.Fragment key={i}>
                                <Tag color={i === 0 ? 'default' : 'red'}>{node}</Tag>
                                {i < path.path_nodes.length - 1 && <span>→</span>}
                              </React.Fragment>
                            ))}
                          </Space>
                        </Space>
                      </List.Item>
                    )}
                  />
                )
              }
            ].filter(Boolean)}
          />
        </div>
      )}
    </Modal>
  );

  return (
    <>
      <div className="sidebar">
        <div className="sidebar-header">
          数据表列表
        </div>
        <div className="sidebar-content">
          <Input
            className="search-input"
            placeholder="搜索表名..."
            prefix={<SearchOutlined />}
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            allowClear
          />
          
          <div style={{ marginBottom: 16, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ fontSize: 12, color: '#8c8c8c' }}>聚焦选中表</span>
            <Switch
              size="small"
              checked={viewMode === 'table'}
              onChange={handleViewModeChange}
              disabled={!selectedTable}
            />
          </div>

          {viewMode === 'table' && selectedTable && (
            <div className="depth-control">
              <div style={{ fontSize: 12, color: '#8c8c8c', marginBottom: 8 }}>
                血缘深度: {depth}
              </div>
              <Slider
                min={1}
                max={5}
                value={depth}
                onChange={setDepth}
                marks={{ 1: '1', 3: '3', 5: '5' }}
              />
            </div>
          )}

          <ImpactAnalysisPanel />

          <div style={{ marginTop: 16 }}>
            <div style={{ fontSize: 12, color: '#8c8c8c', marginBottom: 8 }}>
              数据表 ({filteredTables.length})
            </div>
            {filteredTables.length === 0 ? (
              <Empty description="暂无表数据" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            ) : (
              filteredTables.map(table => (
                <div
                  key={table}
                  className={`table-item ${selectedTable === table ? 'selected' : ''} ${
                    impactMode && impactData?.source_table === table ? 'impact-source' : ''
                  } ${
                    impactMode && impactData?.impacted_tables?.some(t => t.name === table) ? 'impacted' : ''
                  }`}
                  onClick={() => handleTableClick(table)}
                >
                  <div style={{ fontWeight: 500 }}>{table}</div>
                  <div style={{ fontSize: 12, color: '#8c8c8c', marginTop: 4 }}>
                    {table.includes('.') ? table.split('.')[0] : 'default'}
                  </div>
                  {impactMode && impactData?.source_table === table && (
                    <Tag color="red" style={{ marginTop: 4 }}>变更源</Tag>
                  )}
                  {impactMode && impactData?.impacted_tables?.some(t => t.name === table) && (
                    <Tag color="orange" style={{ marginTop: 4 }}>受影响</Tag>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      <div className="graph-container">
        {loading && (
          <div className="loading-overlay">
            <Spin size="large" />
          </div>
        )}

        <div className="controls-panel">
          <Tooltip title="刷新">
            <Button
              type="primary"
              shape="circle"
              icon={<ReloadOutlined />}
              onClick={handleRefresh}
            />
          </Tooltip>
        </div>

        <div className="legend-panel">
          <div className="legend-item">
            <div className="legend-color source"></div>
            <span>上游表</span>
          </div>
          <div className="legend-item">
            <div className="legend-color center"></div>
            <span>当前表</span>
          </div>
          <div className="legend-item">
            <div className="legend-color target"></div>
            <span>下游表</span>
          </div>
          {impactMode && (
            <>
              <div style={{ height: 1, background: '#e8e8e8', margin: '8px 0' }} />
              <div className="legend-item">
                <div className="legend-color impact-source"></div>
                <span>变更源表</span>
              </div>
              <div className="legend-item">
                <div className="legend-color impacted"></div>
                <span>受影响表</span>
              </div>
            </>
          )}
        </div>

        {nodes.length === 0 && !loading ? (
          <div className="empty-state">
            <ApartmentOutlined />
            <p>暂无血缘数据</p>
            <p style={{ fontSize: 12 }}>请先通过 Airflow 或 API 导入数据</p>
          </div>
        ) : (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            nodeTypes={nodeTypes}
            fitView
            className="react-flow-container"
          >
            <Background />
            <Controls />
            <MiniMap
              nodeColor={(node) => {
                if (node.data?.isImpactSource) return '#ff4d4f';
                if (node.data?.isImpacted) return '#fa8c16';
                const type = node.data?.type;
                if (type === 'source') return '#52c41a';
                if (type === 'center') return '#722ed1';
                if (type === 'target') return '#fa8c16';
                return '#1890ff';
              }}
            />
          </ReactFlow>
        )}
      </div>

      <ImpactDetailModal />
    </>
  );
}

function LineageGraph() {
  return (
    <ReactFlowProvider>
      <LineageGraphContent />
    </ReactFlowProvider>
  );
}

export default LineageGraph;
