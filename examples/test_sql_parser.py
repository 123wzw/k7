import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.lineage.sql_parser import SQLParser, extract_lineage


def test_basic_select():
    print("=== Test 1: Basic SELECT ===")
    sql = """
    SELECT * FROM dwd.user_info
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"SQL type: {result.sql_type}")
    assert 'dwd.user_info' in result.source_tables
    assert len(result.target_tables) == 0
    print("✓ Passed\n")


def test_create_table_as_select():
    print("=== Test 2: CREATE TABLE AS SELECT ===")
    sql = """
    CREATE TABLE dws.user_summary AS
    SELECT
        u.user_id,
        count(o.order_id) as order_cnt
    FROM
        dwd.user_info u
    JOIN
        dwd.order_info o ON u.user_id = o.user_id
    GROUP BY
        u.user_id
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"SQL type: {result.sql_type}")
    assert 'dwd.user_info' in result.source_tables
    assert 'dwd.order_info' in result.source_tables
    assert 'dws.user_summary' in result.target_tables
    assert result.sql_type == 'CREATE'
    print("✓ Passed\n")


def test_cte_basic():
    print("=== Test 3: Basic CTE (WITH clause) ===")
    sql = """
    WITH temp_orders AS (
        SELECT user_id, count(*) as cnt
        FROM dwd.order_info
        GROUP BY user_id
    )
    INSERT INTO dws.user_order_stats
    SELECT
        u.user_id,
        u.user_name,
        t.cnt
    FROM
        dwd.user_info u
    JOIN
        temp_orders t ON u.user_id = t.user_id
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"CTE tables: {result.cte_tables}")
    assert 'dwd.user_info' in result.source_tables
    assert 'dwd.order_info' in result.source_tables
    assert 'temp_orders' in result.cte_tables
    assert 'temp_orders' not in result.source_tables
    assert 'dws.user_order_stats' in result.target_tables
    print("✓ Passed\n")


def test_cte_chain_dependency():
    print("=== Test 4: CTE Chain Dependency (CTE references another CTE) ===")
    sql = """
    WITH step1 AS (
        SELECT user_id, order_date
        FROM dwd.order_detail
        WHERE status = 'completed'
    ),
    step2 AS (
        SELECT user_id, count(*) as daily_count
        FROM step1
        GROUP BY user_id, order_date
    ),
    step3 AS (
        SELECT user_id, avg(daily_count) as avg_orders
        FROM step2
        GROUP BY user_id
    )
    CREATE TABLE dws.user_order_analysis AS
    SELECT
        u.*,
        s.avg_orders
    FROM dwd.user_profile u
    JOIN step3 s ON u.user_id = s.user_id
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"CTE tables: {result.cte_tables}")
    assert 'dwd.order_detail' in result.source_tables
    assert 'dwd.user_profile' in result.source_tables
    assert 'step1' in result.cte_tables
    assert 'step2' in result.cte_tables
    assert 'step3' in result.cte_tables
    assert 'step1' not in result.source_tables
    assert 'step2' not in result.source_tables
    assert 'step3' not in result.source_tables
    assert 'dws.user_order_analysis' in result.target_tables
    print("✓ Passed\n")


def test_cte_nested():
    print("=== Test 5: Nested CTE (CTE inside CTE) ===")
    sql = """
    WITH outer_cte AS (
        WITH inner_cte AS (
            SELECT product_id, sum(amount) as total
            FROM dwd.sales_transactions
            GROUP BY product_id
        )
        SELECT 
            p.category,
            sum(i.total) as category_total
        FROM dwd.product_catalog p
        JOIN inner_cte i ON p.product_id = i.product_id
        GROUP BY p.category
    )
    INSERT INTO dws.category_sales_summary
    SELECT * FROM outer_cte
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"CTE tables: {result.cte_tables}")
    assert 'dwd.sales_transactions' in result.source_tables
    assert 'dwd.product_catalog' in result.source_tables
    assert 'inner_cte' in result.cte_tables
    assert 'outer_cte' in result.cte_tables
    assert 'inner_cte' not in result.source_tables
    assert 'outer_cte' not in result.source_tables
    assert 'dws.category_sales_summary' in result.target_tables
    print("✓ Passed\n")


def test_cte_with_subquery():
    print("=== Test 6: CTE with Subquery ===")
    sql = """
    WITH user_stats AS (
        SELECT 
            user_id,
            (SELECT count(*) FROM dwd.order_info o WHERE o.user_id = u.user_id) as order_count
        FROM dwd.user_info u
    )
    CREATE TABLE dws.user_analysis AS
    SELECT * FROM user_stats
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"CTE tables: {result.cte_tables}")
    assert 'dwd.user_info' in result.source_tables
    assert 'dwd.order_info' in result.source_tables
    assert 'user_stats' in result.cte_tables
    assert 'user_stats' not in result.source_tables
    assert 'dws.user_analysis' in result.target_tables
    print("✓ Passed\n")


def test_cte_multiple_references():
    print("=== Test 7: Multiple CTEs with Cross References ===")
    sql = """
    WITH orders_2024 AS (
        SELECT * FROM dwd.order_info WHERE year(order_date) = 2024
    ),
    users_active AS (
        SELECT user_id FROM dwd.user_info WHERE is_active = 1
    ),
    user_orders AS (
        SELECT u.user_id, count(o.order_id) as cnt
        FROM users_active u
        JOIN orders_2024 o ON u.user_id = o.user_id
        GROUP BY u.user_id
    )
    INSERT INTO dws.active_user_orders
    SELECT * FROM user_orders
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"CTE tables: {result.cte_tables}")
    assert 'dwd.order_info' in result.source_tables
    assert 'dwd.user_info' in result.source_tables
    assert 'orders_2024' in result.cte_tables
    assert 'users_active' in result.cte_tables
    assert 'user_orders' in result.cte_tables
    assert 'orders_2024' not in result.source_tables
    assert 'users_active' not in result.source_tables
    assert 'user_orders' not in result.source_tables
    assert 'dws.active_user_orders' in result.target_tables
    print("✓ Passed\n")


def test_cte_with_join_and_union():
    print("=== Test 8: CTE with JOIN and UNION ===")
    sql = """
    WITH north_orders AS (
        SELECT order_id, amount FROM dwd.north_region_sales
    ),
    south_orders AS (
        SELECT order_id, amount FROM dwd.south_region_sales
    ),
    all_orders AS (
        SELECT * FROM north_orders
        UNION ALL
        SELECT * FROM south_orders
    )
    CREATE TABLE dws.total_sales AS
    SELECT
        sum(amount) as total_amount
    FROM all_orders
    JOIN dwd.order_details d ON all_orders.order_id = d.order_id
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"CTE tables: {result.cte_tables}")
    assert 'dwd.north_region_sales' in result.source_tables
    assert 'dwd.south_region_sales' in result.source_tables
    assert 'dwd.order_details' in result.source_tables
    assert 'north_orders' in result.cte_tables
    assert 'south_orders' in result.cte_tables
    assert 'all_orders' in result.cte_tables
    assert 'dws.total_sales' in result.target_tables
    print("✓ Passed\n")


def test_multiple_joins():
    print("=== Test 9: Multiple JOINs ===")
    sql = """
    CREATE TABLE dws.sales_analysis AS
    SELECT
        o.order_id,
        c.customer_name,
        p.product_name,
        s.store_name
    FROM
        dwd.orders o
    JOIN dwd.customers c ON o.customer_id = c.customer_id
    JOIN dwd.products p ON o.product_id = p.product_id
    JOIN dwd.stores s ON o.store_id = s.store_id
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    assert 'dwd.orders' in result.source_tables
    assert 'dwd.customers' in result.source_tables
    assert 'dwd.products' in result.source_tables
    assert 'dwd.stores' in result.source_tables
    assert 'dws.sales_analysis' in result.target_tables
    print("✓ Passed\n")


def test_spark_sql_dialect():
    print("=== Test 10: Spark SQL Dialect ===")
    sql = """
    CREATE TABLE IF NOT EXISTS dws.user_metrics
    USING parquet
    PARTITIONED BY (dt)
    AS
    SELECT
        user_id,
        count(*) as visit_count,
        dt
    FROM
        dwd.user_behavior
    GROUP BY
        user_id,
        dt
    """
    result = extract_lineage(sql, dialect='spark')
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    assert 'dwd.user_behavior' in result.source_tables
    assert 'dws.user_metrics' in result.target_tables
    print("✓ Passed\n")


def test_update_statement():
    print("=== Test 11: UPDATE Statement ===")
    sql = """
    UPDATE dwd.user_info
    SET user_level = 'VIP'
    WHERE total_spend > 1000
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"SQL type: {result.sql_type}")
    assert 'dwd.user_info' in result.target_tables
    assert result.sql_type == 'UPDATE'
    print("✓ Passed\n")


def test_merge_statement():
    print("=== Test 12: MERGE Statement ===")
    sql = """
    MERGE INTO dws.customer_summary t
    USING dwd.customer_updates s
    ON t.customer_id = s.customer_id
    WHEN MATCHED THEN
        UPDATE SET t.last_visit = s.last_visit
    WHEN NOT MATCHED THEN
        INSERT (customer_id, first_visit, last_visit)
        VALUES (s.customer_id, s.first_visit, s.last_visit)
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"SQL type: {result.sql_type}")
    assert 'dwd.customer_updates' in result.source_tables
    assert 'dws.customer_summary' in result.target_tables
    assert result.sql_type == 'MERGE'
    print("✓ Passed\n")


def test_cte_complex_data_warehouse():
    print("=== Test 13: Complex Data Warehouse ETL with CTEs ===")
    sql = """
    WITH raw_sales AS (
        SELECT
            sale_id,
            product_id,
            customer_id,
            sale_date,
            quantity,
            unit_price
        FROM ods.sales_data
        WHERE is_valid = 1
    ),
    product_enriched AS (
        SELECT
            s.*,
            p.product_name,
            p.category_id,
            p.category_name
        FROM raw_sales s
        LEFT JOIN dim.product p ON s.product_id = p.product_id
    ),
    customer_enriched AS (
        SELECT
            pe.*,
            c.customer_name,
            c.customer_segment,
            c.region
        FROM product_enriched pe
        LEFT JOIN dim.customer c ON pe.customer_id = c.customer_id
    ),
    daily_agg AS (
        SELECT
            sale_date,
            region,
            category_id,
            category_name,
            customer_segment,
            count(distinct customer_id) as customer_count,
            sum(quantity) as total_quantity,
            sum(quantity * unit_price) as total_revenue
        FROM customer_enriched
        GROUP BY
            sale_date,
            region,
            category_id,
            category_name,
            customer_segment
    )
    INSERT INTO dws.daily_sales_metrics
    SELECT * FROM daily_agg
    """
    result = extract_lineage(sql)
    print(f"Source tables: {result.source_tables}")
    print(f"Target tables: {result.target_tables}")
    print(f"CTE tables: {result.cte_tables}")
    assert 'ods.sales_data' in result.source_tables
    assert 'dim.product' in result.source_tables
    assert 'dim.customer' in result.source_tables
    assert 'raw_sales' in result.cte_tables
    assert 'product_enriched' in result.cte_tables
    assert 'customer_enriched' in result.cte_tables
    assert 'daily_agg' in result.cte_tables
    assert 'raw_sales' not in result.source_tables
    assert 'product_enriched' not in result.source_tables
    assert 'customer_enriched' not in result.source_tables
    assert 'daily_agg' not in result.source_tables
    assert 'dws.daily_sales_metrics' in result.target_tables
    print("✓ Passed\n")


if __name__ == '__main__':
    print("Running SQL Parser Tests with Enhanced CTE Support...\n")

    tests = [
        test_basic_select,
        test_create_table_as_select,
        test_cte_basic,
        test_cte_chain_dependency,
        test_cte_nested,
        test_cte_with_subquery,
        test_cte_multiple_references,
        test_cte_with_join_and_union,
        test_multiple_joins,
        test_spark_sql_dialect,
        test_update_statement,
        test_merge_statement,
        test_cte_complex_data_warehouse,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"\n✗ Test {test.__name__} failed: {e}")
            failed += 1
        except Exception as e:
            print(f"\n✗ Test {test.__name__} error: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print("=" * 60)
    print(f"Tests Summary: {passed} passed, {failed} failed")
    print("=" * 60)

    if failed > 0:
        sys.exit(1)
