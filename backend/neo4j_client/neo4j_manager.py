from neo4j import GraphDatabase, Driver, Session
from typing import List, Dict, Optional, Set, Tuple
from dataclasses import dataclass
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class LineageEdge:
    source_table: str
    target_table: str
    sql_type: str
    task_id: str
    dag_id: str
    execution_date: str
    created_at: str


class Neo4jManager:
    def __init__(self, uri: str, user: str, password: str):
        self.uri = uri
        self.user = user
        self.password = password
        self.driver: Optional[Driver] = None
        self._connect()

    def _connect(self):
        try:
            self.driver = GraphDatabase.driver(
                self.uri,
                auth=(self.user, self.password)
            )
            self.driver.verify_connectivity()
            logger.info("Successfully connected to Neo4j")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            raise

    def close(self):
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def create_table_node(self, table_name: str, database: str = "default"):
        with self.driver.session() as session:
            session.execute_write(
                self._create_table_node_tx,
                table_name=table_name,
                database=database
            )

    @staticmethod
    def _create_table_node_tx(tx, table_name: str, database: str):
        query = """
        MERGE (t:Table {name: $table_name})
        SET t.database = $database,
            t.updated_at = $updated_at
        RETURN t
        """
        tx.run(
            query,
            table_name=table_name,
            database=database,
            updated_at=datetime.now().isoformat()
        )

    def create_lineage_relationship(
        self,
        source_table: str,
        target_table: str,
        sql_type: str,
        task_id: str = "",
        dag_id: str = "",
        execution_date: str = "",
        raw_sql: str = ""
    ):
        with self.driver.session() as session:
            session.execute_write(
                self._create_lineage_relationship_tx,
                source_table=source_table,
                target_table=target_table,
                sql_type=sql_type,
                task_id=task_id,
                dag_id=dag_id,
                execution_date=execution_date,
                raw_sql=raw_sql
            )

    @staticmethod
    def _create_lineage_relationship_tx(
        tx,
        source_table: str,
        target_table: str,
        sql_type: str,
        task_id: str,
        dag_id: str,
        execution_date: str,
        raw_sql: str
    ):
        query = """
        MERGE (source:Table {name: $source_table})
        MERGE (target:Table {name: $target_table})
        MERGE (source)-[r:DEPENDS_ON {
            sql_type: $sql_type,
            task_id: $task_id,
            dag_id: $dag_id,
            execution_date: $execution_date,
            raw_sql: $raw_sql,
            created_at: $created_at
        }]->(target)
        RETURN r
        """
        tx.run(
            query,
            source_table=source_table,
            target_table=target_table,
            sql_type=sql_type,
            task_id=task_id,
            dag_id=dag_id,
            execution_date=execution_date,
            raw_sql=raw_sql,
            created_at=datetime.now().isoformat()
        )

    def batch_create_lineage(
        self,
        source_tables: Set[str],
        target_tables: Set[str],
        sql_type: str,
        task_id: str = "",
        dag_id: str = "",
        execution_date: str = "",
        raw_sql: str = ""
    ):
        with self.driver.session() as session:
            for source in source_tables:
                session.execute_write(
                    self._create_table_node_tx,
                    table_name=source,
                    database=source.split(".")[0] if "." in source else "default"
                )
            
            for target in target_tables:
                session.execute_write(
                    self._create_table_node_tx,
                    table_name=target,
                    database=target.split(".")[0] if "." in target else "default"
                )

            for source in source_tables:
                for target in target_tables:
                    session.execute_write(
                        self._create_lineage_relationship_tx,
                        source_table=source,
                        target_table=target,
                        sql_type=sql_type,
                        task_id=task_id,
                        dag_id=dag_id,
                        execution_date=execution_date,
                        raw_sql=raw_sql
                    )

    def get_all_tables(self) -> List[str]:
        with self.driver.session() as session:
            return session.execute_read(self._get_all_tables_tx)

    @staticmethod
    def _get_all_tables_tx(tx) -> List[str]:
        query = """
        MATCH (t:Table)
        RETURN t.name AS table_name
        ORDER BY table_name
        """
        result = tx.run(query)
        return [record["table_name"] for record in result]

    def get_table_lineage(self, table_name: str, depth: int = 3) -> Dict:
        with self.driver.session() as session:
            return session.execute_read(
                self._get_table_lineage_tx,
                table_name=table_name,
                depth=depth
            )

    @staticmethod
    def _get_table_lineage_tx(tx, table_name: str, depth: int) -> Dict:
        upstream_query = """
        MATCH path = (upstream:Table)-[*1..$depth]->(target:Table {name: $table_name})
        UNWIND nodes(path) AS n
        UNWIND relationships(path) AS r
        RETURN DISTINCT
            collect(DISTINCT n.name) AS upstream_nodes,
            collect(DISTINCT {
                source: startNode(r).name,
                target: endNode(r).name,
                sql_type: r.sql_type,
                task_id: r.task_id,
                dag_id: r.dag_id
            }) AS upstream_edges
        """
        
        downstream_query = """
        MATCH path = (source:Table {name: $table_name})-[*1..$depth]->(downstream:Table)
        UNWIND nodes(path) AS n
        UNWIND relationships(path) AS r
        RETURN DISTINCT
            collect(DISTINCT n.name) AS downstream_nodes,
            collect(DISTINCT {
                source: startNode(r).name,
                target: endNode(r).name,
                sql_type: r.sql_type,
                task_id: r.task_id,
                dag_id: r.dag_id
            }) AS downstream_edges
        """

        upstream_result = tx.run(upstream_query, table_name=table_name, depth=depth)
        downstream_result = tx.run(downstream_query, table_name=table_name, depth=depth)

        upstream_record = upstream_result.single()
        downstream_record = downstream_result.single()

        all_nodes = {table_name}
        all_edges = []

        if upstream_record:
            all_nodes.update(set(upstream_record["upstream_nodes"] or []))
            all_edges.extend(upstream_record["upstream_edges"] or [])

        if downstream_record:
            all_nodes.update(set(downstream_record["downstream_nodes"] or []))
            all_edges.extend(downstream_record["downstream_edges"] or [])

        return {
            "nodes": sorted(list(all_nodes)),
            "edges": all_edges
        }

    def get_full_lineage(self) -> Dict:
        with self.driver.session() as session:
            return session.execute_read(self._get_full_lineage_tx)

    @staticmethod
    def _get_full_lineage_tx(tx) -> Dict:
        nodes_query = """
        MATCH (t:Table)
        RETURN t.name AS name, t.database AS database
        ORDER BY name
        """
        
        edges_query = """
        MATCH (source:Table)-[r:DEPENDS_ON]->(target:Table)
        RETURN DISTINCT
            startNode(r).name AS source,
            endNode(r).name AS target,
            r.sql_type AS sql_type,
            r.task_id AS task_id,
            r.dag_id AS dag_id
        """

        nodes_result = tx.run(nodes_query)
        edges_result = tx.run(edges_query)

        nodes = [
            {"id": record["name"], "label": record["name"], "database": record["database"]}
            for record in nodes_result
        ]

        edges = [
            {
                "id": f"{record['source']}-{record['target']}",
                "source": record["source"],
                "target": record["target"],
                "sql_type": record["sql_type"],
                "task_id": record["task_id"],
                "dag_id": record["dag_id"]
            }
            for record in edges_result
        ]

        return {"nodes": nodes, "edges": edges}

    def delete_table(self, table_name: str):
        with self.driver.session() as session:
            session.execute_write(self._delete_table_tx, table_name=table_name)

    @staticmethod
    def _delete_table_tx(tx, table_name: str):
        query = """
        MATCH (t:Table {name: $table_name})
        DETACH DELETE t
        """
        tx.run(query, table_name=table_name)

    def clear_all(self):
        with self.driver.session() as session:
            session.execute_write(self._clear_all_tx)

    @staticmethod
    def _clear_all_tx(tx):
        query = """
        MATCH (n)
        DETACH DELETE n
        """
        tx.run(query)

    def get_statistics(self) -> Dict:
        with self.driver.session() as session:
            return session.execute_read(self._get_statistics_tx)

    @staticmethod
    def _get_statistics_tx(tx) -> Dict:
        node_count_query = """
        MATCH (t:Table)
        RETURN count(t) AS count
        """
        
        edge_count_query = """
        MATCH ()-[r:DEPENDS_ON]->()
        RETURN count(r) AS count
        """

        node_result = tx.run(node_count_query)
        edge_result = tx.run(edge_count_query)

        node_count = node_result.single()["count"]
        edge_count = edge_result.single()["count"]

        return {
            "table_count": node_count,
            "relationship_count": edge_count
        }

    def get_impact_analysis(self, source_table: str, max_depth: int = 10) -> Dict:
        with self.driver.session() as session:
            return session.execute_read(
                self._get_impact_analysis_tx,
                source_table=source_table,
                max_depth=max_depth
            )

    @staticmethod
    def _get_impact_analysis_tx(tx, source_table: str, max_depth: int) -> Dict:
        check_exists_query = """
        MATCH (t:Table {name: $source_table})
        RETURN count(t) AS count
        """
        exists_result = tx.run(check_exists_query, source_table=source_table)
        if exists_result.single()["count"] == 0:
            return {
                "success": False,
                "error": f"Table '{source_table}' not found",
                "source_table": source_table,
                "impacted_tables": [],
                "impacted_tasks": [],
                "impacted_dags": [],
                "paths": [],
                "total_impacted_tables": 0,
                "total_impacted_tasks": 0,
                "total_impacted_dags": 0
            }

        paths_query = """
        MATCH path = (source:Table {name: $source_table})-[*1..$max_depth]->(target:Table)
        WHERE source <> target
        WITH DISTINCT path, target
        ORDER BY length(path) ASC
        RETURN 
            target.name AS table_name,
            length(path) AS path_length,
            [node IN nodes(path) | node.name] AS path_nodes,
            [rel IN relationships(path) | {
                sql_type: rel.sql_type,
                task_id: rel.task_id,
                dag_id: rel.dag_id
            }] AS path_relationships
        """

        paths_result = tx.run(
            paths_query,
            source_table=source_table,
            max_depth=max_depth
        )

        impacted_tables_set = set()
        impacted_tasks_set = set()
        impacted_dags_set = set()
        paths = []

        for record in paths_result:
            table_name = record["table_name"]
            path_length = record["path_length"]
            path_nodes = record["path_nodes"]
            path_rels = record["path_relationships"]

            impacted_tables_set.add(table_name)

            for rel in path_rels:
                if rel.get("task_id"):
                    impacted_tasks_set.add(rel["task_id"])
                if rel.get("dag_id"):
                    impacted_dags_set.add(rel["dag_id"])

            paths.append({
                "table_name": table_name,
                "path_length": path_length,
                "path_nodes": path_nodes,
                "path_relationships": path_rels,
                "direct_tasks": [r["task_id"] for r in path_rels if r.get("task_id")],
                "direct_dags": [r["dag_id"] for r in path_rels if r.get("dag_id")]
            })

        table_details_query = """
        MATCH (source:Table {name: $source_table})-[*1..$max_depth]->(target:Table)
        WHERE source <> target
        WITH DISTINCT target
        OPTIONAL MATCH (target)<-[r:DEPENDS_ON]-()
        RETURN 
            target.name AS table_name,
            target.database AS database,
            COLLECT(DISTINCT r.task_id) AS tasks,
            COLLECT(DISTINCT r.dag_id) AS dags
        """

        table_details_result = tx.run(
            table_details_query,
            source_table=source_table,
            max_depth=max_depth
        )

        impacted_tables = []
        for record in table_details_result:
            impacted_tables.append({
                "name": record["table_name"],
                "database": record["database"] or "default",
                "tasks": [t for t in record["tasks"] if t],
                "dags": [d for d in record["dags"] if d]
            })

        impacted_tables.sort(key=lambda x: x["name"])

        summary_query = """
        MATCH (source:Table {name: $source_table})-[*1..$max_depth]->(target:Table)
        WHERE source <> target
        WITH DISTINCT target
        OPTIONAL MATCH (target)<-[r:DEPENDS_ON]-()
        RETURN 
            count(DISTINCT target) AS table_count,
            count(DISTINCT r.task_id) AS task_count,
            count(DISTINCT r.dag_id) AS dag_count
        """

        summary_result = tx.run(
            summary_query,
            source_table=source_table,
            max_depth=max_depth
        )

        summary = summary_result.single()

        return {
            "success": True,
            "source_table": source_table,
            "impacted_tables": impacted_tables,
            "impacted_tasks": sorted(list(impacted_tasks_set)),
            "impacted_dags": sorted(list(impacted_dags_set)),
            "paths": paths,
            "total_impacted_tables": summary["table_count"],
            "total_impacted_tasks": summary["task_count"],
            "total_impacted_dags": summary["dag_count"],
            "max_depth_analyzed": max_depth
        }

    def get_upstream_impact_analysis(self, target_table: str, max_depth: int = 10) -> Dict:
        with self.driver.session() as session:
            return session.execute_read(
                self._get_upstream_impact_analysis_tx,
                target_table=target_table,
                max_depth=max_depth
            )

    @staticmethod
    def _get_upstream_impact_analysis_tx(tx, target_table: str, max_depth: int) -> Dict:
        check_exists_query = """
        MATCH (t:Table {name: $target_table})
        RETURN count(t) AS count
        """
        exists_result = tx.run(check_exists_query, target_table=target_table)
        if exists_result.single()["count"] == 0:
            return {
                "success": False,
                "error": f"Table '{target_table}' not found",
                "target_table": target_table,
                "upstream_tables": [],
                "total_upstream_tables": 0
            }

        paths_query = """
        MATCH path = (source:Table)-[*1..$max_depth]->(target:Table {name: $target_table})
        WHERE source <> target
        WITH DISTINCT path, source
        ORDER BY length(path) ASC
        RETURN 
            source.name AS table_name,
            length(path) AS path_length,
            [node IN nodes(path) | node.name] AS path_nodes
        """

        paths_result = tx.run(
            paths_query,
            target_table=target_table,
            max_depth=max_depth
        )

        upstream_tables_set = set()
        paths = []

        for record in paths_result:
            table_name = record["table_name"]
            upstream_tables_set.add(table_name)
            paths.append({
                "table_name": table_name,
                "path_length": record["path_length"],
                "path_nodes": record["path_nodes"]
            })

        return {
            "success": True,
            "target_table": target_table,
            "upstream_tables": sorted(list(upstream_tables_set)),
            "paths": paths,
            "total_upstream_tables": len(upstream_tables_set),
            "max_depth_analyzed": max_depth
        }
