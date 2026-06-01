import sqlite3
import datetime

def init_db():
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    
    # Таблица пользователей
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        balance INTEGER DEFAULT 5,  -- Баланс запросов (5 бесплатно при старте)
        referrer_id INTEGER,        -- Кто пригласил
        joined_date TIMESTAMP
    )
    ''')
    
    conn.commit()
    conn.close()

def add_user(user_id, username, referrer_id=None):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT user_id FROM users WHERE user_id = ?', (user_id,))
    if not cursor.fetchone():
        cursor.execute('INSERT INTO users (user_id, username, referrer_id, joined_date) VALUES (?, ?, ?, ?)',
                       (user_id, username, referrer_id, datetime.datetime.now()))
        
        # Если есть реферал, даем бонус пригласившему
        if referrer_id:
            cursor.execute('UPDATE users SET balance = balance + 5 WHERE user_id = ?', (referrer_id,))
            
        conn.commit()
        is_new = True
    else:
        is_new = False
    conn.close()
    return is_new

def get_user_data(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT balance, referrer_id FROM users WHERE user_id = ?', (user_id,))
    data = cursor.fetchone()
    conn.close()
    return {'balance': data[0], 'referrer_id': data[1]} if data else None

def get_referral_count(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM users WHERE referrer_id = ?', (user_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def use_request(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET balance = balance - 1 WHERE user_id = ? AND balance > 0', (user_id,))
    success = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return success

def add_balance(user_id, amount):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
    conn.commit()
    conn.close()
