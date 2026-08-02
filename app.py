import os
import json
import random
from datetime import datetime
from flask import Flask, send_from_directory, request, jsonify
from flask_socketio import SocketIO, emit, join_room, leave_room

app = Flask(__name__, static_folder='static')
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

DATA_FILE = 'data/db.json'

# ----- ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ (создаёт 50 учеников, 10 учителей, директора и админа) -----
def init_data():
    os.makedirs('data', exist_ok=True)
    if not os.path.exists(DATA_FILE):
        students = []
        first_names = ['Иван','Анна','Максим','Екатерина','Дмитрий','Ольга','Сергей','Татьяна','Алексей','Наталья',
                       'Павел','Елена','Михаил','Ирина','Андрей','Мария','Николай','Светлана','Владимир','Ксения',
                       'Артём','Виктория','Роман','Анастасия','Кирилл','Дарья','Станислав','Полина','Егор','Алиса',
                       'Глеб','София','Богдан','Арина','Матвей','Василиса','Тимофей','Алёна','Даниил','Валерия',
                       'Илья','Майя','Георгий','Вера','Антон','Лидия','Вадим','Евгения','Олег','Таисия']
        for i in range(50):
            name = first_names[i % len(first_names)] + ' ' + str(i//10+1) + ('А' if i%2==0 else 'Б')
            students.append({
                'id': 100+i,
                'role': 'student',
                'name': name,
                'login': f'student{i+1}',
                'password': f'pass{i+1}',
                'class': '10А' if i%2==0 else '10Б',
                'points': random.randint(20, 320),
                'grades': {'math': random.randint(3,5), 'rus': random.randint(3,5), 'phys': random.randint(3,5)},
                'bio': '',
                'birthday': '',
                'decoration': '⭐',
                'avatar': '',
                'title': ''
            })
        teachers = []
        teacher_names = ['Мария Иванова', 'Сергей Петров', 'Анна Смирнова', 'Иван Кузнецов', 'Елена Васильева',
                         'Дмитрий Соколов', 'Ольга Новикова', 'Павел Морозов', 'Татьяна Волкова', 'Алексей Лебедев']
        for i in range(10):
            teachers.append({
                'id': 200+i,
                'role': 'teacher',
                'name': teacher_names[i],
                'login': f'teacher{i+1}',
                'password': f'teach{i+1}',
                'subject': 'Математика' if i<5 else 'Физика',
                'points': 0,
                'bio': '',
                'birthday': '',
                'decoration': '⭐',
                'avatar': '',
                'title': ''
            })
        director = {'id': 300, 'role': 'admin', 'name': 'Директор школы', 'login': 'director', 'password': 'director123',
                    'subject': '—', 'points': 0, 'bio': '', 'birthday': '', 'decoration': '👑', 'avatar': '', 'title': 'Глава'}
        admin = {'id': 301, 'role': 'admin', 'name': 'Администратор', 'login': 'admin', 'password': 'admin123',
                 'subject': '—', 'points': 0, 'bio': '', 'birthday': '', 'decoration': '👑', 'avatar': '', 'title': 'Хранитель'}
        all_users = students + teachers + [director, admin]
        data = {
            'users': all_users,
            'globalChat': [{'from': 'Система', 'text': 'Добро пожаловать!', 'time': '00:00'}],
            'classChat': [{'from': 'Система', 'text': 'Добро пожаловать в чат класса!', 'time': '00:00'}],
            'teacherChat': [{'from': 'Система', 'text': 'Добро пожаловать в чат учителей!', 'time': '00:00'}],
            'ultimaTasks': []
        }
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

def load_data():
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ----- МАРШРУТЫ (HTTP) -----
@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

@app.route('/api/login', methods=['POST'])
def login():
    req = request.json
    login = req.get('login')
    password = req.get('password')
    data = load_data()
    user = next((u for u in data['users'] if u['login'] == login and u['password'] == password), None)
    if user:
        user_copy = user.copy()
        user_copy.pop('password', None)
        return jsonify({'success': True, 'user': user_copy})
    return jsonify({'success': False, 'message': 'Неверный логин или пароль'}), 401

@app.route('/api/users', methods=['GET'])
def get_users():
    data = load_data()
    users_without_pass = []
    for u in data['users']:
        copy = u.copy()
        copy.pop('password', None)
        users_without_pass.append(copy)
    return jsonify(users_without_pass)

@app.route('/api/update-user', methods=['POST'])
def update_user():
    req = request.json
    user_id = req.get('id')
    updates = req.get('updates', {})
    data = load_data()
    user = next((u for u in data['users'] if u['id'] == user_id), None)
    if not user:
        return jsonify({'success': False, 'message': 'Пользователь не найден'}), 404
    for key, value in updates.items():
        if key != 'password':
            user[key] = value
    save_data(data)
    socketio.emit('user_updated', {'userId': user_id, 'updates': updates})
    return jsonify({'success': True})

@app.route('/api/chat/all', methods=['GET'])
def get_chats():
    data = load_data()
    return jsonify({
        'global': data.get('globalChat', []),
        'class': data.get('classChat', []),
        'teacher': data.get('teacherChat', [])
    })

# ----- WebSocket-события (Socket.IO) -----
@socketio.on('connect')
def handle_connect():
    print('Клиент подключился')

@socketio.on('disconnect')
def handle_disconnect():
    print('Клиент отключился')

@socketio.on('join_room')
def on_join(data):
    room = data.get('room')
    if room:
        join_room(room)

@socketio.on('new_message')
def handle_new_message(data):
    chat_type = data.get('type')
    from_user = data.get('from')
    text = data.get('text')
    if not chat_type or not from_user or not text:
        return
    data_db = load_data()
    room = ''
    if chat_type == 'global':
        data_db['globalChat'].append({'from': from_user, 'text': text, 'time': datetime.now().strftime('%H:%M')})
        room = 'global'
    elif chat_type == 'class':
        data_db['classChat'].append({'from': from_user, 'text': text, 'time': datetime.now().strftime('%H:%M')})
        room = 'class'
    elif chat_type == 'teacher':
        data_db['teacherChat'].append({'from': from_user, 'text': text, 'time': datetime.now().strftime('%H:%M')})
        room = 'teacher'
    else:
        return
    save_data(data_db)
    socketio.emit('new_message', {'type': chat_type, 'from': from_user, 'text': text, 'time': datetime.now().strftime('%H:%M')}, room=room)

@socketio.on('ultima_task_created')
def handle_ultima_task_created(data):
    data_db = load_data()
    task = {
        'id': int(datetime.now().timestamp() * 1000),
        'title': data['title'],
        'desc': data['desc'],
        'points': data['points'],
        'studentId': data['studentId'],
        'studentName': data['studentName'],
        'completed': False,
        'createdAt': datetime.now().strftime('%d.%m')
    }
    data_db['ultimaTasks'].append(task)
    save_data(data_db)
    socketio.emit('ultima_updated', {'tasks': data_db['ultimaTasks']})

@socketio.on('ultima_task_complete')
def handle_ultima_task_complete(data):
    task_id = data['taskId']
    data_db = load_data()
    task = next((t for t in data_db['ultimaTasks'] if t['id'] == task_id), None)
    if not task or task.get('completed'):
        return
    task['completed'] = True
    student = next((u for u in data_db['users'] if u['id'] == task['studentId']), None)
    if student:
        student['points'] = student.get('points', 0) + task['points']
        titles = ['Бодибилдер', 'Кайф', 'Благословлённый', 'Мастер Йода', 'Король', 'Мудрец', 'Харизматик']
        student['title'] = random.choice(titles)
    save_data(data_db)
    socketio.emit('ultima_updated', {'tasks': data_db['ultimaTasks']})
    socketio.emit('user_updated', {'userId': student['id'], 'upsdates': {'points': student['points'], 'title': student['title']}})

if __name__ == '__main__':
    init_data()
    print('Сервер запущен на http://localhost:5000')
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)