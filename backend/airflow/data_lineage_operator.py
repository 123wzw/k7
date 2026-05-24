from airflow.models.baseoperator import BaseOperator
from airflow.utils.decorators import apply_defaults
from typing import Optional, List, Dict, Any, Callable
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lineage.sql_parser import SQLParser, LineageResult
from neo4j_client.neo4j_manager import Neo4jManager


class DataLineageOperator(BaseOperator):
    template_fields = ('sql', 'sql_file_path')
    template_ext = ('.sql', '.hql')

    @apply_defaults
    def __init__(
        self,
        neo4j_uri: str,
        neo4j_user: str,
        neo4j_password: str,
        sql: Optional[str] = None,
        sql_file_path: Optional[str] = None,
        dialect: str = "hive",
        pre_execute_parse: bool = True,
        post_execute_parse: bool = True,
        actual_operator: Optional[BaseOperator] = None,
        *args,
        **kwargs
    ):
        super().__init__(*args, **kwargs)
        self.neo4j_uri = neo4j_uri
        self.neo4j_user = neo4j_user
        self.neo4j_password = neo4j_password
        self.sql = sql
        self.sql_file_path = sql_file_path
        self.dialect = dialect
        self.pre_execute_parse = pre_execute_parse
        self.post_execute_parse = post_execute_parse
        self.actual_operator = actual_operator
        self.lineage_results: List[LineageResult] = []
        self.neo4j_manager: Optional[Neo4jManager] = None

    def _get_sql_content(self) -> str:
        if self.sql:
            return self.sql
        
        if self.sql_file_path and os.path.exists(self.sql_file_path):
            with open(self.sql_file_path, 'r', encoding='utf-8') as f:
                return f.read()
        
        raise ValueError("Either sql or sql_file_path must be provided")

    def _parse_and_store_lineage(self, context: Dict[str, Any], stage: str):
        self.log.info(f"Parsing data lineage at {stage} stage...")
        
        try:
            sql_content = self._get_sql_content()
            
            parser = SQLParser(dialect=self.dialect)
            lineage_result = parser.parse(sql_content)
            self.lineage_results.append(lineage_result)
            
            self.log.info(f"Lineage parsed - Sources: {lineage_result.source_tables}, Targets: {lineage_result.target_tables}")
            
            if lineage_result.source_tables or lineage_result.target_tables:
                self._store_in_neo4j(lineage_result, context, stage)
            
            context['ti'].xcom_push(
                key=f'lineage_result_{stage}',
                value=lineage_result.to_dict()
            )
            
        except Exception as e:
            self.log.error(f"Failed to parse lineage at {stage} stage: {e}")
            if not self.post_execute_parse and stage == "pre_execute":
                raise

    def _store_in_neo4j(self, lineage_result: LineageResult, context: Dict[str, Any], stage: str):
        try:
            if not self.neo4j_manager:
                self.neo4j_manager = Neo4jManager(
                    uri=self.neo4j_uri,
                    user=self.neo4j_user,
                    password=self.neo4j_password
                )
            
            dag_id = context.get('dag', {}).dag_id if context.get('dag') else ''
            task_id = context.get('ti', {}).task_id if context.get('ti') else self.task_id
            execution_date = str(context.get('execution_date', ''))
            
            self.neo4j_manager.batch_create_lineage(
                source_tables=lineage_result.source_tables,
                target_tables=lineage_result.target_tables,
                sql_type=lineage_result.sql_type,
                task_id=task_id,
                dag_id=dag_id,
                execution_date=execution_date,
                raw_sql=lineage_result.raw_sql[:1000] if lineage_result.raw_sql else ''
            )
            
            self.log.info("Lineage data stored in Neo4j successfully")
            
        except Exception as e:
            self.log.error(f"Failed to store lineage in Neo4j: {e}")

    def pre_execute(self, context: Dict[str, Any]):
        if self.pre_execute_parse:
            self._parse_and_store_lineage(context, "pre_execute")
        
        if self.actual_operator and hasattr(self.actual_operator, 'pre_execute'):
            self.actual_operator.pre_execute(context)

    def execute(self, context: Dict[str, Any]):
        if self.actual_operator:
            result = self.actual_operator.execute(context)
            return result
        else:
            self.log.info("No actual operator specified, lineage parsing only")
            return {"lineage_results": [r.to_dict() for r in self.lineage_results]}

    def post_execute(self, context: Dict[str, Any], result: Any = None):
        if self.post_execute_parse:
            self._parse_and_store_lineage(context, "post_execute")
        
        if self.actual_operator and hasattr(self.actual_operator, 'post_execute'):
            self.actual_operator.post_execute(context, result)
        
        if self.neo4j_manager:
            self.neo4j_manager.close()

    def on_kill(self):
        if self.neo4j_manager:
            self.neo4j_manager.close()
        
        if self.actual_operator and hasattr(self.actual_operator, 'on_kill'):
            self.actual_operator.on_kill()


class DataLineageWrapper:
    def __init__(
        self,
        neo4j_uri: str,
        neo4j_user: str,
        neo4j_password: str,
        dialect: str = "hive",
        pre_execute_parse: bool = True,
        post_execute_parse: bool = True
    ):
        self.neo4j_uri = neo4j_uri
        self.neo4j_user = neo4j_user
        self.neo4j_password = neo4j_password
        self.dialect = dialect
        self.pre_execute_parse = pre_execute_parse
        self.post_execute_parse = post_execute_parse

    def wrap_operator(
        self,
        operator: BaseOperator,
        sql: Optional[str] = None,
        sql_file_path: Optional[str] = None,
        task_id: Optional[str] = None
    ) -> DataLineageOperator:
        return DataLineageOperator(
            task_id=task_id or f"{operator.task_id}_lineage",
            neo4j_uri=self.neo4j_uri,
            neo4j_user=self.neo4j_user,
            neo4j_password=self.neo4j_password,
            sql=sql,
            sql_file_path=sql_file_path,
            dialect=self.dialect,
            pre_execute_parse=self.pre_execute_parse,
            post_execute_parse=self.post_execute_parse,
            actual_operator=operator,
            dag=operator.dag
        )
