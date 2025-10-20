from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters
import sqlite3
from datetime import datetime
import os

# ⚠️ ЗАМЕНИ НА СВОЙ ТОКЕН!
BOT_TOKEN = "8226639183:AAFaYjaG7t4LktOAigjI5bGspSKx5jX4lMY"

# ⚠️ ЗАМЕНИ НА СВОЙ TELEGRAM ID!
ADMIN_IDS = [5333443754]  # Твой ID

# База данных
class Database:
    def __init__(self):
        self.conn = sqlite3.connect('tickets.db', check_same_thread=False)
        self.init_db()
    
    def init_db(self):
        cursor = self.conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS tickets
                         (id INTEGER PRIMARY KEY,
                          user_id INTEGER,
                          username TEXT,
                          first_name TEXT,
                          ticket_type TEXT,
                          ticket_number TEXT,
                          is_paid BOOLEAN DEFAULT FALSE,
                          payment_proof TEXT,
                          proof_verified BOOLEAN DEFAULT FALSE,
                          created_at TIMESTAMP)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS user_actions
                         (id INTEGER PRIMARY KEY,
                          user_id INTEGER,
                          action TEXT,
                          details TEXT,
                          created_at TIMESTAMP)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS pending_checks
                         (id INTEGER PRIMARY KEY,
                          user_id INTEGER,
                          file_id TEXT,
                          message TEXT,
                          status TEXT DEFAULT 'pending',
                          created_at TIMESTAMP)''')
        self.conn.commit()
    
    def log_action(self, user_id, action, details=""):
        cursor = self.conn.cursor()
        cursor.execute('''INSERT INTO user_actions 
                         (user_id, action, details, created_at)
                         VALUES (?, ?, ?, ?)''',
                     (user_id, action, details, datetime.now()))
        self.conn.commit()
    
    def create_ticket(self, user_id, username, first_name, ticket_type):
        ticket_number = f"#{str(user_id)[-4:].zfill(4)}"
        cursor = self.conn.cursor()
        cursor.execute('''INSERT INTO tickets 
                         (user_id, username, first_name, ticket_type, ticket_number, created_at)
                         VALUES (?, ?, ?, ?, ?, ?)''',
                     (user_id, username, first_name, ticket_type, ticket_number, datetime.now()))
        self.conn.commit()
        
        self.log_action(user_id, "Создан билет", f"Тип: {ticket_type}, Номер: {ticket_number}")
        return ticket_number
    
    def get_user_ticket(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('''SELECT * FROM tickets WHERE user_id = ?''', (user_id,))
        return cursor.fetchone()
    
    def add_pending_check(self, user_id, file_id, message=""):
        cursor = self.conn.cursor()
        cursor.execute('''INSERT INTO pending_checks 
                         (user_id, file_id, message, created_at)
                         VALUES (?, ?, ?, ?)''',
                     (user_id, file_id, message, datetime.now()))
        self.conn.commit()
        return cursor.lastrowid
    
    def get_pending_checks(self):
        cursor = self.conn.cursor()
        cursor.execute('''SELECT * FROM pending_checks WHERE status = 'pending' ORDER BY created_at DESC''')
        return cursor.fetchall()
    
    def approve_check(self, check_id, user_id):
        cursor = self.conn.cursor()
        # Обновляем статус чека
        cursor.execute('''UPDATE pending_checks SET status = 'approved' WHERE id = ?''', (check_id,))
        # Отмечаем билет как оплаченный
        cursor.execute('''UPDATE tickets SET is_paid = TRUE, proof_verified = TRUE, 
                         payment_proof = 'Подтверждено администратором' WHERE user_id = ?''', (user_id,))
        self.conn.commit()
        
        self.log_action(user_id, "Чек подтвержден админом", f"ID чека: {check_id}")
    
    def reject_check(self, check_id, user_id):
        cursor = self.conn.cursor()
        cursor.execute('''UPDATE pending_checks SET status = 'rejected' WHERE id = ?''', (check_id,))
        self.conn.commit()
        
        self.log_action(user_id, "Чек отклонен админом", f"ID чека: {check_id}")
    
    def get_all_tickets(self):
        cursor = self.conn.cursor()
        cursor.execute('''SELECT * FROM tickets WHERE is_paid = TRUE''')
        return cursor.fetchall()
    
    def get_all_users(self):
        cursor = self.conn.cursor()
        cursor.execute('''SELECT * FROM tickets''')
        return cursor.fetchall()
    
    def get_user_actions(self, user_id=None):
        cursor = self.conn.cursor()
        if user_id:
            cursor.execute('''SELECT * FROM user_actions WHERE user_id = ? ORDER BY created_at DESC''', (user_id,))
        else:
            cursor.execute('''SELECT * FROM user_actions ORDER BY created_at DESC LIMIT 50''')
        return cursor.fetchall()
    
    def get_stats(self):
        cursor = self.conn.cursor()
        
        cursor.execute('''SELECT COUNT(*) FROM tickets''')
        total_tickets = cursor.fetchone()[0]
        
        cursor.execute('''SELECT COUNT(*) FROM tickets WHERE is_paid = TRUE''')
        paid_tickets = cursor.fetchone()[0]
        
        cursor.execute('''SELECT COUNT(*) FROM user_actions''')
        total_actions = cursor.fetchone()[0]
        
        cursor.execute('''SELECT COUNT(*) FROM pending_checks WHERE status = 'pending' ''')
        pending_checks = cursor.fetchone()[0]
        
        cursor.execute('''SELECT ticket_type, COUNT(*) FROM tickets WHERE is_paid = TRUE GROUP BY ticket_type''')
        type_stats = cursor.fetchall()
        
        return {
            'total_tickets': total_tickets,
            'paid_tickets': paid_tickets,
            'total_actions': total_actions,
            'pending_checks': pending_checks,
            'type_stats': type_stats
        }

db = Database()

# Проверка админа
def is_admin(user_id):
    return user_id in ADMIN_IDS

# Главное меню с фото
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Определяем откуда пришел запрос - из команды или из callback
    if update.message:
        user = update.effective_user
        # Для сообщений отправляем фото с текстом
        try:
            photo_url = "https://via.placeholder.com/400x200/1a1a1a/ffffff?text=MAFIA+NIGHT"
            await update.message.reply_photo(
                photo=photo_url,
                caption=get_welcome_text(),
                reply_markup=get_main_keyboard(user.id),
                parse_mode="Markdown"
            )
            return
        except:
            # Если фото не загружается - отправляем только текст
            await update.message.reply_text(
                get_welcome_text(),
                reply_markup=get_main_keyboard(user.id),
                parse_mode="Markdown"
            )
    else:
        # Для callback запросов редактируем существующее сообщение
        query = update.callback_query
        await query.answer()
        user = query.from_user
        
        await query.edit_message_text(
            get_welcome_text(),
            reply_markup=get_main_keyboard(user.id),
            parse_mode="Markdown"
        )

def get_welcome_text():
    return """
🎭 *MAFIA NIGHT* - самое громкое мероприятие сезона!

⚡ *Успей купить билет ДО ПОВЫШЕНИЯ ЦЕН!*
⏰ Цены растут через: 2 дня!
🎫 Осталось билетов: 12

*Выбери действие ниже:* 👇
    """

def get_main_keyboard(user_id):
    ticket = db.get_user_ticket(user_id)
    has_ticket = ticket and ticket[6]  # is_paid
    
    keyboard = [
        [InlineKeyboardButton("🎫 КУПИТЬ БИЛЕТ", callback_data="buy_ticket")],
    ]
    
    if has_ticket:
        keyboard.append([InlineKeyboardButton("👀 ПОСМОТРЕТЬ МОЙ БИЛЕТ", callback_data="view_ticket")])
    
    if is_admin(user_id):
        keyboard.append([InlineKeyboardButton("👑 АДМИН ПАНЕЛЬ", callback_data="admin_panel")])
    
    return InlineKeyboardMarkup(keyboard)
# Админ панель
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    
    if not is_admin(user.id):
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    stats = db.get_stats()
    
    admin_text = f"""
👑 *АДМИН ПАНЕЛЬ MAFIA NIGHT*

📊 *ОБЩАЯ СТАТИСТИКА:*
• Всего билетов: {stats['total_tickets']}
• Оплачено: {stats['paid_tickets']}
• Всего действий: {stats['total_actions']}
• ⚠️ Ожидают проверки: {stats['pending_checks']}

💰 *ПРОДАЖИ ПО ТИПАМ:*
"""
    
    for ticket_type, count in stats['type_stats']:
        admin_text += f"• {ticket_type}: {count} шт.\n"
    
    admin_text += "\n⚡ *БЫСТРЫЕ ДЕЙСТВИЯ:*"
    
    keyboard = [
        [InlineKeyboardButton("📊 ДЕТАЛЬНАЯ СТАТИСТИКА", callback_data="admin_stats")],
        [InlineKeyboardButton("👥 ВСЕ ПОЛЬЗОВАТЕЛИ", callback_data="admin_users")],
        [InlineKeyboardButton("📝 ПОСЛЕДНИЕ ДЕЙСТВИЯ", callback_data="admin_actions")],
        [InlineKeyboardButton("🔍 ПРОВЕРИТЬ ЧЕКИ", callback_data="admin_checks")],
        [InlineKeyboardButton("🔙 ГЛАВНОЕ МЕНЮ", callback_data="main_menu")]
    ]
    
    await query.edit_message_text(
        admin_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

# Проверка чеков админом
async def admin_checks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    
    if not is_admin(user.id):
        await query.answer("Доступ запрещен", show_alert=True)
        return
    
    pending_checks = db.get_pending_checks()
    
    if not pending_checks:
        keyboard = [
            [InlineKeyboardButton("ОБНОВИТЬ", callback_data="admin_checks")],
            [InlineKeyboardButton("АДМИН ПАНЕЛЬ", callback_data="admin_panel")]
        ]
        await query.edit_message_text(
            "НЕТ ЧЕКОВ ДЛЯ ПРОВЕРКИ\n\nВсе чеки проверены!",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return
    
    # Берем первый чек из очереди
    check = pending_checks[0]
    check_id, user_id, file_id, message, status, created_at = check
    
    # Получаем информацию о пользователе
    user_ticket = db.get_user_ticket(user_id)
    
    # УБИРАЕМ MARKDOWN РАЗМЕТКУ чтобы избежать ошибок
    check_text = f"""
ЧЕК ДЛЯ ПРОВЕРКИ #{check_id}

ПОЛЬЗОВАТЕЛЬ:
• ID: {user_id}
• Имя: {user_ticket[3] if user_ticket else 'N/A'}
• Ник: @{user_ticket[2] if user_ticket else 'N/A'}
• Билет: {user_ticket[5] if user_ticket else 'N/A'}

ОТПРАВЛЕН: {created_at[:16]}

СООБЩЕНИЕ: {message if message else 'Нет сообщения'}
"""
    
    keyboard = [
        [InlineKeyboardButton("ПОДТВЕРДИТЬ ОПЛАТУ", callback_data=f"approve_{check_id}")],
        [InlineKeyboardButton("ОТКЛОНИТЬ ЧЕК", callback_data=f"reject_{check_id}")],
        [InlineKeyboardButton("ПРОПУСТИТЬ", callback_data="admin_checks")],
        [InlineKeyboardButton("АДМИН ПАНЕЛЬ", callback_data="admin_panel")]
    ]
    
    try:
        # Отправляем фото чека БЕЗ Markdown
        await query.message.reply_photo(
            photo=file_id,
            caption=check_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        await query.delete_message()
    except Exception as e:
        print(f"Ошибка при отправке фото: {e}")
        await query.edit_message_text(
            f"{check_text}\n\nОшибка загрузки фото чека",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
# Подтверждение чека админом
async def approve_check(update: Update, context: ContextTypes.DEFAULT_TYPE, check_id: int):
    query = update.callback_query
    user = query.from_user
    
    if not is_admin(user.id):
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    # Находим чек
    pending_checks = db.get_pending_checks()
    check_to_approve = None
    for check in pending_checks:
        if check[0] == check_id:
            check_to_approve = check
            break
    
    if not check_to_approve:
        await query.answer("❌ Чек уже обработан", show_alert=True)
        return
    
    user_id = check_to_approve[1]
    
    # Подтверждаем оплату
    db.approve_check(check_id, user_id)
    
    # Уведомляем пользователя
    try:
        await context.bot.send_message(
            user_id,
            "🎉 *ОПЛАТА ПОДТВЕРЖДЕНА!*\n\n"
            "Ваш чек проверен и оплата подтверждена администратором. "
            "Теперь вы можете посмотреть свой билет!",
            parse_mode="Markdown"
        )
    except:
        pass
    
    await query.answer("✅ Оплата подтверждена!", show_alert=True)
    await admin_checks(update, context)  # Возвращаемся к списку чеков

# Отклонение чека админом
async def reject_check(update: Update, context: ContextTypes.DEFAULT_TYPE, check_id: int):
    query = update.callback_query
    user = query.from_user
    
    if not is_admin(user.id):
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    # Находим чек
    pending_checks = db.get_pending_checks()
    check_to_reject = None
    for check in pending_checks:
        if check[0] == check_id:
            check_to_reject = check
            break
    
    if not check_to_reject:
        await query.answer("❌ Чек уже обработан", show_alert=True)
        return
    
    user_id = check_to_reject[1]
    
    # Отклоняем чек
    db.reject_check(check_id, user_id)
    
    # Уведомляем пользователя
    try:
        await context.bot.send_message(
            user_id,
            "❌ *ЧЕК ОТКЛОНЕН*\n\n"
            "Администратор отклонил ваш чек. "
            "Возможно, фото нечитаемое или это не чек об оплате. "
            "Пожалуйста, отправьте четкое фото чека еще раз.",
            parse_mode="Markdown"
        )
    except:
        pass
    
    await query.answer("❌ Чек отклонен", show_alert=True)
    await admin_checks(update, context)  # Возвращаемся к списку чеков

# Обработчик фотографий (чеков) - ТЕПЕРЬ С МОДЕРАЦИЕЙ
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    photo = update.message.photo[-1]
    file_id = photo.file_id
    caption = update.message.caption or ""
    
    # Логируем действие
    db.log_action(user.id, "Отправлен чек на проверку")
    
    # Добавляем в очередь на проверку
    check_id = db.add_pending_check(user.id, file_id, caption)
    
    # Отправляем подтверждение пользователю
    await update.message.reply_text(
        "📨 *ЧЕК ОТПРАВЛЕН НА ПРОВЕРКУ!*\n\n"
        "✅ Ваш чек получен и отправлен на проверку администратору.\n"
        "⏳ *Время проверки:* до 15 минут\n"
        "🔔 Вы получите уведомление, когда чек будет проверен.\n\n"
        "*Статус:* ⏳ Ожидает проверки",
        parse_mode="Markdown"
    )
    
    # Уведомляем админов о новом чеке
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(
                admin_id,
                f"🔔 *НОВЫЙ ЧЕК ДЛЯ ПРОВЕРКИ!*\n\n"
                f"Чек ID: #{check_id}\n"
                f"Пользователь: {user.first_name} (@{user.username})\n"
                f"ID: {user.id}\n"
                f"Время: {datetime.now().strftime('%H:%M %d.%m.%Y')}\n\n"
                f"Используйте админ-панель для проверки.",
                parse_mode="Markdown"
            )
        except:
            pass

# Обработчик всех кнопок (добавляем обработку модерации)
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    
    db.log_action(user.id, f"Нажата кнопка: {query.data}")
    
    # Главное меню
    if query.data == "main_menu":
        await start(update, context)
        return
    
    # Админские функции
    elif query.data == "admin_panel":
        await admin_panel(update, context)
        return
    elif query.data == "admin_stats":
        await admin_stats(update, context)
        return
    elif query.data == "admin_users":
        await admin_users(update, context)
        return
    elif query.data == "admin_actions":
        await admin_actions(update, context)
        return
    elif query.data == "admin_checks":
        await admin_checks(update, context)
        return
    
    # Обработка подтверждения/отклонения чеков
    elif query.data.startswith('approve_'):
        check_id = int(query.data.split('_')[1])
        await approve_check(update, context, check_id)
        return
    elif query.data.startswith('reject_'):
        check_id = int(query.data.split('_')[1])
        await reject_check(update, context, check_id)
        return
    
    # [ОСТАЛЬНОЙ КОД ОБРАБОТКИ КНОПОК...]
    # Покупка билета
    elif query.data == "buy_ticket":
        keyboard = [
            [InlineKeyboardButton("👥 ПАРНЫЙ БИЛЕТ - 1700₽", callback_data="ticket_pair")],
            [InlineKeyboardButton("👤 СОЛО БИЛЕТ - 1000₽", callback_data="ticket_solo")],
            [InlineKeyboardButton("🔙 НАЗАД", callback_data="main_menu")]
        ]
        await query.edit_message_text(
            "🎪 *Выберите тип билета:*\n\n"
            "👥 *ПАРНЫЙ БИЛЕТ - 1700₽*\n"
            "• Вход для двоих\n"
            "• 2 бесплатных коктейля\n"
            "• Общая фотография\n\n"
            "👤 *СОЛО БИЛЕТ - 1000₽*\n"
            "• Вход для одного\n"
            "• 1 бесплатный коктейль\n"
            "• Знакомства с участниками",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
    
    # Выбор парного билета
    elif query.data == "ticket_pair":
        db.create_ticket(user.id, user.username, user.first_name, "Парный билет")
        keyboard = [
            [InlineKeyboardButton("💳 ПЕРЕЙТИ К ОПЛАТЕ", callback_data="payment_pair")],
            [InlineKeyboardButton("🔙 ВЫБРАТЬ ДРУГОЙ БИЛЕТ", callback_data="buy_ticket")]
        ]
        await query.edit_message_text(
            "👥 *Вы выбрали: ПАРНЫЙ БИЛЕТ*\n\n"
            "💵 *Стоимость: 1700₽*\n"
            "🎟️ *Включено:*\n"
            "• Вход для 2 человек\n"
            "• 2 авторских коктейля\n"
            "• Общая фотография с организаторами\n\n"
            "Нажмите кнопку ниже для оплаты 👇",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
    
    # Выбор соло билета
    elif query.data == "ticket_solo":
        db.create_ticket(user.id, user.username, user.first_name, "Соло билет")
        keyboard = [
            [InlineKeyboardButton("💳 ПЕРЕЙТИ К ОПЛАТЕ", callback_data="payment_solo")],
            [InlineKeyboardButton("🔙 ВЫБРАТЬ ДРУГОЙ БИЛЕТ", callback_data="buy_ticket")]
        ]
        await query.edit_message_text(
            "👤 *Вы выбрали: СОЛО БИЛЕТ*\n\n"
            "💵 *Стоимость: 1000₽*\n"
            "🎟️ *Включено:*\n"
            "• Вход для 1 человека\n"
            "• 1 авторский коктейль\n"
            "• Знакомства с участниками\n\n"
            "Нажмите кнопку ниже для оплаты 👇",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
    
    # Оплата парного билета
    elif query.data == "payment_pair":
        keyboard = [
            [InlineKeyboardButton("✅ Я ОПЛАТИЛ(А)", callback_data="confirm_payment")],
            [InlineKeyboardButton("🔙 НАЗАД", callback_data="ticket_pair")]
        ]
        await query.edit_message_text(
            "💳 *ОПЛАТА ПАРНОГО БИЛЕТА*\n\n"
            "💰 *Сумма: 1700₽*\n\n"
            "📱 *Для оплаты переведите на карту:*\n"
            "`2200 1234 5678 9012`\n"
            "🏦 *Тинькофф Банк*\n\n"
            "📸 *После оплаты:*\n"
            "1. Нажмите кнопку 'Я ОПЛАТИЛ(А)'\n"
            "2. Отправьте скриншот чека\n"
            "3. Дождитесь проверки администратором\n"
            "4. Получите электронный билет",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
    
    # Оплата соло билета
    elif query.data == "payment_solo":
        keyboard = [
            [InlineKeyboardButton("✅ Я ОПЛАТИЛ(А)", callback_data="confirm_payment")],
            [InlineKeyboardButton("🔙 НАЗАД", callback_data="ticket_solo")]
        ]
        await query.edit_message_text(
            "💳 *ОПЛАТА СОЛО БИЛЕТА*\n\n"
            "💰 *Сумма: 1000₽*\n\n"
            "📱 *Для оплаты переведите на карту:*\n"
            "`2200 1234 5678 9012`\n"
            "🏦 *Тинькофф Банк*\n\n"
            "📸 *После оплаты:*\n"
            "1. Нажмите кнопку 'Я ОПЛАТИЛ(А)'\n"
            "2. Отправьте скриншот чека\n"
            "3. Дождитесь проверки администратором\n"
            "4. Получите электронный билет",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
    
    # Подтверждение оплаты
    elif query.data == "confirm_payment":
        await query.edit_message_text(
            "📨 *ОТПРАВЬТЕ СКРИНШОТ ЧЕКА*\n\n"
            "Пожалуйста, отправьте четкий скриншот или фото чека об оплате.\n\n"
            "⚠️ *Важно:*\n"
            "• Чек должен быть читаемым\n"
            "• Должна быть видна сумма и получатель\n"
            "• Фото не должно быть размытым\n\n"
            "⏳ *После отправки:*\n"
            "• Администратор проверит чек (до 15 минут)\n"
            "• Вы получите уведомление о результате\n"
            "• После подтверждения получите билет",
            parse_mode="Markdown"
        )
    
    # Просмотр билета
    elif query.data == "view_ticket":
        ticket = db.get_user_ticket(user.id)
        if ticket and ticket[6]:  # is_paid
            ticket_info = f"""
🎟️ *ВАШ БИЛЕТ АКТИВИРОВАН!*

✅ *Регистрация на MAFIA NIGHT одобрена!*

*Номер билета:* {ticket[5]}
*Тип билета:* {ticket[4]}

🗓 *Дата:* 15 ноября
⏰ *Начало:* 23:30

📍 *Место:* Secret Location
(адрес будет отправлен за 24 часа)

⚠️ *Важно:*
• Строго 18+
• При себе иметь удостоверение личности
• Покажите этот билет на входе

_До встречи в мире мафии!_ 🎭
"""
            # ДОБАВЛЯЕМ КНОПКУ НАЗАД
            keyboard = [
                [InlineKeyboardButton("🔙 ГЛАВНОЕ МЕНЮ", callback_data="main_menu")]
            ]
            await query.edit_message_text(
                ticket_info,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        else:
            keyboard = [
                [InlineKeyboardButton("🎫 КУПИТЬ БИЛЕТ", callback_data="buy_ticket")],
                [InlineKeyboardButton("🔙 ГЛАВНОЕ МЕНЮ", callback_data="main_menu")]
            ]
            await query.edit_message_text(
                "❌ *У ВАС НЕТ АКТИВНОГО БИЛЕТА*\n\n"
                "Но вы можете приобрести его прямо сейчас! "
                "Успейте до повышения цен! 🎫",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
# [ДОБАВЬ СЮДА ФУНКЦИИ admin_stats, admin_users, admin_actions ИЗ ПРЕДЫДУЩЕГО КОДА]
async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    
    if not is_admin(user.id):
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    stats = db.get_stats()
    all_tickets = db.get_all_tickets()
    
    total_income = 0
    for ticket in all_tickets:
        if "ПАРНЫЙ" in ticket[4]:  # ticket_type
            total_income += 1700
        else:
            total_income += 1000
    
    stats_text = f"""
📈 *ДЕТАЛЬНАЯ СТАТИСТИКА*

💰 *ФИНАНСЫ:*
• Общий доход: {total_income}₽
• Средний чек: {total_income / max(1, stats['paid_tickets']):.0f}₽

👥 *ПОЛЬЗОВАТЕЛИ:*
• Всего уникальных: {len(set(t[1] for t in all_tickets))}
• С оплаченными билетами: {stats['paid_tickets']}
• Ожидают оплаты: {stats['total_tickets'] - stats['paid_tickets']}

🎫 *БИЛЕТЫ:*
"""
    
    for ticket_type, count in stats['type_stats']:
        price = 1700 if "ПАРНЫЙ" in ticket_type else 1000
        revenue = count * price
        stats_text += f"• {ticket_type}: {count} шт. ({revenue}₽)\n"
    
    keyboard = [
        [InlineKeyboardButton("🔄 ОБНОВИТЬ", callback_data="admin_stats")],
        [InlineKeyboardButton("🔙 АДМИН ПАНЕЛЬ", callback_data="admin_panel")]
    ]
    
    await query.edit_message_text(
        stats_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

# Список пользователей
async def admin_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    
    if not is_admin(user.id):
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    all_users = db.get_all_users()
    
    users_text = "👥 *ВСЕ ПОЛЬЗОВАТЕЛИ*\n\n"
    
    for i, user_data in enumerate(all_users[:20], 1):  # Показываем первые 20
        status = "✅ ОПЛАЧЕНО" if user_data[6] else "⏳ ОЖИДАЕТ"
        users_text += f"{i}. {user_data[3]} (@{user_data[2]})\n"
        users_text += f"   Билет: {user_data[4]} {user_data[5]}\n"
        users_text += f"   Статус: {status}\n"
        users_text += f"   Время: {user_data[8][:16]}\n\n"
    
    if len(all_users) > 20:
        users_text += f"... и еще {len(all_users) - 20} пользователей"
    
    keyboard = [
        [InlineKeyboardButton("🔄 ОБНОВИТЬ", callback_data="admin_users")],
        [InlineKeyboardButton("🔙 АДМИН ПАНЕЛЬ", callback_data="admin_panel")]
    ]
    
    await query.edit_message_text(
        users_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

# Последние действия
async def admin_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    
    if not is_admin(user.id):
        await query.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    recent_actions = db.get_user_actions()
    
    actions_text = "📝 *ПОСЛЕДНИЕ ДЕЙСТВИЯ ПОЛЬЗОВАТЕЛЕЙ*\n\n"
    
    for i, action in enumerate(recent_actions[:15], 1):  # Показываем первые 15
        actions_text += f"{i}. ID {action[1]}\n"
        actions_text += f"   Действие: {action[2]}\n"
        if action[3]:  # details
            actions_text += f"   Детали: {action[3]}\n"
        actions_text += f"   Время: {action[4][:16]}\n\n"
    
    keyboard = [
        [InlineKeyboardButton("🔄 ОБНОВИТЬ", callback_data="admin_actions")],
        [InlineKeyboardButton("🔙 АДМИН ПАНЕЛЬ", callback_data="admin_panel")]
    ]
    
    await query.edit_message_text(
        actions_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )
# Обработчик текстовых сообщений
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    
    # Логируем текстовые сообщения
    db.log_action(user.id, "Текстовое сообщение", f"Текст: {text[:50]}...")
    
    # Если пользователь отправил текст после подтверждения оплаты
    ticket = db.get_user_ticket(user.id)
    if ticket and not ticket[6]:  # Если билет есть но не оплачен
        await update.message.reply_text(
            "📨 *Пожалуйста, отправьте скриншот чека*\n\n"
            "Для подтверждения оплаты нам нужен скриншот или фото чека. "
            "Отправьте его как изображение.",
            parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            "🤖 *MAFIA NIGHT БОТ*\n\n"
            "Используйте кнопки меню для навигации. "
            "Если нужна помощь - нажмите /start",
            parse_mode="Markdown"
        )
def main():
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    print("✅ Бот запущен с системой модерации чеков!")
    print("👑 Новые функции:")
    print("   • Модерация чеков перед подтверждением")
    print("   • Просмотр фото от пользователей")
    print("   • Подтверждение/отклонение чеков")
    print("   • Уведомления пользователям о статусе")
    print("   • Отправка фото при старте")
    
    application.run_polling()

if __name__ == "__main__":
    main()