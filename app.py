from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import random
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime

app = Flask(__name__)
app.secret_key = "secret123"

QUIZ_LIMIT = 10

# Initialize DB
def init_db():
    conn = sqlite3.connect("quiz.db")
    c = conn.cursor()
    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            score INTEGER,
            total INTEGER,
            difficulty TEXT DEFAULT 'medium',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    conn.commit()
    conn.close()

init_db()

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

# Home
@app.route("/")
def home():
    return render_template("index.html")

# Register
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        hashed = generate_password_hash(password)
        try:
            conn = sqlite3.connect("quiz.db")
            c = conn.cursor()
            c.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, hashed))
            conn.commit()
            conn.close()
            flash("Registered successfully! Please log in.")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Username already exists!")
    return render_template("register.html")

# Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        conn = sqlite3.connect("quiz.db")
        c = conn.cursor()
        c.execute("SELECT id, password FROM users WHERE username = ?", (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user[1], password):
            session["user_id"] = user[0]
            session["username"] = username
            session["score"] = 0
            session["questions_answered"] = 0
            return redirect(url_for("home"))
        else:
            flash("Invalid username or password!")
    return render_template("login.html")

# Logout
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/difficulty")
@login_required
def difficulty():
    return render_template("difficulty.html", username=session.get("username"))

@app.route("/start-quiz", methods=["POST"])
@login_required
def start_quiz():
    difficulty = request.form.get("difficulty", "medium")
    session["difficulty"] = difficulty
    session["score"] = 0
    session["questions_answered"] = 0
    return redirect(url_for("quiz"))

def generate_question(difficulty):
    operations = ['+', '-', '*']
    operation = random.choice(operations)
    
    if difficulty == "easy":
        a = random.randint(1, 10)
        b = random.randint(1, 10)
    elif difficulty == "hard":
        a = random.randint(10, 50)
        b = random.randint(10, 50)
    else:  # medium
        a = random.randint(5, 20)
        b = random.randint(5, 20)
    
    if operation == '+':
        answer = a + b
    elif operation == '-':
        answer = a - b
    else:  # multiplication
        answer = a * b
    
    question = f"{a} {operation} {b} = ?"
    return question, answer

# Quiz
@app.route("/quiz", methods=["GET", "POST"])
@login_required
def quiz():
    if "score" not in session:
        session["score"] = 0
    if "questions_answered" not in session:
        session["questions_answered"] = 0
    if "difficulty" not in session:
        session["difficulty"] = "medium"

    if request.method == "POST":
        if session["questions_answered"] < QUIZ_LIMIT:
            user_answer = int(request.form.get("answer"))
            correct_answer = int(session.get("correct_answer"))
            if user_answer == correct_answer:
                session["score"] += 1
            session["questions_answered"] += 1

        if session["questions_answered"] >= QUIZ_LIMIT:
            return redirect(url_for("results"))
        return redirect(url_for("quiz"))

    if session["questions_answered"] >= QUIZ_LIMIT:
        return redirect(url_for("results"))

    difficulty = session.get("difficulty", "medium")
    question, correct_answer = generate_question(difficulty)
    session["correct_answer"] = correct_answer
    
    score = session["score"]
    questions_answered = session["questions_answered"]
    return render_template("quiz.html", question=question, score=score, username=session.get("username"), questions_answered=questions_answered, quiz_limit=QUIZ_LIMIT, difficulty=difficulty)

@app.route("/results")
@login_required
def results():
    score = session.get("score", 0)
    questions_answered = session.get("questions_answered", 0)
    username = session.get("username")
    difficulty = session.get("difficulty", "medium")
    
    user_id = session.get("user_id")
    conn = sqlite3.connect("quiz.db")
    c = conn.cursor()
    c.execute("INSERT INTO scores (user_id, score, total, difficulty) VALUES (?, ?, ?, ?)", (user_id, score, questions_answered, difficulty))
    conn.commit()
    conn.close()
    
    return render_template("results.html", score=score, total=questions_answered, username=username, difficulty=difficulty)

@app.route("/history")
@login_required
def history():
    user_id = session.get("user_id")
    conn = sqlite3.connect("quiz.db")
    c = conn.cursor()
    c.execute("SELECT score, total, difficulty, timestamp FROM scores WHERE user_id = ? ORDER BY timestamp DESC", (user_id,))
    quiz_history = c.fetchall()
    conn.close()
    
    # Calculate statistics
    if quiz_history:
        total_quizzes = len(quiz_history)
        total_correct = sum(q[0] for q in quiz_history)
        overall_percentage = (total_correct / (total_quizzes * QUIZ_LIMIT)) * 100
    else:
        total_quizzes = 0
        total_correct = 0
        overall_percentage = 0
    
    return render_template("history.html", quiz_history=quiz_history, username=session.get("username"), total_quizzes=total_quizzes, total_correct=total_correct, overall_percentage=overall_percentage)

@app.route("/leaderboard")
def leaderboard():
    conn = sqlite3.connect("quiz.db")
    c = conn.cursor()
    # Get top scorers by average percentage
    c.execute("""
        SELECT u.username, AVG((s.score * 100.0 / s.total)) as avg_percentage, COUNT(s.id) as total_attempts
        FROM users u
        JOIN scores s ON u.id = s.user_id
        GROUP BY u.id
        ORDER BY avg_percentage DESC
        LIMIT 10
    """)
    leaderboard_data = c.fetchall()
    conn.close()
    
    return render_template("leaderboard.html", leaderboard=leaderboard_data)

if __name__ == "__main__":
    app.run(debug=True)
