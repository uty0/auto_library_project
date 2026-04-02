# app.py - Упрощенная версия без паролей
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, flash
from config import Config
from models import db, Group, Book, Student, BookRequest, BookCopy
from datetime import datetime, timedelta
from functools import wraps
from sqlalchemy import or_, func
import string
import re

ADMIN_PASSWORD = "KitRulit"

def contains_full_word_sequence(text, query):
    if not text or not query:
        return False
    text_lower = str(text).lower()
    query_lower = str(query).lower()
    text_words = re.findall(r'\w+', text_lower)
    query_words = re.findall(r'\w+', query_lower)
    if not query_words:
        return False
    query_idx = 0
    for word in text_words:
        if word.startswith(query_words[query_idx]):
            query_idx += 1
            if query_idx == len(query_words):
                return True
    return False

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'student_id' not in session:
            flash('Пожалуйста, войдите в систему', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

app = Flask(__name__)
app.config.from_object(Config)
app.secret_key = 'ваш-секретный-ключ-для-сессий-12345'
db.init_app(app)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        group_id = request.form.get('group_id')
        full_name = request.form.get('full_name', '').strip()
        
        if not group_id or not full_name:
            return render_template('register.html', groups=Group.query.all(), error='Заполните все поля')
        
        existing = Student.query.filter_by(full_name=full_name, group_id=group_id).first()
        if existing:
            return render_template('register.html', groups=Group.query.all(), error='Такой студент уже зарегистрирован. Попробуйте войти')
        
        student = Student(full_name=full_name, group_id=group_id)
        db.session.add(student)
        db.session.commit()
        
        session['student_id'] = student.id
        session.permanent = True
        flash('Регистрация успешна! Добро пожаловать!', 'success')
        return redirect(url_for('index'))
    
    return render_template('register.html', groups=Group.query.all())

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        group_id = request.form.get('group_id')
        student_id = request.form.get('student_id')
        
        if not group_id or not student_id:
            return render_template('login.html', groups=Group.query.all(), error='Заполните все поля')
        
        student = Student.query.filter_by(id=student_id, group_id=group_id).first()
        if not student:
            return render_template('login.html', groups=Group.query.all(), error='Студент не найден')
        
        session['student_id'] = student.id
        session.permanent = True
        flash(f'Добро пожаловать, {student.full_name}!', 'success')
        return redirect(url_for('index'))
    
    return render_template('login.html', groups=Group.query.all())

@app.route('/logout')
def logout():
    session.pop('student_id', None)
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    student = Student.query.get(session['student_id'])
    if not student:
        session.pop('student_id', None)
        return redirect(url_for('login'))
    return render_template('index.html', logged_in=True, student_name=student.full_name, group_name=student.group.name, student=student, student_id=session['student_id'])

@app.route('/get-groups')
def get_groups():
    groups = Group.query.all()
    groups_list = [{'id': g.id, 'name': g.name} for g in groups]
    return jsonify(groups_list)

@app.route('/get-books/<int:group_id>')
def get_books(group_id):
    group = Group.query.get_or_404(group_id)
    books = Book.query.filter(or_(Book.language == group.language, Book.language == 'both'), Book.course == group.course).all()
    books_list = []
    for book in books:
        available = book.available_quantity
        if available > 0:
            books_list.append({'id': book.id, 'name': book.name, 'available': available})
    return jsonify(books_list)

@app.route('/get-available-copies/<int:book_id>')
def get_available_copies(book_id):
    import re
    copies = BookCopy.query.filter_by(book_id=book_id, is_available=True).all()
    def numeric_key(c):
        nums = re.findall(r"\d+", c.copy_code)
        if nums:
            try:
                return int(nums[-1])
            except:
                return c.id
        return c.id
    copies_sorted = sorted(copies, key=numeric_key)
    return jsonify([c.copy_code for c in copies_sorted])

@app.route('/search-students')
def search_students():
    query = request.args.get('q', '').strip()
    group_id = request.args.get('group_id', '')
    if not query:
        return jsonify([])
    students_query = Student.query
    if group_id and group_id != 'null' and group_id != '':
        students_query = students_query.filter_by(group_id=int(group_id))
    all_students = students_query.all()
    filtered_students = [s for s in all_students if contains_full_word_sequence(s.full_name, query)]
    students_list = [{'id': s.id, 'name': s.full_name} for s in filtered_students[:20]]
    return jsonify(students_list)

@app.route('/get-students/<int:group_id>')
def get_students(group_id):
    students = Student.query.filter_by(group_id=group_id).all()
    students_list = [{'id': s.id, 'name': s.full_name} for s in students]
    return jsonify(students_list)

@app.route('/request-book', methods=['POST'])
@login_required
def request_book():
    try:
        student_id = session['student_id']
        book_id = request.form.get('book_id')
        quantity = int(request.form.get('quantity', 1))
        copy_codes_str = request.form.get('copy_codes', '').strip()
        student = Student.query.get(student_id)
        if not student:
            return "Ошибка: Студент не найден", 400
        book = Book.query.get(book_id)
        if not book:
            return "Ошибка: Книга не найдена", 400
        if book.language not in [student.group.language, 'both'] or book.course != student.group.course:
            return "Ошибка: Эта книга не для вашей группы", 400
        if not copy_codes_str:
            return "Ошибка: Не прикреплены экземпляры", 400
        codes_list = [c.strip() for c in copy_codes_str.split(',') if c.strip()]
        if len(codes_list) != quantity:
            return f"Ошибка: Прикреплено {len(codes_list)} экземпляров, ожидалось {quantity}", 400
        conflicts = []
        for code in codes_list:
            copy = BookCopy.query.filter_by(copy_code=code, book_id=book.id).first()
            if not copy:
                conflicts.append(f"{code} (не найден)")
                continue
            if not copy.is_available:
                conflicts.append(f"{code} (экземпляр уже выдан)")
                continue
        if conflicts:
            conflict_msg = "; ".join(conflicts)
            return f"Ошибка: Невозможно прикрепить: {conflict_msg}", 400
        today = datetime.now().strftime('%d%m%y')
        last_request = BookRequest.query.filter(BookRequest.request_number.like(f'{today}-%')).order_by(BookRequest.id.desc()).first()
        next_number = 1
        if last_request and last_request.request_number:
            last_number = int(last_request.request_number.split('-')[1])
            next_number = last_number + 1
        request_number = f'{today}-{next_number:03d}'
        new_request = BookRequest(student_id=student_id, book_id=book_id, quantity=quantity, status='ожидание', request_date=datetime.now(), request_number=request_number, requested_copy_codes=','.join(codes_list))
        db.session.add(new_request)
        db.session.commit()
        return f"✅ Запрос #{new_request.id} отправлен! Ожидайте подтверждения библиотекаря."
    except Exception as e:
        db.session.rollback()
        return f"Ошибка: {str(e)}", 500

@app.route('/check-status', methods=['GET', 'POST'])
def check_status():
    if request.method == 'POST':
        request_id = request.form.get('request_id')
        request_number = request.form.get('request_number')
        if request_id:
            book_request = BookRequest.query.filter_by(id=request_id).first()
        elif request_number:
            book_request = BookRequest.query.filter_by(request_number=request_number).first()
        else:
            flash('Введите ID или номер запроса')
            return render_template('check_status.html')
        if not book_request:
            flash('Запрос не найден')
            return render_template('check_status.html')
        return render_template('status_result.html', request=book_request)
    return render_template('check_status.html')

@app.route('/sections')
@login_required
def sections():
    all_books = Book.query.all()
    total = len(all_books)

    def count_by_keywords(keywords):
        c = 0
        for book in all_books:
            name = (book.name or '').lower()
            if any(kw.lower() in name for kw in keywords):
                c += 1
        return c

    counts = {
        'prog':   count_by_keywords(['python', 'javascript', 'программирован', 'алгоритм', 'базы данных', 'веб', 'web', 'html', 'sql', 'java', 'разработк']),
        'smm':    count_by_keywords(['маркетинг', 'smm', 'реклам', 'контент', 'бренд', 'продвижен', 'медиа']),
        'lang':   count_by_keywords(['английск', 'english', 'казахск', 'язык', 'грамматик', 'иностранн']),
        'eco':    count_by_keywords(['экономик', 'бизнес', 'финанс', 'менеджмент', 'бухгалтер', 'предприним', 'управлен', 'учёт', 'учет']),
        'design': count_by_keywords(['дизайн', 'график', 'photoshop', 'figma', 'ui', 'ux', 'типографик']),
        'tech':   count_by_keywords(['математик', 'физик', 'информатик', 'статистик', 'геометр', 'алгебр']),
    }
    if total > 0 and all(v == 0 for v in counts.values()):
        avg = total // 6
        counts = {k: avg for k in counts}

    return render_template('sections.html', counts=counts)

@app.route('/api/my-requests')
@login_required
def api_my_requests():
    student_id = session.get('student_id')
    requests_list = BookRequest.query.filter_by(student_id=student_id).order_by(BookRequest.id.desc()).all()
    result = []
    for r in requests_list:
        result.append({
            'id': r.id,
            'book_name': r.book.name if r.book else 'Книга удалена',
            'quantity': r.quantity,
            'status': r.status,
            'date': r.request_date.strftime('%d.%m.%Y') if r.request_date else '—',
        })
    return jsonify(result)

@app.route('/api/check-status')
def api_check_status():
    request_id = request.args.get('id')
    request_number = request.args.get('number')
    if request_id:
        book_request = BookRequest.query.filter_by(id=request_id).first()
    elif request_number:
        book_request = BookRequest.query.filter_by(request_number=request_number).first()
    else:
        return jsonify({'error': 'Не указан ID или номер запроса'}), 400
    if not book_request:
        return jsonify({'error': 'Запрос не найден'}), 404
    return jsonify({'id': book_request.id, 'request_number': book_request.request_number, 'student': book_request.student.full_name, 'group': book_request.student.group.name, 'book': book_request.book.name, 'quantity': book_request.quantity, 'status': book_request.status, 'request_date': book_request.request_date.strftime('%d.%m.%Y %H:%M'), 'issue_date': book_request.issue_date.strftime('%d.%m.%Y') if book_request.issue_date else None, 'return_date': book_request.planned_return_date.strftime('%d.%m.%Y') if book_request.planned_return_date else None, 'copy_codes': book_request.assigned_copy_codes})

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        password = request.form.get('password', "")
        if password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Неверный пароль')
    return render_template('admin_login.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('index'))

@app.route('/admin')
@admin_required
def admin_dashboard():
    requests = BookRequest.query.order_by(BookRequest.request_date.desc()).all()
    return render_template('admin.html', requests=requests, current_status='all', current_date='all', search_query='', custom_date='')


@app.route('/admin/assign-copy-ids/<int:request_id>', methods=['POST'])
@admin_required
def assign_copy_ids(request_id):
    try:
        data = request.get_json()
        copy_codes_str = data.get('copy_codes', '').strip()
        book_request = BookRequest.query.get_or_404(request_id)
        if book_request.status != 'ожидание':
            return jsonify({'success': False, 'error': 'Запрос уже обработан'}), 400
        if not copy_codes_str:
            return jsonify({'success': False, 'error': 'Не указаны коды экземпляров'}), 400
        codes_list = [code.strip() for code in copy_codes_str.split(',') if code.strip()]
        if len(codes_list) != book_request.quantity:
            return jsonify({'success': False, 'error': f'Количество кодов ({len(codes_list)}) не совпадает с запрошенным ({book_request.quantity})'}), 400
        copies_to_assign = []
        for code in codes_list:
            copy = BookCopy.query.filter_by(copy_code=code, book_id=book_request.book_id).first()
            if not copy:
                return jsonify({'success': False, 'error': f'Экземпляр {code} не принадлежит этой книге'}), 400
            if not copy.is_available:
                return jsonify({'success': False, 'error': f'Экземпляр {code} уже выдан'}), 400
            copies_to_assign.append(copy)
        for copy in copies_to_assign:
            copy.current_request_id = book_request.id
            copy.is_available = False
        db.session.commit()
        return jsonify({'success': True, 'message': 'Экземпляры успешно привязаны'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/admin/confirm-issue/<int:request_id>', methods=['POST'])
@admin_required
def confirm_issue(request_id):
    try:
        book_request = BookRequest.query.get_or_404(request_id)
        if book_request.status != 'ожидание':
            return jsonify({'success': False, 'error': 'Запрос уже обработан'}), 400
        codes_str = book_request.requested_copy_codes or ''
        if not codes_str:
            return jsonify({'success': False, 'error': 'У запроса нет прикреплённых экземпляров. Отсканируйте QR-коды заново.'}), 400
        codes_list = [c.strip() for c in codes_str.split(',') if c.strip()]
        if len(codes_list) != book_request.quantity:
            return jsonify({'success': False, 'error': f'Количество кодов ({len(codes_list)}) не совпадает с запросом ({book_request.quantity})'}), 400
        reserved_copies = []
        conflicts = []
        for code in codes_list:
            copy = BookCopy.query.filter_by(copy_code=code, book_id=book_request.book_id).first()
            if not copy:
                conflicts.append(f"{code} (не найден)")
                continue
            if not copy.is_available:
                if copy.current_request_id:
                    conflict_request = BookRequest.query.get(copy.current_request_id)
                    student_name = conflict_request.student.full_name if conflict_request and conflict_request.student else "Неизвестно"
                    conflicts.append(f"{code} (выдан студенту {student_name})")
                else:
                    conflicts.append(f"{code} (уже занят)")
                continue
            reserved_copies.append(copy)
        if conflicts:
            conflict_msg = "; ".join(conflicts)
            return jsonify({'success': False, 'error': f'Невозможно выдать: {conflict_msg}'}), 400
        for copy in reserved_copies:
            copy.current_request_id = book_request.id
            copy.is_available = False
        book_request.issued_copy_codes = ','.join([c.copy_code for c in reserved_copies])
        book_request.status = 'выдано'
        book_request.issue_date = datetime.now()
        book_request.planned_return_date = datetime.now() + timedelta(days=14)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Выдача подтверждена'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/admin/cancel-request/<int:request_id>', methods=['POST'])
@admin_required
def cancel_request(request_id):
    try:
        book_request = BookRequest.query.get_or_404(request_id)
        if book_request.status != 'ожидание':
            return jsonify({'success': False, 'error': 'Можно отменить только запросы в статусе "ожидание"'}), 400
        copies = BookCopy.query.filter_by(current_request_id=request_id).all()
        for copy in copies:
            copy.is_available = True
            copy.current_request_id = None
        book_request.status = 'отменено'
        db.session.commit()
        return jsonify({'success': True, 'message': 'Запрос отменён'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/admin/confirm-return/<int:request_id>', methods=['POST'])
@admin_required
def confirm_return(request_id):
    try:
        book_request = BookRequest.query.get_or_404(request_id)
        if book_request.status != 'выдано':
            return jsonify({'success': False, 'error': 'Можно вернуть только выданные книги'}), 400
        copies = BookCopy.query.filter_by(current_request_id=request_id).all()
        for copy in copies:
            copy.is_available = True
            copy.current_request_id = None
        book_request.status = 'возвращено'
        book_request.actual_return_date = datetime.now()
        db.session.commit()
        return jsonify({'success': True, 'message': 'Возврат подтверждён'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

def search_book_smart(book_name, query):
    if not book_name or not query:
        return False
    name_lower = str(book_name).lower()
    query_lower = str(query).lower()
    name_clean = re.sub(r'[^а-яa-z0-9әөүңқғіһұ\s]', ' ', name_lower)
    query_clean = re.sub(r'[^а-яa-z0-9әөүңқғіһұ\s]', ' ', query_lower)
    name_clean = re.sub(r'\s+', ' ', name_clean.strip())
    query_clean = re.sub(r'\s+', ' ', query_clean.strip())
    name_words = name_clean.split()
    query_words = query_clean.split()
    if not query_words:
        return False
    digit = None
    word_after_digit = None
    main_words = []
    for word in query_words:
        if re.match(r'^\d+$', word):
            digit = word
        elif digit and not word_after_digit:
            word_after_digit = word
        else:
            main_words.append(word)
    if main_words:
        q_idx = 0
        for word in name_words:
            if word.startswith(main_words[q_idx]):
                q_idx += 1
                if q_idx == len(main_words):
                    break
        if q_idx < len(main_words):
            return False
    if digit:
        if digit not in name_lower:
            return False
        if word_after_digit:
            found = False
            positions = [m.start() for m in re.finditer(re.escape(digit), name_lower)]
            for pos in positions:
                after_text = name_lower[pos + len(digit):pos + len(digit) + 100]
                after_clean = re.sub(r'[- .]+', ' ', after_text.strip()).strip()
                if after_clean:
                    after_words = after_clean.split()
                    if after_words and after_words[0].startswith(word_after_digit):
                        found = True
                        break
            if not found:
                return False
    return True

@app.route('/search-books')
def search_books():
    query = request.args.get('q', '').strip()
    group_id = request.args.get('group_id', type=int)
    if not group_id:
        return jsonify([])
    group = Group.query.get(group_id)
    if not group:
        return jsonify([])
    books_query = Book.query.filter(or_(Book.language == group.language, Book.language == 'both'), Book.course == group.course)
    books = books_query.all()
    available_books = []
    for book in books:
        if query:
            if not search_book_smart(book.name, query):
                continue
        if book.available_quantity > 0:
            available_books.append({'id': book.id, 'name': book.name, 'publisher': book.publisher or '—', 'available': book.available_quantity})
    return jsonify(available_books)

@app.route('/admin/db-manager', methods=['GET', 'POST'])
def db_manager():
    message = None
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'delete_book':
            book_id = request.form.get('book_id')
            book = Book.query.get(book_id)
            if book:
                db.session.delete(book)
                db.session.commit()
                message = f"Книга '{book.name}' и все её экземпляры удалены"
        elif action == 'delete_copy':
            copy_id = request.form.get('copy_id')
            copy = BookCopy.query.get(copy_id)
            if copy:
                db.session.delete(copy)
                db.session.commit()
                message = f"Экземпляр {copy.copy_code} удалён"
        elif action == 'add_book':
            name = request.form.get('name')
            year = request.form.get('year')
            language = request.form.get('language')
            course = request.form.get('course')
            if name and year and course:
                new_book = Book(name=name, year=int(year), language=language, course=int(course), total_quantity=0)
                db.session.add(new_book)
                db.session.commit()
                message = f"Книга '{name}' добавлена (курс {course})"
            else:
                message = "Заполните все поля!"
        elif action == 'add_copy':
            book_id = request.form.get('book_id')
            copy_code = request.form.get('copy_code')
            if book_id and copy_code:
                book = Book.query.get(book_id)
                if book:
                    new_copy = BookCopy(copy_code=copy_code, book_id=book.id, is_available=True, current_request_id=None)
                    db.session.add(new_copy)
                    book.total_quantity += 1
                    db.session.commit()
                    message = f"Экземпляр {copy_code} добавлен к книге '{book.name}'"
        elif action == 'edit_book':
            book_id = request.form.get('book_id')
            book = Book.query.get(book_id)
            if book:
                book.name = request.form.get('name', book.name)
                book.year = int(request.form.get('year', book.year))
                book.language = request.form.get('language', book.language)
                book.course = int(request.form.get('course', book.course))
                db.session.commit()
                message = f"Книга '{book.name}' обновлена"
        elif action == 'edit_copy':
            copy_id = request.form.get('copy_id')
            copy = BookCopy.query.get(copy_id)
            if copy:
                new_code = request.form.get('copy_code')
                if new_code and new_code != copy.copy_code:
                    existing = BookCopy.query.filter(BookCopy.copy_code == new_code, BookCopy.id != copy.id).first()
                    if existing:
                        message = f"Код {new_code} уже используется!"
                    else:
                        copy.copy_code = new_code
                        db.session.commit()
                        message = f"Код экземпляра изменён на {new_code}"
                else:
                    message = "Новый код не указан или не изменился"
    books = Book.query.order_by(Book.id).all()
    copies = BookCopy.query.order_by(BookCopy.book_id, BookCopy.copy_code).all()
    return render_template('db_manager.html', books=books, copies=copies, message=message)

if __name__ == '__main__':
    app.run(debug=True)
