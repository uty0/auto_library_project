# fill_db_from_excel.py
import pandas as pd
import re
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app import app, db
from models import Book, BookCopy, Group, Student

# Полная очистка старой базы
db_path = 'database.db'
if os.path.exists(db_path):
    os.remove(db_path)
    print("Старая база удалена. Создаём новую...")

engine = create_engine(f'sqlite:///{db_path}')
db.Model.metadata.create_all(engine)

Session = sessionmaker(bind=engine)
session = Session()

# ───────────────────────────────────────────────
# 1. Добавляем тестовые группы и студентов
# ───────────────────────────────────────────────
groups_data = [
    {"name": "Руд-101", "language": "ru", "course": 10},
    {"name": "Руд-102", "language": "kz", "course": 10},
    {"name": "Аб-101", "language": "both", "course": 11},
    {"name": "Аб-102", "language": "ru", "course": 11},
    {"name": "Тест-11", "language": "kz", "course": 11},
]

for g_data in groups_data:
    group = Group(
        name=g_data["name"],
        language=g_data["language"],
        course=g_data["course"]
    )
    session.add(group)
    session.flush()

    for i in range(1, 6):
        student = Student(
            full_name=f"Студент {i} {g_data['name']}",
            group_id=group.id
        )
        session.add(student)

print(f"Добавлено тестовых групп: {len(groups_data)}")
print("Добавлено тестовых студентов: 25")

# ───────────────────────────────────────────────
# 2. Импорт книг и экземпляров
# ───────────────────────────────────────────────

df = pd.read_excel('Список учебников 10_11 для АИС выдача(1).xlsx', header=1)
df.columns = ['num_pp', 'copy_code', 'author_title', 'publisher', 'year']

df = df.dropna(subset=['copy_code', 'author_title'])
df['year'] = pd.to_numeric(df['year'], errors='coerce').fillna(0).astype(int)

def normalize_copy_code(code):
    return str(code).strip().replace(' ', '')

df['copy_code'] = df['copy_code'].apply(normalize_copy_code)

def parse_copy_code(code):
    match = re.match(r'^(\d+)\((\d+)\)$', code)
    if match:
        return int(match.group(1)), int(match.group(2))
    return 0, 0

df[['general_id', 'instance_num']] = df['copy_code'].apply(lambda x: pd.Series(parse_copy_code(x)))

grouped = df.groupby('general_id')

book_records = []

for general_id in sorted(grouped.groups.keys()):
    group = grouped.get_group(general_id)
    
    unique_codes = group['copy_code'].unique()
    
    nums = [parse_copy_code(c)[1] for c in unique_codes if parse_copy_code(c)[1] != 0]
    if not nums:
        continue
    
    min_num = min(nums)
    max_num = max(nums)
    
    generated_codes = [f"{general_id}({i})" for i in range(min_num, max_num + 1)]
    
    first_row = group.iloc[0]
    name = str(first_row['author_title']).strip()
    publisher = str(first_row['publisher']).strip() if pd.notna(first_row['publisher']) else None
    year = int(first_row['year']) if pd.notna(first_row['year']) else 0
    
    # Определение языка по названию
    title_lower = name.lower()

    # Казахские символы или ключевые слова (приоритет выше всего)
    has_kazakh = (
        re.search(r'[әөүңқғіһұ]', title_lower) or
        any(word in title_lower for word in [
            'сынып', 'оқулық', 'әскери', 'дайындық', 'бөлім', 'қазақ тілі', 'қазақ', 'тілі', 'әдебиет',
            'математика арнайы', 'жмб', 'арнайы мектеп', 'зерде бұзылыстары'
        ])
    )

    # Английский — только для both
    has_english = any(word in title_lower for word in [
        'english', 'инглиш', 'ағылшын тілі', 'english language', 'ағылшын', 'ингл', 'english'
    ])

    if has_english:
        language = 'both'
    elif has_kazakh:
        language = 'kz'  # казахские слова/символы всегда kz (даже если есть русский)
    else:
        language = 'ru'

    book_records.append({
        'general_id': general_id,
        'name': name,
        'publisher': publisher,
        'year': year,
        'copy_codes': generated_codes,
        'language': language
    })

book_records.sort(key=lambda x: x['general_id'])

added_books = 0
added_copies = 0

for record in book_records:
    book = Book(
        name=record['name'],
        year=record['year'],
        total_quantity=len(record['copy_codes']),
        language=record['language'],
        course=1,
        publisher=record['publisher']
    )
    session.add(book)
    session.flush()
    
    for copy_code in record['copy_codes']:
        exists = session.query(BookCopy).filter_by(copy_code=copy_code).first()
        if not exists:
            copy = BookCopy(
                copy_code=copy_code,
                book_id=book.id,
                is_available=True,
                current_request_id=None
            )
            session.add(copy)
            added_copies += 1
    
    added_books += 1

session.commit()

print(f"Добавлено книг: {added_books}")
print(f"Добавлено экземпляров: {added_copies}")

# Проверка
with app.app_context():
    print("\nПервые 5 книг:")
    books = Book.query.order_by(Book.id).limit(5).all()
    for book in books:
        copies = [c.copy_code for c in BookCopy.query.filter_by(book_id=book.id).order_by(BookCopy.copy_code).all()]
        print(f"ID {book.id}: {book.name[:80]}... (язык: {book.language}, экз.: {book.total_quantity})")
        print(f"  Первые 5 кодов: {', '.join(copies[:5])} {'...' if len(copies) > 5 else ''}")