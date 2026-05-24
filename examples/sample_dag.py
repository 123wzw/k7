from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.dummy import DummyOperator
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.airflow.data_lineage_operator import DataLineageOperator, DataLineageWrapper

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "neo4j123"

default_args = {
    'owner': 'airflow',
    'depends_on_past': False,
    'email_on_failure': False,
    'email_on_retry': False,
    'retries': 1,
    'retry_delay': timedelta(minutes=5),
}

with DAG(
    'data_lineage_example_dag',
    default_args=default_args,
    description='Example DAG with data lineage tracking',
    schedule_interval=timedelta(days=1),
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['lineage', 'example'],
) as dag:

    start = DummyOperator(task_id='start')

    etl_user_behavior_sql = """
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
    GROUP BY
        u.user_id,
        u.user_name
    """

    etl_user_behavior = DataLineageOperator(
        task_id='etl_user_behavior_daily',
        neo4j_uri=NEO4J_URI,
        neo4j_user=NEO4J_USER,
        neo4j_password=NEO4J_PASSWORD,
        sql=etl_user_behavior_sql,
        dialect='hive',
        pre_execute_parse=True,
        post_execute_parse=True,
    )

    etl_retention_sql = """
    INSERT INTO dws.user_retention_analysis
    SELECT
        ur.user_id,
        ur.register_date,
        ur.retention_day,
        ui.user_level
    FROM
        dwd.user_retention_detail ur
    JOIN
        dwd.user_info ui ON ur.user_id = ui.user_id
    """

    etl_retention = DataLineageOperator(
        task_id='etl_user_retention',
        neo4j_uri=NEO4J_URI,
        neo4j_user=NEO4J_USER,
        neo4j_password=NEO4J_PASSWORD,
        sql=etl_retention_sql,
        dialect='hive',
    )

    sales_summary_sql = """
    CREATE TABLE dws.sales_summary AS
    SELECT
        o.order_date,
        o.product_id,
        p.product_name,
        sum(o.quantity) AS total_quantity,
        sum(o.amount) AS total_amount
    FROM
        dwd.order_detail o
    JOIN
        dwd.product_info p ON o.product_id = p.product_id
    GROUP BY
        o.order_date,
        o.product_id,
        p.product_name
    """

    sales_summary = DataLineageOperator(
        task_id='etl_sales_summary',
        neo4j_uri=NEO4J_URI,
        neo4j_user=NEO4J_USER,
        neo4j_password=NEO4J_PASSWORD,
        sql=sales_summary_sql,
        dialect='hive',
    )

    end = DummyOperator(task_id='end')

    start >> etl_user_behavior >> etl_retention >> end
    start >> sales_summary >> end
