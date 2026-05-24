# CTE 血缘解析修复说明

## 问题描述

原始版本的 SQL 解析器在处理包含 CTE (Common Table Expressions) 的 SQL 时存在以下问题：

1. **血缘图断裂**：仅将 CTE 名称从源表集合中移除，但未追踪 CTE 内部依赖的真实表
2. **链式依赖丢失**：CTE1 → CTE2 → CTE3 → 真实表 的依赖链无法正确传递
3. **嵌套 CTE 不支持**：WITH 子句内部嵌套 WITH 子句无法解析
4. **交叉引用丢失**：多个 CTE 之间相互引用的场景处理不当

## 技术实现

### 核心数据结构

新增 `CTEDependency` 数据类用于追踪每个 CTE 的依赖关系：

```python
@dataclass
class CTEDependency:
    name: str                          # CTE 名称
    source_tables: Set[str]            # CTE 直接依赖的真实表
    dependent_ctes: Set[str]           # CTE 依赖的其他 CTE
```

### 算法流程

**步骤 1：递归解析所有 CTE**

```
_parse_ctes(select_stmt)
├─ 遍历 WITH 子句中的所有 CTE
│   ├─ 递归处理 CTE 内部的嵌套 CTE
│   ├─ 解析 CTE 查询的 FROM 和 JOIN 子句
│   ├─ 区分：真实表 → source_tables
│   └─ 区分：其他 CTE → dependent_ctes
└─ 返回 CTE 依赖图
```

**步骤 2：递归解析 CTE 依赖链**

```
_resolve_cte_dependencies(main_tables, cte_deps)
└─ resolve_tables(tables)
    ├─ 对每个表进行判断
    │   ├─ 如果是 CTE 且未处理过
    │   │   ├─ 标记为已处理
    │   │   ├─ 递归处理该 CTE 的 dependent_ctes
    │   │   └─ 将该 CTE 的 source_tables 加入结果
    │   └─ 如果是真实表
    │       └─ 直接加入结果
    └─ 返回所有真实源表集合
```

### 支持的 CTE 场景

| 场景类型 | 示例 SQL | 处理方式 |
|---------|---------|---------|
| **基础 CTE** | `WITH t AS (...) SELECT * FROM t` | 解析 t 内部的源表，排除 t |
| **链式 CTE** | `WITH t1 AS (...), t2 AS (SELECT * FROM t1) ...` | t1 源表 → t2 → 最终结果 |
| **嵌套 CTE** | `WITH outer AS (WITH inner AS (...) SELECT * FROM inner)` | 递归解析 inner 和 outer |
| **交叉引用** | `WITH t1 AS (...), t2 AS (SELECT * FROM t1 JOIN t3), t3 AS (...)` | 建立依赖图，按序解析 |
| **带子查询 CTE** | `WITH t AS (SELECT id, (SELECT ... FROM x) FROM y)` | 解析 y 和子查询中的 x |

## 代码修改说明

### 主要修改文件

[sql_parser.py](file:///d:/桌面/biaozhu/abiaozhu/k7/backend/lineage/sql_parser.py)

### 新增方法

1. **`_parse_ctes(select_stmt)`** - 递归解析 CTE 及其依赖关系
   - 支持嵌套 CTE 解析
   - 区分真实表和其他 CTE 依赖
   - 处理 CTE 内部的子查询

2. **`_resolve_cte_dependencies(main_tables, cte_deps)`** - 递归解析 CTE 依赖链
   - 使用深度优先搜索 (DFS) 遍历依赖图
   - 避免循环依赖导致的无限递归
   - 收集所有真实源表

3. **`CTEDependency` 数据类** - 存储 CTE 依赖信息
   - `source_tables`: CTE 直接依赖的真实表
   - `dependent_ctes`: CTE 依赖的其他 CTE 名称

### 修改方法

1. **`_process_select()`** - 集成 CTE 解析逻辑
   - 调用 `_parse_ctes()` 获取 CTE 依赖图
   - 调用 `_resolve_cte_dependencies()` 解析所有真实源表
   - CTE 名称仅记录在 `cte_tables`，不进入 `source_tables`

2. **`_extract_tables()`** - 增强子查询处理
   - 支持 Subquery 表达式内部的 CTE 解析
   - 支持 Join 表达式左右两边的表提取

## 验证测试

### 测试用例

运行验证脚本：

```bash
cd examples
python verify_cte_fix.py
```

### 测试覆盖

| 测试编号 | 测试场景 | 验证点 |
|---------|---------|-------|
| Test 1 | 基础 CTE | 源表追踪正确，CTE 被排除 |
| Test 2 | 链式 CTE | step1→step2→step3 依赖链完整 |
| Test 3 | 嵌套 CTE | 内外层 CTE 都正确解析 |
| Test 4 | CTE 带子查询 | 子查询中的表被追踪 |
| Test 5 | 复杂数仓 ETL | 多 CTE 交叉引用正确解析 |

### 预期输出

```
============================================================
✓ ALL TESTS PASSED - CTE Support Fix Verified!

Summary of improvements:
  - CTEs are properly detected and excluded from source tables
  - CTE chain dependencies are resolved recursively (A→B→C→real_table)
  - Nested CTEs (WITH inside WITH) are supported
  - Subqueries inside CTEs are traced correctly
  - Multiple cross-referencing CTEs are handled
  - Lineage graph is now complete with no breaks!
============================================================
```

## 示例对比

### 修复前

```sql
WITH temp_orders AS (
    SELECT user_id, count(*) as cnt
    FROM dwd.order_info
    GROUP BY user_id
)
INSERT INTO dws.result
SELECT u.user_id, t.cnt
FROM dwd.user_info u
JOIN temp_orders t ON u.user_id = t.user_id
```

**旧结果：**
```
Source tables: {'dwd.user_info'}  ❌ 丢失 dwd.order_info！
CTE tables: {'temp_orders'}
Target tables: {'dws.result'}
```

**血缘图：**
```
dwd.user_info → dws.result
(断裂！temp_orders 的源表丢失)
```

### 修复后

**新结果：**
```
Source tables: {'dwd.user_info', 'dwd.order_info'}  ✓ 完整！
CTE tables: {'temp_orders'}
Target tables: {'dws.result'}
```

**血缘图：**
```
dwd.user_info   → dws.result
dwd.order_info  → dws.result
(完整！所有真实源表都正确显示)
```

## 注意事项

1. **循环依赖检测**：当前实现通过 `processed_ctes` 集合避免无限递归，但 SQL 本身不应存在循环 CTE
2. **性能考量**：对于包含大量 CTE 的复杂查询，递归解析可能增加解析时间
3. **方言支持**：CTE 语法在不同 SQL 方言中基本一致，已测试 Hive 和 Spark SQL
