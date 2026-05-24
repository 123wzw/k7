from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lineage.sql_parser import SQLParser
from neo4j_client.neo4j_manager import Neo4jManager

app = Flask(__name__)
CORS(app)

NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', 'neo4j123')


def get_neo4j_manager():
    return Neo4jManager(
        uri=NEO4J_URI,
        user=NEO4J_USER,
        password=NEO4J_PASSWORD
    )


@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'ok',
        'service': 'data-lineage-api'
    })


@app.route('/api/tables', methods=['GET'])
def get_all_tables():
    try:
        with get_neo4j_manager() as manager:
            tables = manager.get_all_tables()
            return jsonify({
                'success': True,
                'tables': tables
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/lineage/full', methods=['GET'])
def get_full_lineage():
    try:
        with get_neo4j_manager() as manager:
            lineage = manager.get_full_lineage()
            return jsonify({
                'success': True,
                'nodes': lineage['nodes'],
                'edges': lineage['edges']
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/lineage/table/<table_name>', methods=['GET'])
def get_table_lineage(table_name):
    try:
        depth = int(request.args.get('depth', 3))
        with get_neo4j_manager() as manager:
            lineage = manager.get_table_lineage(table_name, depth)
            return jsonify({
                'success': True,
                'nodes': lineage['nodes'],
                'edges': lineage['edges']
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/statistics', methods=['GET'])
def get_statistics():
    try:
        with get_neo4j_manager() as manager:
            stats = manager.get_statistics()
            return jsonify({
                'success': True,
                **stats
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/parse/sql', methods=['POST'])
def parse_sql():
    try:
        data = request.json
        sql = data.get('sql', '')
        dialect = data.get('dialect', 'hive')

        parser = SQLParser(dialect=dialect)
        result = parser.parse(sql)

        return jsonify({
            'success': True,
            **result.to_dict()
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/lineage/add', methods=['POST'])
def add_lineage():
    try:
        data = request.json
        source_tables = set(data.get('source_tables', []))
        target_tables = set(data.get('target_tables', []))
        sql_type = data.get('sql_type', '')
        task_id = data.get('task_id', '')
        dag_id = data.get('dag_id', '')
        execution_date = data.get('execution_date', '')
        raw_sql = data.get('raw_sql', '')

        with get_neo4j_manager() as manager:
            manager.batch_create_lineage(
                source_tables=source_tables,
                target_tables=target_tables,
                sql_type=sql_type,
                task_id=task_id,
                dag_id=dag_id,
                execution_date=execution_date,
                raw_sql=raw_sql
            )

        return jsonify({
            'success': True,
            'message': 'Lineage added successfully'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/lineage/clear', methods=['DELETE'])
def clear_lineage():
    try:
        with get_neo4j_manager() as manager:
            manager.clear_all()
        return jsonify({
            'success': True,
            'message': 'All lineage data cleared'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/lineage/table/<table_name>', methods=['DELETE'])
def delete_table(table_name):
    try:
        with get_neo4j_manager() as manager:
            manager.delete_table(table_name)
        return jsonify({
            'success': True,
            'message': f'Table {table_name} deleted'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/impact/downstream/<table_name>', methods=['GET'])
def get_downstream_impact(table_name):
    try:
        max_depth = int(request.args.get('depth', 10))
        with get_neo4j_manager() as manager:
            impact = manager.get_impact_analysis(table_name, max_depth)
            return jsonify(impact)
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/impact/upstream/<table_name>', methods=['GET'])
def get_upstream_impact(table_name):
    try:
        max_depth = int(request.args.get('depth', 10))
        with get_neo4j_manager() as manager:
            impact = manager.get_upstream_impact_analysis(table_name, max_depth)
            return jsonify(impact)
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


if __name__ == '__main__':
    print(f"Starting Data Lineage API Server...")
    print(f"Neo4j URI: {NEO4J_URI}")
    app.run(host='0.0.0.0', port=5000, debug=True)
