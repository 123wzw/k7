# 数据血缘解析器 (Data Lineage Parser)

一个完整的数据血缘解决方案，支持在 ETL 任务执行前后解析 SQL 脚本，提取表级依赖关系，并通过可视化界面展示血缘拓扑。

## ✨ 功能特性

- **SQL 血缘解析**: 支持 Hive/Spark SQL 等多种方言，解析 CREATE、INSERT、SELECT、MERGE、UPDATE、DELETE 等语句
- **完整 CTE 支持**: 支持链式 CTE、嵌套 CTE、交叉引用 CTE，递归解析所有真实源表，确保血缘图不中断
- **影响范围分析**: 当源表结构变更时，递归查询所有下游受影响的报表和任务，高亮显示影响路径
- **Airflow 集成**: 自定义 Operator，可在 ETL 任务执行前后自动解析并记录血缘
- **图数据库存储**: 使用 Neo4j 存储表节点和依赖关系，支持高效的血缘查询
- **可视化展示**: React Flow 交互式血缘图谱，支持上下游追溯、深度控制、影响路径高亮
- **RESTful API**: 完整的 API 接口，支持血缘查询、解析、管理、影响分析

## 🏗️ 项目结构

```
k7/
├── backend/
│   ├── airflow/              # Airflow 自定义 Operator
│   │   └── data_lineage_operator.py
│   ├── lineage/              # SQL 血缘解析核心模块
│   │   └── sql_parser.py
│   ├── neo4j_client/         # Neo4j 数据库操作
│   │   └── neo4j_manager.py
│   ├── api/                  # 后端 API 服务
│   │   └── app.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/                 # React Flow 前端展示
│   ├── src/
│   │   ├── pages/            # 页面组件
│   │   ├── services/         # API 服务
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── package.json
│   └── vite.config.js
└── examples/                 # 使用示例
    ├── sample_dag.py         # Airflow DAG 示例
    ├── test_sql_parser.py    # SQL 解析测试
    └── seed_sample_data.py   # 样例数据脚本
```

## 🚀 快速开始

### 前置要求

- Python 3.8+
- Node.js 16+
- Neo4j 4.x/5.x

### 1. 启动 Neo4j

使用 Docker 启动 Neo4j：
```bash
docker run -d \
  --name neo4j-lineage \
  -p 7474:7474 \
  -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/neo4j123 \
  neo4j:latest
```

访问 http://localhost:7474 确认 Neo4j 正常运行。

### 2. 后端启动

```bash
cd backend

# 安装依赖
pip install -r requirements.txt

# 配置环境变量（可选）
cp .env.example .env

# 启动 API 服务
python api/app.py
```

API 服务将运行在 http://localhost:5000

### 3. 前端启动

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev
```

前端页面将运行在 http://localhost:3000

### 4. 导入样例数据

```bash
cd examples
python seed_sample_data.py
```

## 📖 使用指南

### SQL 血缘解析器

```python
from backend.lineage.sql_parser import SQLParser, extract_lineage

# 解析 SQL
sql = """
CREATE TABLE dws.user_summary AS
SELECT u.user_id, count(o.order_id) as cnt
FROM dwd.user_info u
JOIN dwd.order_info o ON u.user_id = o.user_id
GROUP BY u.user_id
"""

result = extract_lineage(sql, dialect='hive')
print(f"源表: {result.source_tables}")
print(f"目标表: {result.target_tables}")
print(f"SQL类型: {result.sql_type}")
```

支持的 SQL 方言：`hive`, `spark`, `mysql`, `postgres` 等。

### CTE 血缘解析增强

SQL 解析器现在支持完整的 CTE（Common Table Expressions）血缘追踪：

**支持的 CTE 场景：**

- **基础 CTE**: `WITH temp AS (...) SELECT * FROM temp`
- **链式 CTE**: `WITH step1 AS (...), step2 AS (SELECT * FROM step1) ...`
- **嵌套 CTE**: `WITH outer AS (WITH inner AS (...) SELECT * FROM inner) ...`
- **交叉引用 CTE**: 多个 CTE 之间相互引用
- **CTE 带子查询**: CTE 内部包含关联子查询

**示例：**

```python
sql = """
WITH raw_sales AS (
    SELECT * FROM ods.sales_data
),
product_enriched AS (
    SELECT s.*, p.category_name
    FROM raw_sales s
    JOIN dim.product p ON s.product_id = p.product_id
),
daily_agg AS (
    SELECT sale_date, category_name, sum(amount) as total
    FROM product_enriched
    GROUP BY sale_date, category_name
)
INSERT INTO dws.daily_sales_metrics
SELECT * FROM daily_agg
"""

result = extract_lineage(sql)
# Source tables: {'ods.sales_data', 'dim.product'}  ✓ 追踪到真实源表
# CTE tables: {'raw_sales', 'product_enriched', 'daily_agg'}  ✓ CTE 被识别但排除
# Target tables: {'dws.daily_sales_metrics'}
```

血缘图将正确显示：`ods.sales_data` → `dws.daily_sales_metrics` 和 `dim.product` → `dws.daily_sales_metrics`，而不会出现断裂的中间 CTE 节点。

### Airflow Operator 使用

```python
from backend.airflow.data_lineage_operator import DataLineageOperator

etl_task = DataLineageOperator(
    task_id='etl_user_behavior',
    neo4j_uri='bolt://localhost:7687',
    neo4j_user='neo4j',
    neo4j_password='neo4j123',
    sql=etl_sql,
    dialect='hive',
    pre_execute_parse=True,   # 执行前解析
    post_execute_parse=True,  # 执行后解析
)
```

### 包装现有 Operator

```python
from backend.airflow.data_lineage_operator import DataLineageWrapper

lineage_wrapper = DataLineageWrapper(
    neo4j_uri='bolt://localhost:7687',
    neo4j_user='neo4j',
    neo4j_password='neo4j123',
    dialect='hive'
)

# 包装现有的 SparkSQLOperator
spark_task = SparkSubmitOperator(...)
lineage_task = lineage_wrapper.wrap_operator(
    operator=spark_task,
    sql=your_sql,
    task_id='spark_task_with_lineage'
)
```

### API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查 |
| GET | `/api/tables` | 获取所有表列表 |
| GET | `/api/lineage/full` | 获取完整血缘图谱 |
| GET | `/api/lineage/table/{name}` | 获取指定表的血缘 |
| GET | `/api/statistics` | 获取统计信息 |
| POST | `/api/parse/sql` | 解析 SQL 提取血缘 |
| POST | `/api/lineage/add` | 添加血缘关系 |
| DELETE | `/api/lineage/clear` | 清空所有数据 |

## 🎯 前端功能

### 1. 概览页面
- 数据表数量统计
- 血缘关系数量统计
- 数据表列表展示

### 2. 血缘图谱页面
- 完整血缘拓扑图展示
- 单表上下游血缘追溯
- 血缘深度控制（1-5层）
- 表搜索功能
- 图例说明（上游/当前/下游表）

### 3. SQL 解析页面
- 在线 SQL 编辑器
- 多方言支持
- 实时解析结果展示
- 一键保存血缘关系

## 🧪 运行测试

```bash
# SQL 解析器测试
cd examples
python test_sql_parser.py
```

## 🔧 技术栈

**后端**
- Apache Airflow - 工作流调度
- sqlglot - SQL 解析引擎
- Neo4j - 图数据库
- Flask - API 框架

**前端**
- React 18 - UI 框架
- React Flow - 图可视化
- Ant Design - UI 组件库
- Vite - 构建工具

## 📝 License

MIT License
