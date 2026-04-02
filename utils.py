# utils.py
import re

def contains_all_words(text, query):
    """
    Проверяет, содержит ли текст ВСЕ слова из запроса (без учета регистра, порядка не важен).
    Подходит для поиска "русский язык", "Сабитова З.К." и т.д.
    """
    if not text or not query:
        return False
    
    text_lower = str(text).lower()
    query_lower = str(query).lower()
    
    # Разбиваем запрос на слова (игнорируем пунктуацию)
    query_words = re.findall(r'\w+', query_lower)
    
    if not query_words:
        return False
    
    # Проверяем наличие каждого слова в тексте
    return all(word in text_lower for word in query_words)