import os
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
from datetime import datetime, timedelta

# -------------------- 設定 --------------------
app = Flask(__name__)
app.secret_key = "your_secret_key"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

db = SQLAlchemy(app)

# -------------------- 模型 --------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    records = db.relationship('DietRecord', backref='user', lazy=True)

class DietRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.String(20), nullable=False)
    breakfast = db.Column(db.String(200))
    lunch = db.Column(db.String(200))
    dinner = db.Column(db.String(200))
    exercise = db.Column(db.String(200))
    breakfast_img = db.Column(db.String(200), nullable=True)  # 允許 NULL
    lunch_img = db.Column(db.String(200), nullable=True)
    dinner_img = db.Column(db.String(200), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "date": self.date,
            "breakfast": self.breakfast,
            "lunch": self.lunch,
            "dinner": self.dinner,
            "exercise": self.exercise,
            "breakfast_img": self.breakfast_img,
            "lunch_img": self.lunch_img,
            "dinner_img": self.dinner_img
        }

# -------------------- 裝飾器 --------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS

# -------------------- 註冊 / 登入 / 登出 --------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        if User.query.filter_by(username=username).first():
            return "使用者已存在"
        hashed = generate_password_hash(password)
        user = User(username=username, password_hash=hashed)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session["user_id"] = user.id
            session["username"] = user.username
            return redirect(url_for("index"))
        else:
            return "帳號或密碼錯誤"
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# -------------------- 前端頁面 --------------------
@app.route("/")
@login_required
def index():
    return render_template("index.html")

# -------------------- 靜態檔案 --------------------
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# -------------------- RESTful API --------------------
@app.route("/api/records", methods=["GET", "POST"])
@login_required
def records():
    user_id = session["user_id"]
    if request.method == "POST":
        data = request.form
        files = request.files

        record = DietRecord(
            date=data.get("date"),
            breakfast=data.get("breakfast"),
            lunch=data.get("lunch"),
            dinner=data.get("dinner"),
            exercise=data.get("exercise"),
            user_id=user_id
        )

        for meal in ["breakfast","lunch","dinner"]:
            if meal+"_img" in files and files[meal+"_img"].filename != "":
                file = files[meal+"_img"]
                if allowed_file(file.filename):
                    filename = secure_filename(f"{user_id}_{datetime.now().timestamp()}_{file.filename}")
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                    setattr(record, meal+"_img", filename)

        db.session.add(record)
        db.session.commit()
        return jsonify(record.to_dict()), 201

    else:  # GET
        start_date = request.args.get("start_date")
        end_date = request.args.get("end_date")
        query = DietRecord.query.filter_by(user_id=user_id)
        if start_date:
            query = query.filter(DietRecord.date >= start_date)
        if end_date:
            query = query.filter(DietRecord.date <= end_date)
        all_records = query.order_by(DietRecord.date.desc()).all()
        return jsonify([r.to_dict() for r in all_records])

@app.route("/api/statistics", methods=["GET"])
@login_required
def statistics():
    user_id = session["user_id"]
    today = datetime.today()
    week_ago = today - timedelta(days=6)
    records = DietRecord.query.filter(
        DietRecord.user_id==user_id,
        DietRecord.date >= week_ago.strftime("%Y-%m-%d"),
        DietRecord.date <= today.strftime("%Y-%m-%d")
    ).all()

    stats = {
        "days": len(records),
        "breakfast_count": sum(1 for r in records if r.breakfast),
        "lunch_count": sum(1 for r in records if r.lunch),
        "dinner_count": sum(1 for r in records if r.dinner),
        "exercise_count": sum(1 for r in records if r.exercise)
    }
    return jsonify(stats)

# -------------------- 初始化 DB & Run --------------------
if __name__ == "__main__":
    with app.app_context():
        db.drop_all()
        db.create_all()
    app.run(debug=True)
