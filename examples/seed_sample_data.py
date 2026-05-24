import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.neo4j_client.neo4j_manager import Neo4jManager

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "neo4j123"


def seed_sample_data():
    print("Seeding sample lineage data...")

    sample_data = [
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
            "sources": ["dwd.user_info", "dwd.user_behavior_detail"],
            "targets": ["dws.user_retention_analysis"],
            "sql_type": "INSERT",
            "task_id": "etl_dws_retention",
            "dag_id": "user_data_pipeline"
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
            "sources": ["ods.product_catalog", "ods.inventory"],
            "targets": ["dwd.product_info"],
            "sql_type": "CREATE",
            "task_id": "etl_dwd_product_info",
            "dag_id": "product_data_pipeline"
        },
        {
            "sources": ["dwd.product_info", "dwd.order_info"],
            "targets": ["dws.product_performance"],
            "sql_type": "CREATE",
            "task_id": "etl_dws_product_perf",
            "dag_id": "product_data_pipeline"
        },
        {
            "sources": ["dws.product_performance", "dws.user_behavior_daily"],
            "targets": ["ads.recommendation_features"],
            "sql_type": "CREATE",
            "task_id": "etl_ads_recommendation",
            "dag_id": "ml_feature_pipeline"
        }
    ]

    try:
        with Neo4jManager(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD) as manager:
            print("Clearing existing data...")
            manager.clear_all()

            print("Creating lineage relationships...")
            for data in sample_data:
                manager.batch_create_lineage(
                    source_tables=set(data["sources"]),
                    target_tables=set(data["targets"]),
                    sql_type=data["sql_type"],
                    task_id=data["task_id"],
                    dag_id=data["dag_id"]
                )
                print(f"  Created: {data['sources']} -> {data['targets']}")

            stats = manager.get_statistics()
            print(f"\n✓ Sample data seeded successfully!")
            print(f"  Total tables: {stats['table_count']}")
            print(f"  Total relationships: {stats['relationship_count']}")

    except Exception as e:
        print(f"\n✗ Error seeding data: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    seed_sample_data()
