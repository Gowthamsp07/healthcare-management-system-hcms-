import hmac
import os
import sqlite3
import time
from datetime import timedelta
from urllib.parse import urlsplit

from flask import Flask, jsonify, redirect, request, session
from flask_restful import Api
from werkzeug.security import check_password_hash

from package.appointment import Appointment, Appointments
from package.assistant import answer_rag, execute_operation
from package.common import Common
from package.department import Department, Departments
from package.doctor import Doctor, Doctors
from package.medication import Medication, Medications
from package.nurse import Nurse, Nurses
from package.patient import Patient, Patients
from package.prescribes import Prescribe, Prescribes
from package.procedure import Procedure, Procedures
from package.room import Room, Rooms
from package.undergoes import Undergoes, Undergoess
from package.model import legacy_database_path

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(ROOT, 'public')
app = Flask(__name__, static_url_path='', static_folder=STATIC_DIR)
auth_required = os.getenv('APP_AUTH_REQUIRED') == '1' or bool(legacy_database_path)
secure_cookies = bool(os.getenv('VERCEL')) and os.getenv('VERCEL_ENV') != 'development'
secret_key = os.getenv('SESSION_SECRET')
if auth_required and not secret_key:
    raise RuntimeError('Set SESSION_SECRET when APP_AUTH_REQUIRED is enabled.')
if auth_required and not (os.getenv('APP_USERNAME') and os.getenv('APP_PASSWORD_HASH')):
    raise RuntimeError('Set APP_USERNAME and APP_PASSWORD_HASH when authentication is enabled.')
app.secret_key = secret_key or os.urandom(32)
app.config.update(
    MAX_CONTENT_LENGTH=16 * 1024,
    SEND_FILE_MAX_AGE_DEFAULT=3600,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=secure_cookies,
    SESSION_COOKIE_SAMESITE='Strict',
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)

api = Api(app)
api.add_resource(Patients, '/patient')
api.add_resource(Patient, '/patient/<int:id>')
api.add_resource(Doctors, '/doctor')
api.add_resource(Doctor, '/doctor/<int:id>')
api.add_resource(Appointments, '/appointment')
api.add_resource(Appointment, '/appointment/<int:id>')
api.add_resource(Common, '/common')
api.add_resource(Medications, '/medication')
api.add_resource(Medication, '/medication/<int:code>')
api.add_resource(Departments, '/department')
api.add_resource(Department, '/department/<int:department_id>')
api.add_resource(Nurses, '/nurse')
api.add_resource(Nurse, '/nurse/<int:id>')
api.add_resource(Rooms, '/room')
api.add_resource(Room, '/room/<int:room_no>')
api.add_resource(Procedures, '/procedure')
api.add_resource(Procedure, '/procedure/<int:code>')
api.add_resource(Prescribes, '/prescribes')
api.add_resource(Prescribe, '/prescribes/<int:doc_id>')
api.add_resource(Undergoess, '/undergoes')
api.add_resource(Undergoes, '/undergoes/<int:pat_id>')

login_attempts = {}


def same_origin():
    origin = request.headers.get('Origin')
    return not origin or urlsplit(origin).netloc == request.host


@app.before_request
def protect_api_and_check_origin():
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and not same_origin():
        return jsonify(error='Cross-origin request rejected.'), 403
    public_endpoints = {'static', 'index', 'favicon', 'auth_status', 'auth_login', 'auth_logout'}
    if request.endpoint in public_endpoints:
        return None
    if auth_required and not session.get('user'):
        return jsonify(error='Sign in to use GM Care.', code='authentication_required'), 401
    return None


@app.after_request
def apply_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    if secure_cookies:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    if request.endpoint != 'static' or request.method != 'GET':
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.get('/auth/status')
def auth_status():
    return jsonify(required=auth_required, authenticated=bool(session.get('user')))


@app.post('/auth/login')
def auth_login():
    if not auth_required:
        return jsonify(error='Authentication is disabled for this local session.'), 400
    if not same_origin():
        return jsonify(error='Cross-origin request rejected.'), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error='Send username and password as JSON.'), 400
    address = request.remote_addr or 'unknown'
    now = time.time()
    failures = [stamp for stamp in login_attempts.get(address, []) if now - stamp < 600]
    if len(failures) >= 8:
        return jsonify(error='Too many sign-in attempts. Try again in ten minutes.'), 429
    username = os.getenv('APP_USERNAME', '')
    password_hash = os.getenv('APP_PASSWORD_HASH', '')
    entered_user = str(payload.get('username', ''))[:100]
    entered_password = str(payload.get('password', ''))[:512]
    user_ok = bool(username) and hmac.compare_digest(entered_user, username)
    try:
        password_ok = bool(password_hash) and check_password_hash(password_hash, entered_password)
    except ValueError:
        password_ok = False
    if not (user_ok and password_ok):
        login_attempts[address] = failures + [now]
        return jsonify(error='Invalid username or password.'), 401
    login_attempts.pop(address, None)
    session.clear()
    session['user'] = username
    session.permanent = True
    return jsonify(ok=True)


@app.post('/auth/logout')
def auth_logout():
    session.clear()
    return jsonify(ok=True)


@app.post('/assistant')
def assistant():
    payload = request.get_json(silent=True)
    question = payload.get('question', '') if isinstance(payload, dict) else ''
    if not isinstance(question, str) or not question.strip():
        return jsonify(error='Enter a question about the current clinic data.'), 400
    if len(question) > 500:
        return jsonify(error='Questions must be 500 characters or fewer.'), 400
    context = payload.get('context') if isinstance(payload, dict) else None
    if not isinstance(context, dict) or context.get('type') not in ('patient', 'doctor', 'nurse'):
        context = None
    result = answer_rag(question.strip(), context=context)
    return jsonify(result)


@app.post('/assistant/execute')
def assistant_execute():
    payload = request.get_json(silent=True)
    operation = payload.get('proposal') if isinstance(payload, dict) else None
    if not operation:
        return jsonify(error='There is no operation draft to confirm.'), 400
    try:
        result = execute_operation(operation)
    except ValueError as error:
        return jsonify(error=str(error)), 409
    return jsonify(result)


@app.route('/')
def index():
    return redirect('/index.html', code=302)


@app.errorhandler(sqlite3.IntegrityError)
def database_conflict(error):
    return jsonify(error='The change conflicts with a related record or an existing key.'), 409


@app.errorhandler(413)
def request_too_large(error):
    return jsonify(error='Request is too large.'), 413


@app.errorhandler(KeyError)
def invalid_payload(error):
    return jsonify(error='The request is missing a required field.'), 400


if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG') == '1', host='127.0.0.1', port=int(os.environ.get('PORT', 5000)))

