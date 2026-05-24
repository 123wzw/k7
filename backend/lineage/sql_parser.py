import sqlglot
from sqlglot import exp
from typing import Set, List, Dict, Optional, Tuple
from dataclasses import dataclass, field


@dataclass
class CTEDependency:
    name: str
    source_tables: Set[str] = field(default_factory=set)
    dependent_ctes: Set[str] = field(default_factory=set)


@dataclass
class LineageResult:
    source_tables: Set[str] = field(default_factory=set)
    target_tables: Set[str] = field(default_factory=set)
    cte_tables: Set[str] = field(default_factory=set)
    sql_type: str = ""
    raw_sql: str = ""

    def to_dict(self) -> Dict:
        return {
            "source_tables": sorted(list(self.source_tables)),
            "target_tables": sorted(list(self.target_tables)),
            "cte_tables": sorted(list(self.cte_tables)),
            "sql_type": self.sql_type,
            "raw_sql": self.raw_sql
        }


class SQLParser:
    def __init__(self, dialect: str = "hive"):
        self.dialect = dialect

    def parse(self, sql: str) -> LineageResult:
        result = LineageResult(raw_sql=sql)
        
        try:
            parsed = sqlglot.parse(sql, read=self.dialect)
        except Exception as e:
            print(f"SQL parsing error: {e}")
            return result

        for statement in parsed:
            if statement is None:
                continue
            
            self._process_statement(statement, result)

        return result

    def _process_statement(self, statement: exp.Expression, result: LineageResult):
        stmt_type = type(statement).__name__
        
        if isinstance(statement, exp.Create):
            result.sql_type = "CREATE"
            self._process_create(statement, result)
        elif isinstance(statement, exp.Insert):
            result.sql_type = "INSERT"
            self._process_insert(statement, result)
        elif isinstance(statement, exp.Select):
            result.sql_type = "SELECT"
            self._process_select(statement, result)
        elif isinstance(statement, exp.Merge):
            result.sql_type = "MERGE"
            self._process_merge(statement, result)
        elif isinstance(statement, exp.Update):
            result.sql_type = "UPDATE"
            self._process_update(statement, result)
        elif isinstance(statement, exp.Delete):
            result.sql_type = "DELETE"
            self._process_delete(statement, result)
        elif isinstance(statement, exp.Drop):
            result.sql_type = "DROP"
            self._process_drop(statement, result)

    def _process_create(self, create_stmt: exp.Create, result: LineageResult):
        target = create_stmt.this
        if target:
            table_name = self._get_table_name(target)
            if table_name:
                result.target_tables.add(table_name)

        select = create_stmt.find(exp.Select)
        if select:
            self._process_select(select, result)

    def _process_insert(self, insert_stmt: exp.Insert, result: LineageResult):
        target = insert_stmt.this
        if target:
            table_name = self._get_table_name(target)
            if table_name:
                result.target_tables.add(table_name)

        expression = insert_stmt.expression
        if expression:
            if isinstance(expression, exp.Select):
                self._process_select(expression, result)
            elif isinstance(expression, exp.Values):
                pass

    def _process_merge(self, merge_stmt: exp.Merge, result: LineageResult):
        target = merge_stmt.this
        if target:
            table_name = self._get_table_name(target)
            if table_name:
                result.target_tables.add(table_name)

        using = merge_stmt.args.get("using")
        if using:
            table_name = self._get_table_name(using)
            if table_name:
                result.source_tables.add(table_name)

    def _process_update(self, update_stmt: exp.Update, result: LineageResult):
        target = update_stmt.this
        if target:
            table_name = self._get_table_name(target)
            if table_name:
                result.target_tables.add(table_name)

        from_arg = update_stmt.args.get("from")
        if from_arg:
            tables = self._extract_tables(from_arg)
            result.source_tables.update(tables)

    def _process_delete(self, delete_stmt: exp.Delete, result: LineageResult):
        target = delete_stmt.this
        if target:
            table_name = self._get_table_name(target)
            if table_name:
                result.target_tables.add(table_name)

    def _process_drop(self, drop_stmt: exp.Drop, result: LineageResult):
        target = drop_stmt.this
        if target:
            table_name = self._get_table_name(target)
            if table_name:
                result.target_tables.add(table_name)

    def _process_select(self, select_stmt: exp.Select, result: LineageResult):
        cte_deps = self._parse_ctes(select_stmt)
        
        for cte_name in cte_deps.keys():
            result.cte_tables.add(cte_name)

        main_source_tables = set()
        
        from_arg = select_stmt.args.get("from")
        if from_arg:
            tables = self._extract_tables(from_arg)
            main_source_tables.update(tables)

        joins = select_stmt.args.get("joins")
        if joins:
            for join in joins:
                table = join.this
                table_name = self._get_table_name(table)
                if table_name:
                    main_source_tables.add(table_name)

        all_real_sources = self._resolve_cte_dependencies(main_source_tables, cte_deps)
        result.source_tables.update(all_real_sources)

    def _parse_ctes(self, select_stmt: exp.Select) -> Dict[str, CTEDependency]:
        cte_deps: Dict[str, CTEDependency] = {}
        cte_order: List[str] = []
        
        ctes = select_stmt.args.get("with")
        if not ctes:
            return cte_deps

        for cte in ctes.expressions:
            cte_name = cte.alias_or_name
            if not cte_name:
                continue
            
            cte_name = cte_name.lower()
            cte_order.append(cte_name)
            
            cte_dep = CTEDependency(name=cte_name)
            
            cte_select = cte.this
            if isinstance(cte_select, exp.Select):
                nested_ctes = self._parse_ctes(cte_select)
                for nested_name, nested_dep in nested_ctes.items():
                    if nested_name not in cte_deps:
                        cte_deps[nested_name] = nested_dep
                        cte_order.insert(0, nested_name)
                
                source_tables = set()
                dependent_ctes = set()
                
                from_arg = cte_select.args.get("from")
                if from_arg:
                    tables = self._extract_tables(from_arg)
                    for table in tables:
                        if table in [name for name in cte_order if name != cte_name] or table in nested_ctes:
                            dependent_ctes.add(table)
                        else:
                            source_tables.add(table)

                joins = cte_select.args.get("joins")
                if joins:
                    for join in joins:
                        table = join.this
                        table_name = self._get_table_name(table)
                        if table_name:
                            if table_name in [name for name in cte_order if name != cte_name] or table_name in nested_ctes:
                                dependent_ctes.add(table_name)
                            else:
                                source_tables.add(table_name)
                
                for subselect in cte_select.find_all(exp.Select):
                    if subselect is cte_select:
                        continue
                    sub_from = subselect.args.get("from")
                    if sub_from:
                        tables = self._extract_tables(sub_from)
                        for table in tables:
                            if table in [name for name in cte_order if name != cte_name] or table in nested_ctes:
                                dependent_ctes.add(table)
                            else:
                                source_tables.add(table)
                
                cte_dep.source_tables = source_tables
                cte_dep.dependent_ctes = dependent_ctes
            
            cte_deps[cte_name] = cte_dep
        
        return cte_deps

    def _resolve_cte_dependencies(
        self,
        main_tables: Set[str],
        cte_deps: Dict[str, CTEDependency]
    ) -> Set[str]:
        real_sources: Set[str] = set()
        processed_ctes: Set[str] = set()
        
        def resolve_tables(tables: Set[str]):
            for table in tables:
                if table in cte_deps:
                    if table not in processed_ctes:
                        processed_ctes.add(table)
                        cte_dep = cte_deps[table]
                        resolve_tables(cte_dep.dependent_ctes)
                        real_sources.update(cte_dep.source_tables)
                else:
                    real_sources.add(table)
        
        resolve_tables(main_tables)
        
        return real_sources

    def _extract_tables(self, from_expr: exp.Expression) -> Set[str]:
        tables = set()
        
        if isinstance(from_expr, exp.Table):
            table_name = self._get_table_name(from_expr)
            if table_name:
                tables.add(table_name)
        elif isinstance(from_expr, exp.Subquery):
            subquery = from_expr.this
            if isinstance(subquery, exp.Select):
                sub_ctes = self._parse_ctes(subquery)
                sub_main_tables = set()
                
                sub_from = subquery.args.get("from")
                if sub_from:
                    sub_main_tables.update(self._extract_tables(sub_from))
                
                sub_joins = subquery.args.get("joins")
                if sub_joins:
                    for join in sub_joins:
                        table = join.this
                        table_name = self._get_table_name(table)
                        if table_name:
                            sub_main_tables.add(table_name)
                
                real_sources = self._resolve_cte_dependencies(sub_main_tables, sub_ctes)
                tables.update(real_sources)
        elif isinstance(from_expr, exp.Join):
            left_table = from_expr.this
            if left_table:
                tables.update(self._extract_tables(left_table))
            right_table = from_expr.expression
            if right_table:
                tables.update(self._extract_tables(right_table))
        else:
            for table_expr in from_expr.find_all(exp.Table):
                table_name = self._get_table_name(table_expr)
                if table_name:
                    tables.add(table_name)
            
            for subquery in from_expr.find_all(exp.Subquery):
                if subquery is not from_expr:
                    tables.update(self._extract_tables(subquery))
        
        return tables

    def _get_table_name(self, table_expr: exp.Expression) -> Optional[str]:
        if not table_expr:
            return None
        
        if isinstance(table_expr, exp.Table):
            parts = []
            db = table_expr.db
            table = table_expr.name
            
            if db:
                parts.append(db)
            if table:
                parts.append(table)
            
            if parts:
                return ".".join(parts).lower()
        
        return None

    def parse_multiple(self, sql_scripts: List[str]) -> List[LineageResult]:
        return [self.parse(sql) for sql in sql_scripts]


def extract_lineage(sql: str, dialect: str = "hive") -> LineageResult:
    parser = SQLParser(dialect=dialect)
    return parser.parse(sql)
