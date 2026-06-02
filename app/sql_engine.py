import re
import sqlite3
import json
from openai import OpenAI
from app.config import settings
from app.models import SQLResult


SALES_DB_SCHEMA = """
=== DATABASE SCHEMA ===
Database: sales.db (SQLite)
Table: daily_sales (2106 rows)

COLUMNS:
- date: TEXT, format 'M/D/YYYY' (e.g., '1/2/2014')
- diclofenac_sales: REAL, daily units sold (anti-inflammatory)
- ibuprofen_sales: REAL, daily units sold (anti-inflammatory)
- aspirin_sales: REAL, daily units sold (analgesic)
- paracetamol_sales: REAL, daily units sold (analgesic/acetaminophen)
- diazepam_sales: REAL, daily units sold (anxiolytic)
- sleeping_pills_sales: REAL, daily units sold (sedative)
- salbutamol_sales: REAL, daily units sold (asthma)
- cetirizine_sales: REAL, daily units sold (antihistamine)
- total_sales: REAL, sum of all drug sales for that day
- Year: INTEGER (2014-2020)
- Month: INTEGER (1-12)
- Hour: INTEGER
- Weekday_Name: TEXT (e.g., 'Monday', 'Tuesday')

DRUG COLUMN MAPPING (user may reference by name):
- 'diclofenac' or 'anti-inflammatory 1' -> diclofenac_sales
- 'ibuprofen' or 'anti-inflammatory 2' -> ibuprofen_sales
- 'aspirin' -> aspirin_sales
- 'paracetamol' or 'acetaminophen' -> paracetamol_sales
- 'diazepam' -> diazepam_sales
- 'sleeping pills' -> sleeping_pills_sales
- 'salbutamol' or 'asthma drug' -> salbutamol_sales
- 'cetirizine' or 'antihistamine' -> cetirizine_sales

RULES:
- Always use SQLite-compatible SQL
- date column format is 'M/D/YYYY' — for date comparisons use string matching or CAST
- For month-based filtering: use Month column (1=Jan, 2=Feb, etc.)
- For year-based filtering: use Year column (integer)
- For aggregations: SUM(), AVG(), MAX(), MIN(), COUNT()
- For grouping: GROUP BY with appropriate column
- Order results meaningfully (ORDER BY)
- Limit results to {max_rows} rows max
- Return ONLY the SQL query, no explanation, no markdown formatting
"""

SQL_SYSTEM_PROMPT = f"""You are a SQLite SQL expert for a pharmaceutical sales database.
Generate syntactically correct SQLite SQL queries based on the user's question.

{SALES_DB_SCHEMA}

CRITICAL: Return ONLY the raw SQL query. No markdown, no code blocks, no explanation.
The query must be a SELECT statement only.""".format(max_rows=settings.max_sql_rows)


FORBIDDEN_SQL_KEYWORDS = re.compile(
    r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|EXEC|EXECUTE|TRUNCATE|"
    r"ATTACH|DETACH|BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE|PRAGMA|"
    r"REINDEX|VACUUM|LOAD)\b",
    re.IGNORECASE,
)


def validate_sql(sql: str) -> bool:
    sql_stripped = sql.strip().rstrip(";")
    if not sql_stripped.upper().startswith("SELECT"):
        return False
    if FORBIDDEN_SQL_KEYWORDS.search(sql_stripped):
        return False
    if sql.count(";") > 1:
        return False
    return True


def clean_sql(raw_sql: str) -> str:
    sql = raw_sql.strip()
    sql = re.sub(r"^```(?:sql)?\s*\n?", "", sql, flags=re.IGNORECASE)
    sql = re.sub(r"\n?```\s*$", "", sql)
    return sql.strip()


def _format_human_answer(sql: str, rows: list, columns: list) -> str:
    if not rows:
        return "I queried the sales database but found no matching data."

    client = OpenAI(api_key=settings.openai_api_key)

    data_preview = []
    for i, row in enumerate(rows[:10]):
        data_preview.append(dict(zip(columns, row)))

    prompt = f"""Convert these SQL query results into a natural, spoken-language summary.

SQL Query: {sql}
Columns: {', '.join(columns)}
Results ({len(rows)} rows, showing first 10): {json.dumps(data_preview, default=str)}

RULES:
- Speak naturally, as if answering a question out loud
- Use words for numbers when appropriate (e.g., "four point two" not "4.2")
- Be concise but complete
- Mention if results are partial (only showing top results)
- Do NOT use markdown, bullet points, or tables
- Start with "[Source: Sales Data]"
- If results are empty say so clearly"""

    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=500,
    )
    return response.choices[0].message.content.strip()


class SQLEngine:
    def __init__(self, db_path: str | None = None):
        self.db_path = str(db_path or settings.sales_db_path)
        self.client = OpenAI(api_key=settings.openai_api_key)

    def execute(self, user_question: str) -> SQLResult:
        sql = self._generate_sql(user_question)
        if sql is None:
            return SQLResult(
                sql_generated="", rows=[], columns=[],
                success=False, error="GPT-4o returned no content"
            )
        return self._execute_sql_with_retry(sql, user_question)

    def _generate_sql(self, question: str) -> str:
        response = self.client.chat.completions.create(
            model=getattr(settings, 'sql_model', settings.openai_model),
            messages=[
                {"role": "system", "content": SQL_SYSTEM_PROMPT},
                {"role": "user", "content": f"Question: {question}"},
            ],
            temperature=0,
            max_tokens=500,
        )
        content = response.choices[0].message.content
        if content is None:
            return None
        return clean_sql(content)

    def _execute_sql(self, sql: str) -> SQLResult:
        if not validate_sql(sql):
            return SQLResult(
                sql_generated=sql,
                rows=[],
                columns=[],
                success=False,
                error="SQL failed validation: must be a SELECT-only query",
            )

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(sql)
                rows = cursor.fetchall()
                columns = [desc[0] for desc in cursor.description] if cursor.description else []

            return SQLResult(
                sql_generated=sql,
                rows=[tuple(r) for r in rows],
                columns=columns,
                success=True,
                row_count=len(rows),
            )
        except sqlite3.Error as e:
            return SQLResult(
                sql_generated=sql,
                rows=[],
                columns=[],
                success=False,
                error=str(e),
            )

    def _execute_sql_with_retry(self, sql: str, original_question: str) -> SQLResult:
        max_retries = max(settings.max_sql_retries, 1)
        result = SQLResult(
            sql_generated=sql, rows=[], columns=[],
            success=False, error="No retries attempted",
        )
        for attempt in range(max_retries):
            result = self._execute_sql(sql)
            if result.success:
                break

            if attempt < max_retries - 1:
                correction_prompt = (
                    f"The SQL query:\n{sql}\n\n"
                    f"Produced this error: {result.error}\n\n"
                    f"Original question was: {original_question}\n\n"
                    f"Please fix the SQL and return ONLY the corrected query. "
                    f"No explanation, no markdown."
                )
                response = self.client.chat.completions.create(
                    model=getattr(settings, 'sql_model', settings.openai_model),
                    messages=[{"role": "user", "content": correction_prompt}],
                    temperature=0,
                )
                content = response.choices[0].message.content
                if content is not None:
                    sql = clean_sql(content)

        return result

    def format_for_user(self, result: SQLResult) -> str:
        if not result.success:
            return (
                "[Source: Sales Data] I was unable to query the sales database "
                f"for this question. The query encountered an issue."
            )

        if result.row_count == 0:
            return (
                "[Source: Sales Data] I searched the sales database but found "
                "no matching records for your query."
            )

        return _format_human_answer(result.sql_generated, result.rows, result.columns)
