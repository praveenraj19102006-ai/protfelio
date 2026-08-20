from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from datetime import datetime
import sqlite3
import requests
import PyPDF2
import os
from gtts import gTTS
app = Flask(__name__)
app.secret_key = "biuhi7yfr55kfgnbvkug88"
app.config["UPLOAD_FOLDER"] = "uploads"
app.config["AUDIO_FOLDER"] = "static/audio"


# Create folders if they don't exist

TASK_DB = "tasks.db"
EXPENSE_DB = "expense.db"





def init_task_db():
    conn = sqlite3.connect(TASK_DB)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            completed INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def init_expense_db():
    conn = sqlite3.connect(EXPENSE_DB)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            type TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

def get_tasks(filter_type="all"):
    conn = sqlite3.connect(TASK_DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    if filter_type == "completed":
        cur.execute("SELECT * FROM tasks WHERE completed = 1 ORDER BY id DESC")
    elif filter_type == "pending":
        cur.execute("SELECT * FROM tasks WHERE completed = 0 ORDER BY id DESC")
    else:
        cur.execute("SELECT * FROM tasks ORDER BY id DESC")

    tasks = cur.fetchall()
    conn.close()
    return tasks

def get_transactions():
    conn = sqlite3.connect(EXPENSE_DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT * FROM transactions ORDER BY id DESC")
    rows = cur.fetchall()
    conn.close()
    return rows


def get_balance_data():
    conn = sqlite3.connect(EXPENSE_DB)
    cur = conn.cursor()

    cur.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE type='income'")
    income = cur.fetchone()[0]

    cur.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE type='expense'")
    expense = cur.fetchone()[0]

    balance = income - expense

    cur.execute("""
        SELECT strftime('%Y-%m', created_at) as month,
               SUM(CASE WHEN type='income' THEN amount ELSE 0 END) as income,
               SUM(CASE WHEN type='expense' THEN amount ELSE 0 END) as expense
        FROM transactions
        GROUP BY month
        ORDER BY month
    """)
    monthly = cur.fetchall()

    conn.close()
    return income, expense, balance, monthly


@app.route("/")
def home():
    projects = [
        {
            "title": "Task Manager App",
            "desc": "A Flask-based task manager with add, delete and mark-complete features using SQLite.",
            "tech": "Python, Flask, SQLite, HTML, CSS, JavaScript",
            "url": url_for("task")
        },
       
        {
            "title": "Expense Tracker",
            "desc": "A Flask app to track income and expenses with categories and monthly summary.",
            "tech": "Python, Flask, SQLite, Chart.js",
            "url": url_for("tracker")
        },
        {
            "title":"pdf to speech",
            "desc":"A flask app to convert pdf into speech.",
            "tech": "Python, Flask",
            "url": url_for("pdf_to_speech")

        }
    ]
    return render_template("index.html", projects=projects)

@app.route("/tasks")
def task():
    filter_type = request.args.get("filter", "all")
    tasks = get_tasks(filter_type)
    return render_template("task.html", tasks=tasks, current_filter=filter_type)


@app.route("/tasks/add", methods=["POST"])
def add_task():
    title = request.form.get("title")
    if title:
        conn = sqlite3.connect(TASK_DB)
        cur = conn.cursor()
        cur.execute("INSERT INTO tasks (title) VALUES (?)", (title,))
        conn.commit()
        conn.close()
    return redirect(url_for("task"))


@app.route("/tasks/complete/<int:task_id>")
def complete_task(task_id):
    conn = sqlite3.connect(TASK_DB)
    cur = conn.cursor()
    cur.execute("UPDATE tasks SET completed = 1 WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("task"))


@app.route("/tasks/delete/<int:task_id>")
def delete_task(task_id):
    conn = sqlite3.connect(TASK_DB)
    cur = conn.cursor()
    cur.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("task"))




@app.route("/tracker")
def tracker():
    transactions = get_transactions()
    income, expense, balance, monthly = get_balance_data()

    chart_labels = [row[0] for row in monthly]
    income_data = [row[1] for row in monthly]
    expense_data = [row[2] for row in monthly]

    return render_template(
        "tracker.html",
        transactions=transactions,
        income=income,
        expense=expense,
        balance=balance,
        chart_labels=chart_labels,
        income_data=income_data,
        expense_data=expense_data
    )


@app.route("/tracker/add", methods=["GET", "POST"])
def add_transaction():
    title = request.form.get("title")
    amount = request.form.get("amount")
    category = request.form.get("category")
    tx_type = request.form.get("type")

    if title and amount and category and tx_type:
        conn = sqlite3.connect(EXPENSE_DB)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO transactions (title, amount, category, type, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            title,
            float(amount),
            category,
            tx_type,
            datetime.now().strftime("%Y-%m-%d")
        ))
        conn.commit()
        conn.close()

    return redirect(url_for("tracker"))


@app.route("/tracker/delete/<int:tx_id>")
def delete_transaction(tx_id):
    conn = sqlite3.connect(EXPENSE_DB)
    cur = conn.cursor()
    cur.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("tracker"))


@app.route("/pdf-to-speech", methods=["GET", "POST"])
def pdf_to_speech():
    audio_file = None

    if request.method == "POST":
        pdf = request.files.get("pdf_file")

        if pdf and pdf.filename.endswith(".pdf"):
            pdf_path = os.path.join(app.config["UPLOAD_FOLDER"], pdf.filename)
            pdf.save(pdf_path)

            # Extract text from PDF
            full_text = ""
            with open(pdf_path, "rb") as file:
                reader = PyPDF2.PdfReader(file)

                for page in reader.pages:
                    text = page.extract_text()
                    if text:
                        full_text += text + "\n"

            if full_text.strip():
                # Convert text to speech
                tts = gTTS(text=full_text, lang="en")
                audio_filename = "output.mp3"
                audio_path = os.path.join(app.config["AUDIO_FOLDER"], audio_filename)
                tts.save(audio_path)

                audio_file = audio_filename

    return render_template("text-to-speech.html", audio_file=audio_file)

if __name__ == "__main__":
    init_task_db()
    init_expense_db()
    app.run(debug=True)