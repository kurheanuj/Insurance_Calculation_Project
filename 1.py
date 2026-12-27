
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os

app = Flask(__name__)

# Application configuration
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///insurance_platform.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'txt'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db = SQLAlchemy(app)


# ---------------- DATABASE MODELS ----------------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    sum_insured = db.Column(db.Integer, default=0)
    health_score = db.Column(db.Integer, default=0)

    policies = db.relationship(
        'Policy',
        backref='owner',
        lazy=True
    )


class Policy(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200), nullable=False)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey('user.id'),
        nullable=False
    )


# Create database tables
with app.app_context():
    db.create_all()


# ---------------- HELPER FUNCTION ----------------

def allowed_file(filename):
    return (
        '.' in filename and
        filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def get_logged_in_user():
    user_id = session.get('user_id')
    if user_id is None:
        return None
    return db.session.get(User, user_id)


# ---------------- HOME ROUTE ----------------

@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    return redirect(url_for('login'))


# ---------------- LOGIN AND REGISTER ----------------

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        action = request.form.get('action', 'login')

        username = (request.form.get('username') or '').strip().lower()
        password = request.form.get('password') or ''

        if not username or not password:
            flash("All fields are required.", "error")
            return render_template('login.html')

        if action == 'register':

            existing_user = User.query.filter_by(
                username=username
            ).first()

            if existing_user:
                flash("Username already exists. Please login.", "error")

            else:
                hashed_pw = generate_password_hash(password)

                new_user = User(
                    username=username,
                    password_hash=hashed_pw,
                    name=username.capitalize(),
                    sum_insured=0,
                    health_score=0
                )

                db.session.add(new_user)
                db.session.commit()

                flash("Account created successfully! Please login.", "success")

        else:

            user = User.query.filter_by(
                username=username
            ).first()

            if user and check_password_hash(
                user.password_hash, password
            ):

                session.clear()
                session['user_id'] = user.id
                session['username'] = user.username

                return redirect(url_for('dashboard'))

            else:
                flash("Invalid username or password.", "error")

    return render_template('login.html')


# ---------------- DASHBOARD ----------------

@app.route('/dashboard')
def dashboard():

    user = get_logged_in_user()

    if not user:
        session.clear()
        return redirect(url_for('login'))

    sum_val = user.sum_insured or 0

    if sum_val >= 100000:
        formatted_sum = f"₹{sum_val / 100000:.1f}L"
    else:
        formatted_sum = f"₹{sum_val}"

    return render_template(
        'dashboard.html',
        user_name=user.name,
        active_policies_count=len(user.policies),
        policies=[p.filename for p in user.policies],
        sum_insured=formatted_sum,
        health_score=user.health_score
    )


# ---------------- UPLOAD POLICY ----------------

@app.route('/upload', methods=['POST'])
def upload_policy():

    user = get_logged_in_user()

    if not user:
        return redirect(url_for('login'))

    if 'policy_file' not in request.files:
        flash("No file attached.", "error")
        return redirect(url_for('dashboard'))

    file = request.files['policy_file']

    if not file or file.filename == '':
        flash("Please select a file.", "error")
        return redirect(url_for('dashboard'))

    if not allowed_file(file.filename):
        flash("Invalid file type. Upload PDF, PNG, JPG, JPEG or TXT.", "error")
        return redirect(url_for('dashboard'))

    filename = secure_filename(file.filename)

    if not filename:
        flash("Invalid filename.", "error")
        return redirect(url_for('dashboard'))

    # Prevent filename collisions
    unique_filename = f"{user.id}_{filename}"
    filepath = os.path.join(
        app.config['UPLOAD_FOLDER'],
        unique_filename
    )

    try:
        file.save(filepath)

        new_policy = Policy(
            filename=unique_filename,
            owner=user
        )

        user.sum_insured = (user.sum_insured or 0) + 500000

        if user.health_score == 0:
            user.health_score = 82
        else:
            user.health_score = min(95, user.health_score + 15)

        db.session.add(new_policy)
        db.session.commit()

        flash("Policy uploaded successfully!", "success")

    except Exception:
        db.session.rollback()

        if os.path.exists(filepath):
            os.remove(filepath)

        flash("Error uploading policy. Please try again.", "error")

    return redirect(url_for('dashboard'))


# ---------------- COMPARE POLICIES ----------------

@app.route('/compare')
def compare():

    if not get_logged_in_user():
        return redirect(url_for('login'))

    return render_template('compare.html')


# ---------------- CLAIMS ----------------

@app.route('/claims')
def claims():

    if not get_logged_in_user():
        return redirect(url_for('login'))

    return render_template('claims.html')


# ---------------- TAX BENEFITS ----------------

@app.route('/tax-benefits', methods=['GET', 'POST'])
def tax_benefits():

    if not get_logged_in_user():
        return redirect(url_for('login'))

    saved_tax = None

    if request.method == 'POST':

        try:
            self_prem = int(request.form.get('self_premium', 0))
            parents_prem = int(request.form.get('parents_premium', 0))

            if self_prem < 0 or parents_prem < 0:
                raise ValueError

            # Section 80D deduction calculation
            self_deductible = min(self_prem, 25000)
            parents_deductible = min(parents_prem, 50000)

            saved_tax = self_deductible + parents_deductible

        except (ValueError, TypeError):
            saved_tax = 0
            flash("Please enter valid premium amounts.", "error")

    return render_template(
        'tax_benefits.html',
        saved_tax=saved_tax
    )


# ---------------- RENEWALS ----------------

@app.route('/renewals')
def renewals():

    user = get_logged_in_user()

    if not user:
        return redirect(url_for('login'))

    return render_template(
        'renewals.html',
        policies=user.policies
    )


# ---------------- HELP ----------------

@app.route('/help')
def help_page():

    if not get_logged_in_user():
        return redirect(url_for('login'))

    return render_template('help.html')


# ---------------- INFORMATION ----------------

@app.route('/info')
def info_page():

    return render_template('info.html')


# ---------------- LOGOUT ----------------

@app.route('/logout')
def logout():

    session.clear()

    return redirect(url_for('login'))


# ---------------- RUN APPLICATION ----------------

if __name__ == '__main__':
    app.run(
        debug=True,
        host='127.0.0.1',
        port=5000
    )
