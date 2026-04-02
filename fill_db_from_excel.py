# fill_db_from_excel.py
import pandas as pd
import re
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app import app, db
from models import Book, BookCopy

# Полная очистка старой базы
db_path = 'database.db'
if os.path.exists(db_path):
    os.remove(db_path)
    print("Старая база удалена. Создаём новую...")

engine = create_engine(f'sqlite:///{db_path}')
db.Model.metadata.create_all(engine)

Session = sessionmaker(bind=engine)
session = Session()

# Чтение Excel
df = pd.read_excel('Список учебников 10_11 для АИС выдача(1).xlsx', header=1)
df.columns = ['num_pp', 'copy_code', 'author_title', 'publisher', 'year']

# Удаляем строки без нужных данных
df = df.dropna(subset=['copy_code', 'author_title'])

# Приводим год к числу
df['year'] = pd.to_numeric(df['year'], errors='coerce').fillna(0).astype(int)

# Нормализация copy_code: убираем пробелы, приводим к виду 74(1)
def normalize_copy_code(code):
    code_str = str(code).strip().replace(' ', '')  # убираем все пробелы
    return code_str

df['copy_code'] = df['copy_code'].apply(normalize_copy_code)

# Функция: извлечение общего ID и номера экземпляра
def parse_copy_code(code):
    match = re.match(r'^(\d+)\((\d+)\)$', code)
    if match:
        return int(match.group(1)), int(match.group(2))
    return 0, 0

df[['general_id', 'instance_num']] = df['copy_code'].apply(lambda x: pd.Series(parse_copy_code(x)))

# Группируем по general_id
grouped = df.groupby('general_id')

book_records = []

for general_id in sorted(grouped.groups.keys()):
    group = grouped.get_group(general_id)
    
    # Уникальные коды (убираем дубли)
    unique_codes = group['copy_code'].unique()
    
    # Находим min и max номер экземпляра
    nums = [parse_copy_code(c)[1] for c in unique_codes if parse_copy_code(c)[1] != 0]
    if not nums:
        continue  # пропускаем группу без номеров
    
    min_num = min(nums)
    max_num = max(nums)
    
    # Генерируем все номера от min до max
    generated_codes = [f"{general_id}({i})" for i in range(min_num, max_num + 1)]
    
    # Берём метаданные из первой строки
    first_row = group.iloc[0]
    name = str(first_row['author_title']).strip()
    publisher = str(first_row['publisher']).strip() if pd.notna(first_row['publisher']) else None
    year = int(first_row['year']) if pd.notna(first_row['year']) else 0
    
    book_records.append({
        'general_id': general_id,
        'name': name,
        'publisher': publisher,
        'year': year,
        'copy_codes': generated_codes
    })

# Сортируем книги по general_id
book_records.sort(key=lambda x: x['general_id'])

# Вставка в БД
added_books = 0
added_copies = 0

for record in book_records:
    book = Book(
        name=record['name'],
        year=record['year'],
        total_quantity=len(record['copy_codes']),
        language='ru',
        course=1,
        publisher=record['publisher']
    )
    session.add(book)
    session.flush()  # получаем book.id
    
    for copy_code in record['copy_codes']:
        # Проверяем на существование (на всякий случай)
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

# Проверка порядка (внутри контекста приложения)
with app.app_context():
    print("\nПервые 5 книг и их экземпляры:")
    books = Book.query.order_by(Book.id).limit(5).all()
    for book in books:
        copies = [c.copy_code for c in BookCopy.query.filter_by(book_id=book.id).order_by(BookCopy.copy_code).all()]
        print(f"Книга ID {book.id}: {book.name[:80]}... (экземпляров: {book.total_quantity})")
        print(f"  Первые 5 кодов: {', '.join(copies[:5])} {'...' if len(copies) > 5 else ''}")