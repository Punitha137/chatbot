from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3
import pandas as pd
import os
import shutil
import re

from google import genai

GEMINI_API_KEY = "AIzaSyAMjED_UHatDKNSRZbePo1hhdS28HYb1T8"
client = genai.Client(api_key=GEMINI_API_KEY)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_FOLDER = "documents"
DB_FILE = "data.db"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

class Question(BaseModel):
    query: str


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    file_path = os.path.join(UPLOAD_FOLDER, file.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        conn = sqlite3.connect(DB_FILE)

        if file.filename.endswith(".csv"):
            table_name = file.filename.replace(".csv", "").lower()
            for chunk in pd.read_csv(file_path, chunksize=5000):
                chunk.to_sql(table_name, conn, if_exists="replace", index=False)
            message = f"{table_name} table created successfully from CSV."

        elif file.filename.endswith((".xlsx", ".xls")):
            excel_data = pd.read_excel(file_path, sheet_name=None)
            for sheet_name, df in excel_data.items():
                table_name = sheet_name.lower()
                df.to_sql(table_name, conn, if_exists="replace", index=False)
            message = f"{len(excel_data)} tables created successfully from Excel."

        else:
            return {"error": "Only CSV or Excel files supported (.csv, .xlsx, .xls)"}

        conn.close()
        return {"message": message}

    except Exception as e:
        return {"error": f"File load failed: {str(e)}"}


def get_full_schema():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    schema = {}
    for table in tables:
        table_name = table[0]
        cursor.execute(f"PRAGMA table_info({table_name})")
        cols = cursor.fetchall()
        schema[table_name] = [col[1].lower() for col in cols]
    conn.close()
    return schema


def is_sql_query(query):
    keywords = ["count", "sum", "average", "list", "show", "how many", "total", "avg", "max", "min"]
    return any(k in query.lower() for k in keywords)


def is_aggregate_query(query):
    keywords = ["count", "sum", "avg", "average", "max", "min", "how many", "total", "median"]
    return any(k in query.lower() for k in keywords)


def generate_sql(question):
    schema = get_full_schema()
    schema_text = ""
    for table, cols in schema.items():
        schema_text += f"\nTable: {table} → Columns: {', '.join(cols)}"

    prompt = f"""
You are an expert SQL generator.

Database Schema:
{schema_text}

Instructions:
- Use correct table names and columns
- Use JOIN when multiple tables are needed
- Detect relationships using common columns like:
  (id, emp_id, dept_id, employee_id, studentid, courseid)
- Use table aliases (e, d, s)
- Use LOWER() for text comparison (example: LOWER(department) = 'hr')
- Only SELECT queries
- Add LIMIT 50 if not aggregate
- No explanation

Question: {question}
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    sql = response.text.strip()
    sql = sql.replace("```sql", "").replace("```", "").strip()

    if "limit" not in sql.lower() and not is_aggregate_query(question):
        sql += " LIMIT 50"

    return sql


def validate_sql(query):
    schema = get_full_schema()
    all_columns = [col for cols in schema.values() for col in cols]
    all_tables = list(schema.keys())
    cleaned_query = re.sub(r"'[^']*'", "", query)
    words = cleaned_query.lower().replace(",", " ").split()
    allowed = [
        "select", "from", "where", "and", "or", "limit",
        ">", "<", "=", "*", "count", "sum", "avg",
        "join", "on", "inner", "left", "right", "group", "by", "max", "min"
    ]
    for word in words:
        if word.isalpha() and word not in all_columns and word not in all_tables and word not in allowed:
            return False
    return True


def run_sql(query):
    if not query.lower().startswith("select"):
        return {"error": "Only SELECT queries allowed"}
    if not validate_sql(query):
        return {"error": "Invalid column/table in query"}
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(query)
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        conn.close()
        return {"columns": columns, "rows": rows}
    except Exception as e:
        return {"error": str(e)}


@app.post("/chat")
async def chat(question: Question):
    try:
        user_query = question.query.strip()
        if not is_sql_query(user_query):
            return {"error": "Ask a data-related question"}

        sql_query = generate_sql(user_query)
        result = run_sql(sql_query)
        if "error" in result:
            return result

        if not result["rows"]:
            return {"type": "text", "answer": f"No data found for query: '{user_query}'."}

        if is_aggregate_query(user_query):
            value = result["rows"][0][0] or 0
            prompt = f"""
Convert this value into a natural sentence.

Question: {user_query}
Answer: {value}

Give only one sentence.
"""
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt
            )
            return {"type": "text", "answer": response.text.strip()}

        return {"type": "table", "query": sql_query, "data": result}

    except Exception as e:
        return {"error": f"Server error: {str(e)}"}


@app.get("/schema")
def schema():
    return get_full_schema()