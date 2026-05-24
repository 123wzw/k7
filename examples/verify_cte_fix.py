import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from backend.lineage.sql_parser import SQLParser, extract_lineage
except ImportError as e:
    print(f"Import error: {e}")
    print("Please install sqlglot first: pip install sqlglot")
    sys.exit(1)


def print_test_result(test_name, passed, details=""):
    status = "✓ PASS" if passed else "✗ FAIL"
    print(f"{status} - {test_name}")
    if details:
        print(f"  {details}")
    print()


def run_verification():
    print("=" * 60)
    print("Verifying CTE Support Fix for Data Lineage Parser")
    print("=" * 60)
    print()

    all_passed = True

    print("Test 1: Basic CTE (source tables should be traced through CTE)")
    sql1 = """
    WITH temp_orders AS (
        SELECT user_id, count(*) as cnt
        FROM dwd.order_info
        GROUP BY user_id
    )
    INSERT INTO dws.user_order_stats
    SELECT
        u.user_id,
        t.cnt
    FROM dwd.user_info u
    JOIN temp_orders t ON u.user_id = t.user_id
    """
    result1 = extract_lineage(sql1)
    test1_passed = (
        'dwd.user_info' in result1.source_tables and
        'dwd.order_info' in result1.source_tables and
        'temp_orders' in result1.cte_tables and
        'temp_orders' not in result1.source_tables and
        'dws.user_order_stats' in result1.target_tables
    )
    details1 = f"""
  Source tables: {sorted(result1.source_tables)}
  CTE tables: {sorted(result1.cte_tables)}
  Target tables: {sorted(result1.target_tables)}
  Expected sources: dwd.user_info, dwd.order_info
  Expected CTE: temp_orders
  Expected target: dws.user_order_stats
    """.strip()
    print_test_result("Basic CTE lineage tracing", test1_passed, details1)
    all_passed = all_passed and test1_passed

    print("Test 2: CTE Chain Dependency (step1 -> step2 -> step3)")
    sql2 = """
    WITH step1 AS (
        SELECT user_id FROM dwd.order_detail
    ),
    step2 AS (
        SELECT user_id, count(*) as cnt FROM step1 GROUP BY user_id
    ),
    step3 AS (
        SELECT user_id FROM step2 WHERE cnt > 5
    )
    CREATE TABLE dws.result AS
    SELECT * FROM step3 JOIN dwd.users ON step3.user_id = dwd.users.id
    """
    result2 = extract_lineage(sql2)
    test2_passed = (
        'dwd.order_detail' in result2.source_tables and
        'dwd.users' in result2.source_tables and
        'step1' in result2.cte_tables and
        'step2' in result2.cte_tables and
        'step3' in result2.cte_tables and
        'step1' not in result2.source_tables and
        'step2' not in result2.source_tables and
        'step3' not in result2.source_tables
    )
    details2 = f"""
  Source tables: {sorted(result2.source_tables)}
  CTE tables: {sorted(result2.cte_tables)}
  CTEs should NOT appear in source tables
    """.strip()
    print_test_result("CTE chain dependency resolution", test2_passed, details2)
    all_passed = all_passed and test2_passed

    print("Test 3: Nested CTE (CTE inside CTE)")
    sql3 = """
    WITH outer_cte AS (
        WITH inner_cte AS (
            SELECT product_id, sum(amount) as total
            FROM dwd.sales_transactions
            GROUP BY product_id
        )
        SELECT p.category, sum(i.total)
        FROM dwd.product_catalog p
        JOIN inner_cte i ON p.product_id = i.product_id
        GROUP BY p.category
    )
    INSERT INTO dws.category_summary
    SELECT * FROM outer_cte
    """
    result3 = extract_lineage(sql3)
    test3_passed = (
        'dwd.sales_transactions' in result3.source_tables and
        'dwd.product_catalog' in result3.source_tables and
        'inner_cte' in result3.cte_tables and
        'outer_cte' in result3.cte_tables and
        'inner_cte' not in result3.source_tables and
        'outer_cte' not in result3.source_tables
    )
    details3 = f"""
  Source tables: {sorted(result3.source_tables)}
  CTE tables: {sorted(result3.cte_tables)}
  Nested CTEs should be properly detected and resolved
    """.strip()
    print_test_result("Nested CTE support", test3_passed, details3)
    all_passed = all_passed and test3_passed

    print("Test 4: CTE with Subquery inside")
    sql4 = """
    WITH user_stats AS (
        SELECT
            user_id,
            (SELECT count(*) FROM dwd.orders o WHERE o.user_id = u.user_id) as order_count
        FROM dwd.users u
    )
    CREATE TABLE dws.analysis AS
    SELECT * FROM user_stats
    """
    result4 = extract_lineage(sql4)
    test4_passed = (
        'dwd.users' in result4.source_tables and
        'dwd.orders' in result4.source_tables and
        'user_stats' in result4.cte_tables and
        'user_stats' not in result4.source_tables
    )
    details4 = f"""
  Source tables: {sorted(result4.source_tables)}
  CTE tables: {sorted(result4.cte_tables)}
  Subquery tables inside CTE should be traced
    """.strip()
    print_test_result("CTE with subquery", test4_passed, details4)
    all_passed = all_passed and test4_passed

    print("Test 5: Complex Data Warehouse ETL with multiple CTEs")
    sql5 = """
    WITH raw_sales AS (
        SELECT * FROM ods.sales_data WHERE is_valid = 1
    ),
    product_enriched AS (
        SELECT s.*, p.category_name
        FROM raw_sales s
        LEFT JOIN dim.product p ON s.product_id = p.product_id
    ),
    customer_enriched AS (
        SELECT pe.*, c.region
        FROM product_enriched pe
        LEFT JOIN dim.customer c ON pe.customer_id = c.customer_id
    ),
    daily_agg AS (
        SELECT
            sale_date,
            region,
            category_name,
            sum(amount) as total_revenue
        FROM customer_enriched
        GROUP BY sale_date, region, category_name
    )
    INSERT INTO dws.daily_sales_metrics
    SELECT * FROM daily_agg
    """
    result5 = extract_lineage(sql5)
    test5_passed = (
        'ods.sales_data' in result5.source_tables and
        'dim.product' in result5.source_tables and
        'dim.customer' in result5.source_tables and
        len(result5.cte_tables) == 4 and
        all(cte not in result5.source_tables for cte in result5.cte_tables)
    )
    details5 = f"""
  Source tables: {sorted(result5.source_tables)}
  CTE tables: {sorted(result5.cte_tables)}
  All intermediate CTEs resolved to real source tables
    """.strip()
    print_test_result("Complex multi-CTE ETL pipeline", test5_passed, details5)
    all_passed = all_passed and test5_passed

    print("=" * 60)
    if all_passed:
        print("✓ ALL TESTS PASSED - CTE Support Fix Verified!")
        print("\nSummary of improvements:")
        print("  - CTEs are properly detected and excluded from source tables")
        print("  - CTE chain dependencies are resolved recursively (A→B→C→real_table)")
        print("  - Nested CTEs (WITH inside WITH) are supported")
        print("  - Subqueries inside CTEs are traced correctly")
        print("  - Multiple cross-referencing CTEs are handled")
        print("  - Lineage graph is now complete with no breaks!")
    else:
        print("✗ Some tests failed - please check the issues above")
    print("=" * 60)

    return 0 if all_passed else 1


if __name__ == '__main__':
    sys.exit(run_verification())
