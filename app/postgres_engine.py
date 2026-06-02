import json
from urllib.parse import urlparse
from openai import OpenAI
import psycopg2
import psycopg2.pool
from app.config import settings
from app.models import SQLResult
from app.sql_engine import clean_sql, validate_sql


def _parse_db_url(url: str) -> dict:
    parsed = urlparse(url)
    return {
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 5432,
        "dbname": parsed.path.lstrip("/") or "pharma",
        "user": parsed.username or "pharma",
        "password": parsed.password or "pharma",
    }


class PostgresEngine:

    def __init__(self, db_url: str | None = None):
        db_url = db_url or settings.database_url
        if not db_url:
            raise ValueError("DATABASE_URL is required when DB_ENGINE=postgres")
        self.conn_params = _parse_db_url(db_url)
        self.client = OpenAI(api_key=settings.openai_api_key)
        self._pool: psycopg2.pool.ThreadedConnectionPool | None = None

    @property
    def pool(self):
        if self._pool is None:
            self._pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=2, maxconn=10, **self.conn_params
            )
            self._init_schema()
            self._seed_from_csv()
        return self._pool

    def _init_schema(self):
        conn = self._pool.getconn()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS daily_sales (
                        id SERIAL PRIMARY KEY,
                        date TEXT NOT NULL,
                        diclofenac_sales REAL DEFAULT 0,
                        ibuprofen_sales REAL DEFAULT 0,
                        aspirin_sales REAL DEFAULT 0,
                        paracetamol_sales REAL DEFAULT 0,
                        diazepam_sales REAL DEFAULT 0,
                        sleeping_pills_sales REAL DEFAULT 0,
                        salbutamol_sales REAL DEFAULT 0,
                        cetirizine_sales REAL DEFAULT 0,
                        total_sales REAL GENERATED ALWAYS AS (
                            diclofenac_sales + ibuprofen_sales + aspirin_sales +
                            paracetamol_sales + diazepam_sales + sleeping_pills_sales +
                            salbutamol_sales + cetirizine_sales
                        ) STORED,
                        year INTEGER,
                        month INTEGER,
                        hour INTEGER,
                        weekday_name TEXT,
                        created_at TIMESTAMP DEFAULT NOW()
                    )
                """)
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_daily_sales_year ON daily_sales(year)"
                )
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_daily_sales_month ON daily_sales(month)"
                )
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_daily_sales_date ON daily_sales(date)"
                )
            conn.commit()
        finally:
            self._pool.putconn(conn)

    def _seed_from_csv(self):
        import pandas as pd
        conn = self._pool.getconn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM daily_sales")
                count = cur.fetchone()[0]
            if count > 0:
                return

            csv_path = settings.medicines_csv_path.parent.parent / "archive" / "salesdaily.csv"
            if not csv_path.exists():
                return

            df = pd.read_csv(csv_path)
            col_map = {
                "datum": "date", "M01AB": "diclofenac_sales", "M01AE": "ibuprofen_sales",
                "N02BA": "aspirin_sales", "N02BE": "paracetamol_sales", "N05B": "diazepam_sales",
                "N05C": "sleeping_pills_sales", "R03": "salbutamol_sales", "R06": "cetirizine_sales",
                "Year": "year", "Month": "month", "Hour": "hour", "Weekday Name": "weekday_name",
            }
            df.rename(columns=col_map, inplace=True)
            df = df.where(pd.notna(df), None)
            cols = [c for c in [
                "date", "diclofenac_sales", "ibuprofen_sales", "aspirin_sales",
                "paracetamol_sales", "diazepam_sales", "sleeping_pills_sales",
                "salbutamol_sales", "cetirizine_sales", "year", "month", "hour", "weekday_name",
            ] if c in df.columns]

            from psycopg2.extras import execute_values
            old_autocommit = conn.autocommit
            try:
                conn.autocommit = True
                with conn.cursor() as cur:
                    tuples = [tuple(row) for row in df[cols].values]
                    execute_values(
                        cur,
                        f"INSERT INTO daily_sales ({', '.join(cols)}) VALUES %s",
                        tuples,
                        page_size=500,
                    )
            finally:
                conn.autocommit = old_autocommit
            print(f"[postgres] Seeded {len(df)} rows from salesdaily.csv")
        except Exception as e:
            print(f"[postgres] Seed skipped: {e}")
        finally:
            self._pool.putconn(conn)

    def execute(self, user_question: str) -> SQLResult:
        from app.sql_engine import SQL_SYSTEM_PROMPT
        response = self.client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": SQL_SYSTEM_PROMPT},
                {"role": "user", "content": f"Question: {user_question}"},
            ],
            temperature=0,
            max_tokens=500,
        )
        content = response.choices[0].message.content
        if content is None:
            return SQLResult(
                sql_generated="", rows=[], columns=[],
                success=False, error="GPT-4o returned no content"
            )
        sql = clean_sql(content)
        return self._execute_sql_with_retry(sql, user_question)

    def _execute_sql(self, sql: str) -> SQLResult:
        if not validate_sql(sql):
            return SQLResult(
                sql_generated=sql,
                rows=[],
                columns=[],
                success=False,
                error="SQL failed validation: must be a SELECT-only query",
            )

        conn = self._pool.getconn()
        try:
            with conn.cursor() as cur:
                cur.execute(sql)
                rows = cur.fetchall()
                columns = [desc[0] for desc in cur.description] if cur.description else []

            return SQLResult(
                sql_generated=sql,
                rows=[tuple(r) for r in rows],
                columns=columns,
                success=True,
                row_count=len(rows),
            )
        except psycopg2.Error as e:
            conn.rollback()
            return SQLResult(
                sql_generated=sql,
                rows=[],
                columns=[],
                success=False,
                error=str(e),
            )
        finally:
            self._pool.putconn(conn)

    def close(self):
        if self._pool is not None:
            self._pool.closeall()
            self._pool = None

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
                    f"Please fix the SQL and return ONLY the corrected query."
                )
                response = self.client.chat.completions.create(
                    model=settings.openai_model,
                    messages=[{"role": "user", "content": correction_prompt}],
                    temperature=0,
                )
                content = response.choices[0].message.content
                if content:
                    sql = clean_sql(content)

        return result


def get_sql_engine():
    if settings.db_engine == "postgres" and settings.database_url:
        return PostgresEngine()

    from app.sql_engine import SQLEngine
    return SQLEngine()
