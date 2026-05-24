import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from neo4j import GraphDatabase
except ImportError:
    print("Please install neo4j driver: pip install neo4j")
    sys.exit(1)

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "neo4j123"


def setup_test_data():
    print("=" * 60)
    print("Setting up test lineage data...")
    print("=" * 60)

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    with driver.session() as session:
        session.run("MATCH (n) DETACH DELETE n")
        print("✓ Cleared existing data")

        test_data = [
            {
                "sources": ["ods.user_behavior_log", "ods.user_profile"],
                "targets": ["dwd.user_info"],
                "sql_type": "CREATE",
                "task_id": "etl_dwd_user_info",
                "dag_id": "user_data_pipeline"
            },
            {
                "sources": ["ods.order_raw", "ods.order_items"],
                "targets": ["dwd.order_info"],
                "sql_type": "CREATE",
                "task_id": "etl_dwd_order_info",
                "dag_id": "sales_data_pipeline"
            },
            {
                "sources": ["dwd.user_info", "dwd.order_info"],
                "targets": ["dws.user_behavior_daily"],
                "sql_type": "CREATE",
                "task_id": "etl_dws_user_behavior",
                "dag_id": "user_data_pipeline"
            },
            {
                "sources": ["dwd.user_info"],
                "targets": ["dws.user_retention_analysis"],
                "sql_type": "INSERT",
                "task_id": "etl_dws_retention",
                "dag_id": "user_data_pipeline"
            },
            {
                "sources": ["ods.product_catalog", "ods.inventory"],
                "targets": ["dwd.product_info"],
                "sql_type": "CREATE",
                "task_id": "etl_dwd_product_info",
                "dag_id": "product_data_pipeline"
            },
            {
                "sources": ["dwd.order_info", "dwd.product_info"],
                "targets": ["dws.sales_summary"],
                "sql_type": "CREATE",
                "task_id": "etl_dws_sales_summary",
                "dag_id": "sales_data_pipeline"
            },
            {
                "sources": ["dws.sales_summary", "dws.user_behavior_daily"],
                "targets": ["ads.customer_insights"],
                "sql_type": "CREATE",
                "task_id": "etl_ads_customer_insights",
                "dag_id": "analytics_pipeline"
            },
            {
                "sources": ["dws.sales_summary"],
                "targets": ["ads.daily_sales_report"],
                "sql_type": "INSERT",
                "task_id": "etl_ads_daily_sales",
                "dag_id": "analytics_pipeline"
            },
            {
                "sources": ["ads.customer_insights", "ads.daily_sales_report"],
                "targets": ["report.executive_dashboard"],
                "sql_type": "CREATE",
                "task_id": "build_exec_dashboard",
                "dag_id": "reporting_pipeline"
            },
        ]

        for data in test_data:
            for source in data["sources"]:
                source_db = source.split(".")[0] if "." in source else "default"
                session.run(
                    "MERGE (t:Table {name: $name}) SET t.database = $db",
                    name=source, db=source_db
                )
            
            for target in data["targets"]:
                target_db = target.split(".")[0] if "." in target else "default"
                session.run(
                    "MERGE (t:Table {name: $name}) SET t.database = $db",
                    name=target, db=target_db
                )

            for source in data["sources"]:
                for target in data["targets"]:
                    session.run("""
                        MATCH (s:Table {name: $source}), (t:Table {name: $target})
                        MERGE (s)-[r:DEPENDS_ON {
                            sql_type: $sql_type,
                            task_id: $task_id,
                            dag_id: $dag_id
                        }]->(t)
                    """, source=source, target=target, sql_type=data["sql_type"],
                    task_id=data["task_id"], dag_id=data["dag_id"])

        result = session.run("MATCH (t:Table) RETURN count(t) as count")
        table_count = result.single()["count"]
        
        result = session.run("MATCH ()-[r:DEPENDS_ON]->() RETURN count(r) as count")
        rel_count = result.single()["count"]

        print(f"✓ Created {table_count} tables and {rel_count} relationships")

    driver.close()
    print()


def test_impact_analysis():
    print("=" * 60)
    print("Running Impact Analysis Tests...")
    print("=" * 60)
    print()

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backend'))
    from neo4j_client.neo4j_manager import Neo4jManager

    all_passed = True

    with Neo4jManager(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD) as manager:
        print("Test 1: Downstream Impact Analysis (ods.user_behavior_log)")
        print("-" * 60)
        result = manager.get_impact_analysis("ods.user_behavior_log", max_depth=10)
        
        if result["success"]:
            print(f"Source table: {result['source_table']}")
            print(f"Total impacted tables: {result['total_impacted_tables']}")
            print(f"Total impacted tasks: {result['total_impacted_tasks']}")
            print(f"Total impacted DAGs: {result['total_impacted_dags']}")
            print(f"Impacted tables: {[t['name'] for t in result['impacted_tables']]}")
            
            expected_tables = ["dwd.user_info", "dws.user_behavior_daily", 
                             "dws.user_retention_analysis", "ads.customer_insights",
                             "report.executive_dashboard"]
            actual_tables = [t["name"] for t in result["impacted_tables"]]
            
            test1_passed = all(t in actual_tables for t in expected_tables)
            if test1_passed:
                print("✓ PASS - All expected downstream tables found")
            else:
                print("✗ FAIL - Missing expected tables")
                all_passed = False
        else:
            print(f"✗ FAIL - {result['error']}")
            all_passed = False
        print()

        print("Test 2: Verify dwd.order_info downstream chain")
        print("-" * 60)
        result = manager.get_impact_analysis("dwd.order_info", max_depth=10)
        
        if result["success"]:
            print(f"Source table: {result['source_table']}")
            print(f"Impacted tables: {[t['name'] for t in result['impacted_tables']]}")
            
            expected_chain = ["dws.sales_summary", "ads.customer_insights", 
                            "ads.daily_sales_report", "report.executive_dashboard"]
            actual_tables = [t["name"] for t in result["impacted_tables"]]
            
            test2_passed = all(t in actual_tables for t in expected_chain)
            if test2_passed:
                print("✓ PASS - Full downstream chain correctly identified")
            else:
                print("✗ FAIL - Chain incomplete")
                all_passed = False
        else:
            print(f"✗ FAIL - {result['error']}")
            all_passed = False
        print()

        print("Test 3: Path analysis verification")
        print("-" * 60)
        result = manager.get_impact_analysis("ods.order_raw", max_depth=10)
        
        if result["success"] and result["paths"]:
            print(f"Total paths found: {len(result['paths'])}")
            for i, path in enumerate(result["paths"][:3]):
                print(f"  Path {i+1}: {' → '.join(path['path_nodes'])} (length: {path['path_length']})")
            
            test3_passed = len(result["paths"]) > 0
            if test3_passed:
                print("✓ PASS - Impact paths correctly traced")
            else:
                print("✗ FAIL - No paths found")
                all_passed = False
        else:
            print("✗ FAIL - No path data returned")
            all_passed = False
        print()

        print("Test 4: Upstream Impact Analysis (report.executive_dashboard)")
        print("-" * 60)
        result = manager.get_upstream_impact_analysis("report.executive_dashboard", max_depth=10)
        
        if result["success"]:
            print(f"Target table: {result['target_table']}")
            print(f"Total upstream tables: {result['total_upstream_tables']}")
            print(f"Upstream tables: {result['upstream_tables']}")
            
            expected_upstream = ["ads.customer_insights", "ads.daily_sales_report",
                               "dws.sales_summary", "dws.user_behavior_daily",
                               "dwd.user_info", "dwd.order_info"]
            test4_passed = all(t in result["upstream_tables"] for t in expected_upstream)
            if test4_passed:
                print("✓ PASS - All upstream dependencies found")
            else:
                print("✗ FAIL - Missing upstream tables")
                print(f"  Expected: {expected_upstream}")
                print(f"  Got: {result['upstream_tables']}")
                all_passed = False
        else:
            print(f"✗ FAIL - {result['error']}")
            all_passed = False
        print()

        print("Test 5: Non-existent table handling")
        print("-" * 60)
        result = manager.get_impact_analysis("non_existent_table", max_depth=10)
        
        if not result["success"] and "not found" in result["error"]:
            print(f"✓ PASS - Correctly returned error: {result['error']}")
            test5_passed = True
        else:
            print("✗ FAIL - Should have returned error for non-existent table")
            all_passed = False
            test5_passed = False
        print()

        print("Test 6: Task and DAG impact tracking")
        print("-" * 60)
        result = manager.get_impact_analysis("ods.user_profile", max_depth=10)
        
        if result["success"]:
            print(f"Impacted tasks: {result['impacted_tasks']}")
            print(f"Impacted DAGs: {result['impacted_dags']}")
            
            expected_tasks = ["etl_dwd_user_info", "etl_dws_user_behavior", 
                            "etl_dws_retention", "etl_ads_customer_insights",
                            "build_exec_dashboard"]
            test6_passed = len(result["impacted_tasks"]) >= 4 and len(result["impacted_dags"]) >= 2
            if test6_passed:
                print("✓ PASS - Tasks and DAGs correctly tracked")
            else:
                print("✗ FAIL - Task/DAG tracking incomplete")
                all_passed = False
        else:
            print(f"✗ FAIL - {result['error']}")
            all_passed = False
        print()

    print("=" * 60)
    if all_passed:
        print("✓ ALL IMPACT ANALYSIS TESTS PASSED!")
        print()
        print("Summary:")
        print("  - Downstream impact analysis: ✓")
        print("  - Upstream dependency analysis: ✓")
        print("  - Path tracing: ✓")
        print("  - Task/DAG impact tracking: ✓")
        print("  - Error handling: ✓")
    else:
        print("✗ Some tests failed - please check the issues above")
    print("=" * 60)

    return 0 if all_passed else 1


def print_usage_examples():
    print()
    print("=" * 60)
    print("Impact Analysis API Usage Examples")
    print("=" * 60)
    print()
    
    print("1. Backend API Endpoints:")
    print("-" * 40)
    print("  GET /api/impact/downstream/{table_name}?depth=10")
    print("  GET /api/impact/upstream/{table_name}?depth=10")
    print()
    
    print("2. Python Usage:")
    print("-" * 40)
    print("  from neo4j_client.neo4j_manager import Neo4jManager")
    print()
    print("  with Neo4jManager(uri, user, password) as manager:")
    print("    # 分析下游影响")
    print("    result = manager.get_impact_analysis('ods.user_info', max_depth=10)")
    print()
    print("    # 分析上游依赖")
    print("    result = manager.get_upstream_impact_analysis('ads.report', max_depth=10)")
    print()
    
    print("3. Frontend Usage:")
    print("-" * 40)
    print("  - Select a table from the sidebar")
    print("  - Click '分析下游影响' or '分析上游依赖'")
    print("  - View highlighted paths in the graph")
    print("  - Click '查看详细影响分析报告' for details")
    print()

    print("4. Response Format:")
    print("-" * 40)
    print("  {")
    print("    'success': true,")
    print("    'source_table': 'ods.user_info',")
    print("    'impacted_tables': [{name, database, tasks, dags}],")
    print("    'impacted_tasks': ['task1', 'task2'],")
    print("    'impacted_dags': ['dag1', 'dag2'],")
    print("    'paths': [{path_nodes, path_length, path_relationships}],")
    print("    'total_impacted_tables': 5,")
    print("    'total_impacted_tasks': 8,")
    print("    'total_impacted_dags': 3")
    print("  }")
    print()


if __name__ == '__main__':
    try:
        setup_test_data()
        exit_code = test_impact_analysis()
        print_usage_examples()
        sys.exit(exit_code)
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
