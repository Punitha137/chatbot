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
genai_client = genai.Client(api_key=GEMINI_API_KEY)


UPLOAD_FOLDER = "documents"
DB_FILE = "data.db"
TABLE_NAME = "data"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)



app = FastAPI(title=" AI Chatbot")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# MODEL

class Question(BaseModel):
    query: str


# DATABASE

def get_conn():
    return sqlite3.connect(DB_FILE)

def store_csv(file_path):
    df = pd.read_csv(file_path)
    df.columns = [c.lower() for c in df.columns]
    conn = get_conn()
    df.to_sql(TABLE_NAME, conn, if_exists="replace", index=False)
    conn.close()

def get_schema():
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({TABLE_NAME})")
    cols = cursor.fetchall()
    conn.close()
    return [col[1].lower() for col in cols]


#  FALLBACK SQL (WITH ORDER BY)

def rule_based_sql(question: str):
    question_lower = question.lower()
    columns = get_schema()
    conditions = []

    conn = get_conn()
    cursor = conn.cursor()

    #  Numeric conditions
    
    for col in columns:
        if col in question_lower:

            if re.search(r"(under|less than)", question_lower):
                num = re.findall(r"\d+", question_lower)
                if num:
                    conditions.append(f"{col} < {num[0]}")

            if re.search(r"(above|greater than|over)", question_lower):
                num = re.findall(r"\d+", question_lower)
                if num:
                    conditions.append(f"{col} > {num[0]}")

            match = re.search(rf"{col}\s*(=|is)\s*(\d+)", question_lower)
            if match:
                conditions.append(f"{col} = {match.group(2)}")

    
    #  Text matching
    
    for col in columns:
        cursor.execute(f"SELECT DISTINCT {col} FROM {TABLE_NAME}")
        values = [str(v[0]).strip() for v in cursor.fetchall()]

        for val in values:
            val_lower = val.lower()

            if re.search(rf"\b{re.escape(val_lower)}\b", question_lower):
                if not re.match(r"^\d+(\.\d+)?$", val):
                    conditions.append(f"{col} = '{val}'")

    conn.close()

    conditions = list(dict.fromkeys(conditions))

    
    # ORDER BY (ASC / DESC)
    
    order_clause = ""

    if "ascending" in question_lower or "asc" in question_lower:
        for col in columns:
            if col in question_lower:
                order_clause = f" ORDER BY {col} ASC"
                break

    if "descending" in question_lower or "desc" in question_lower:
        for col in columns:
            if col in question_lower:
                order_clause = f" ORDER BY {col} DESC"
                break


    # BUILD SQL
    
    sql = f"SELECT * FROM {TABLE_NAME}"

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)

    sql += order_clause

    return sql


# RUN SQL

def run_sql(query: str):
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute(query)
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        return {"columns": columns, "rows": rows}
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()


# GEMINI SQL GENERATOR

def english_to_sql_gemini(question: str):
    columns = get_schema()
    schema_str = ", ".join(columns)

    prompt = f"""
You are an expert SQL generator.

Table: {TABLE_NAME}
Columns: {schema_str}

Convert the question into SQL.

Rules:
- Only SELECT
- Use WHERE correctly
- "under" → <
- "above" → >
- "ascending" → ORDER BY ASC
- "descending" → ORDER BY DESC
- Use AND for multiple conditions

Question:
{question}

Return only SQL.
"""

    try:
        response = genai_client.models.generate_content(
            model="gemini-1.5-flash",
            contents=prompt
        )

        sql_query = response.text.strip()
        sql_query = sql_query.replace("```sql", "").replace("```", "").strip()

        if sql_query.lower().startswith("select"):
            return sql_query
        else:
            return rule_based_sql(question)

    except Exception:
        return rule_based_sql(question)


# ROUTES

@app.get("/")
def home():
    return {"message": "AI CSV SQL Chatbot Running"}

@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    if not file.filename.endswith(".csv"):
        return {"error": "Only CSV allowed"}

    file_path = os.path.join(UPLOAD_FOLDER, file.filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    store_csv(file_path)

    return {"message": "CSV uploaded successfully"}

@app.post("/chat")
async def chat(question: Question):
    sql_query = english_to_sql_gemini(question.query)
    result = run_sql(sql_query)

    return {
        "query": sql_query,
        "data": result
    }

@app.get("/schema")
def schema():
    return {
        "table": TABLE_NAME,
        "columns": get_schema()
    }