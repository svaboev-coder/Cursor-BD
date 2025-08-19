#!/usr/bin/env python3
"""
Универсальный переключатель Telegram ботов
Поддерживает GigaChat и YandexCloud
"""

import os
import ssl
import logging
import time
import threading
import requests
import urllib3
from dotenv import load_dotenv
import telebot
from telebot import types
from gigachat import GigaChat
from yandex_cloud_ml_sdk import YCloudML

# Отключаем проверку SSL сертификатов глобально
ssl._create_default_https_context = ssl._create_unverified_context

# Дополнительные настройки SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Загружаем переменные окружения
load_dotenv()

# Получаем токены из переменных окружения
TELEGRAM_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
GIGACHAT_API_KEY = os.getenv('GIGACHAT_API_KEY')
YANDEX_FOLDER_ID = os.getenv('YANDEX_CLOUD_FOLDER')
YANDEX_AUTH_TOKEN = os.getenv('YANDEX_CLOUD_API')

# Проверяем наличие токенов
if not TELEGRAM_TOKEN:
    raise ValueError("Не найден TELEGRAM_BOT_TOKEN в переменных окружения")

# Инициализируем бота
bot = telebot.TeleBot(TELEGRAM_TOKEN)

# Глобальные переменные для управления ботами
current_bot = None  # 'gigachat' или 'yandex'
giga_client = None
yandex_sdk = None
bot_running = False

def mask_secret(secret: str) -> str:
    """Маскирует секретные данные для логирования"""
    if not secret:
        return "<empty>"
    if len(secret) <= 6:
        return "*" * len(secret)
    return secret[:3] + "***" + secret[-3:]

def init_gigachat():
    """Инициализация клиента GigaChat"""
    global giga_client
    try:
        if not GIGACHAT_API_KEY:
            logger.error("Не найден ключ GIGACHAT_API_KEY в .env файле")
            return None
        
        logger.info(f"Инициализация GigaChat с ключом: {mask_secret(GIGACHAT_API_KEY)}")
        
        # Проверяем наличие сертификата Минцифры
        ca_bundle_file = "russian_trusted_root_ca.cer"
        if os.path.exists(ca_bundle_file):
            logger.info(f"Используем сертификат Минцифры: {ca_bundle_file}")
            giga_client = GigaChat(
                credentials=GIGACHAT_API_KEY,
                ca_bundle_file=ca_bundle_file
            )
        else:
            logger.info("Сертификат Минцифры не найден, используем стандартное подключение")
            giga_client = GigaChat(credentials=GIGACHAT_API_KEY)
        
        logger.info("✅ Клиент GigaChat инициализирован успешно")
        return giga_client
    except Exception as e:
        logger.error(f"Ошибка инициализации GigaChat: {e}")
        return None

def init_yandex():
    """Инициализация клиента YandexCloud"""
    global yandex_sdk
    try:
        if not YANDEX_FOLDER_ID or not YANDEX_AUTH_TOKEN:
            logger.error("Не найдены ключи YANDEX_CLOUD_FOLDER или YANDEX_CLOUD_API в .env файле")
            return None
        
        logger.info(f"Инициализация YandexCloud с folder_id: {YANDEX_FOLDER_ID}")
        
        # Используем глобальные SSL настройки без дополнительных манипуляций
        yandex_sdk = YCloudML(
            folder_id=YANDEX_FOLDER_ID,
            auth=YANDEX_AUTH_TOKEN,
        )
        logger.info("✅ Клиент YandexCloud инициализирован успешно")
        return yandex_sdk
            
    except Exception as e:
        logger.error(f"Ошибка инициализации YandexCloud: {e}")
        return None

def get_gigachat_response(message_text: str) -> str:
    """Получение ответа от GigaChat"""
    global giga_client
    
    try:
        if giga_client is None:
            giga_client = init_gigachat()
            if giga_client is None:
                return "Извините, не удалось подключиться к GigaChat. Попробуйте позже."
        
        # Формируем промпт для бота
        system_prompt = """Ты - умный и дружелюбный помощник в Telegram-боте. 
        Отвечай кратко, но информативно. Будь вежливым и полезным. 
        Если не знаешь ответа, честно скажи об этом."""
        
        full_prompt = f"{system_prompt}\n\nПользователь: {message_text}\n\nПомощник:"
        
        response = giga_client.chat(full_prompt)
        
        # Извлекаем текст ответа
        if hasattr(response, 'choices') and response.choices:
            return response.choices[0].message.content
        elif hasattr(response, 'content'):
            return response.content
        elif hasattr(response, 'message') and hasattr(response.message, 'content'):
            return response.message.content
        else:
            return str(response)
        
    except Exception as e:
        logger.error(f"Ошибка при получении ответа от GigaChat: {e}")
        giga_client = None
        return "Извините, произошла ошибка при обработке вашего запроса. Попробуйте еще раз."

def get_yandex_response(message_text: str) -> str:
    """Получение ответа от YandexGPT"""
    global yandex_sdk
    
    try:
        if yandex_sdk is None:
            yandex_sdk = init_yandex()
            if yandex_sdk is None:
                return "Извините, не удалось подключиться к YandexGPT. Попробуйте позже."
        
        # Формируем сообщения для Yandex GPT
        messages = [
            {
                "role": "system",
                "text": "Ты вежливый и профессиональный личный помощник, работающий в Telegram.",
            },
            {
                "role": "user",
                "text": message_text,
            },
        ]
        
        # Создаем модель и настраиваем параметры
        model = yandex_sdk.models.completions("yandexgpt")
        
        # Отправляем запрос
        operation = model.configure(temperature=0.7).run_deferred(messages)
        
        # Ждем завершения операции
        status = operation.get_status()
        while status.is_running:
            logger.info("⏳ Ожидание завершения операции Yandex GPT...")
            time.sleep(2)
            status = operation.get_status()
        
        # Получаем результат
        result = operation.get_result()
        
        # Извлекаем текст из результата
        if hasattr(result, 'alternatives') and result.alternatives:
            return result.alternatives[0].text
        elif hasattr(result, 'text'):
            return result.text
        else:
            return str(result)
        
    except Exception as e:
        logger.error(f"Ошибка при получении ответа от YandexGPT: {e}")
        yandex_sdk = None
        return "Извините, произошла ошибка при обработке вашего запроса. Попробуйте еще раз."

def create_main_keyboard():
    """Создает основную клавиатуру с кнопками переключения ботов"""
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    
    # Кнопки для переключения ботов
    gigachat_btn = types.KeyboardButton("🤖 GigaChat")
    yandex_btn = types.KeyboardButton("☁️ YandexCloud")
    
    # Кнопки помощи
    help_btn = types.KeyboardButton("ℹ️ Помощь")
    status_btn = types.KeyboardButton("📊 Статус")
    
    keyboard.add(gigachat_btn, yandex_btn)
    keyboard.add(help_btn, status_btn)
    
    return keyboard

def switch_bot(bot_type: str, chat_id: int):
    """Переключает активного бота"""
    global current_bot
    
    try:
        if bot_type == "gigachat":
            if init_gigachat():
                current_bot = "gigachat"
                bot.send_message(chat_id, "✅ Запущен бот GigaChat")
                logger.info("Переключен на GigaChat")
            else:
                bot.send_message(chat_id, "❌ Не удалось запустить GigaChat. Проверьте настройки.")
                
        elif bot_type == "yandex":
            if init_yandex():
                current_bot = "yandex"
                bot.send_message(chat_id, "✅ Запущен бот YandexCloud")
                logger.info("Переключен на YandexCloud")
            else:
                bot.send_message(chat_id, "❌ Не удалось запустить YandexCloud. Проверьте настройки.")
                
    except Exception as e:
        logger.error(f"Ошибка при переключении бота: {e}")
        bot.send_message(chat_id, "❌ Ошибка при переключении бота")

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    """Обработчик команд /start и /help"""
    welcome_text = (
        "👋 Привет! Я универсальный AI-помощник.\n\n"
        "🎯 **Выберите бота для работы:**\n"
        "• 🤖 **GigaChat** - для общих вопросов\n"
        "• ☁️ **YandexCloud** - для задач YandexGPT\n\n"
        "📋 **Доступные команды:**\n"
        "• ℹ️ Помощь - показать это сообщение\n"
        "• 📊 Статус - показать текущий бот\n\n"
        "💡 Просто выберите бота кнопкой и начните общение!"
    )
    
    bot.reply_to(message, welcome_text, reply_markup=create_main_keyboard())

@bot.message_handler(func=lambda message: message.text == "🤖 GigaChat")
def handle_gigachat_switch(message):
    """Обработчик переключения на GigaChat"""
    switch_bot("gigachat", message.chat.id)

@bot.message_handler(func=lambda message: message.text == "☁️ YandexCloud")
def handle_yandex_switch(message):
    """Обработчик переключения на YandexCloud"""
    switch_bot("yandex", message.chat.id)

@bot.message_handler(func=lambda message: message.text == "ℹ️ Помощь")
def send_help(message):
    """Отправляет справку"""
    help_text = (
        "📚 **Справка по использованию:**\n\n"
        "🤖 **GigaChat** - универсальный AI-помощник\n"
        "☁️ **YandexCloud** - специализированный помощник\n\n"
        "💬 Просто напишите сообщение, и выбранный бот ответит вам.\n"
        "🔄 Можете переключаться между ботами в любое время.\n\n"
        "📊 Используйте кнопку 'Статус' для проверки активного бота."
    )
    bot.reply_to(message, help_text)

@bot.message_handler(func=lambda message: message.text == "📊 Статус")
def send_status(message):
    """Отправляет статус текущего бота"""
    if current_bot == "gigachat":
        status_text = "🤖 **Текущий бот: GigaChat**\n\n✅ Бот активен и готов к работе"
    elif current_bot == "yandex":
        status_text = "☁️ **Текущий бот: YandexCloud**\n\n✅ Бот активен и готов к работе"
    else:
        status_text = "❓ **Бот не выбран**\n\nВыберите бота кнопкой для начала работы"
    
    bot.reply_to(message, status_text)

@bot.message_handler(content_types=['text'])
def handle_text_message(message):
    """Обработчик всех текстовых сообщений"""
    
    # Проверяем, выбран ли бот
    if not current_bot:
        bot.reply_to(message, 
            "❓ Сначала выберите бота кнопкой:\n"
            "• 🤖 GigaChat\n"
            "• ☁️ YandexCloud")
        return
    
    try:
        user_id = message.from_user.id
        user_name = message.from_user.first_name
        user_message = message.text
        
        logger.info(f"Получено сообщение от {user_name} (ID: {user_id}) через {current_bot}: {user_message}")
        
        # Отправляем индикатор набора текста
        bot.send_chat_action(message.chat.id, 'typing')
        
        # Получаем ответ от соответствующего бота
        if current_bot == "gigachat":
            ai_response = get_gigachat_response(user_message)
        elif current_bot == "yandex":
            ai_response = get_yandex_response(user_message)
        else:
            ai_response = "❌ Ошибка: неизвестный бот"
        
        # Отправляем ответ пользователю
        bot.reply_to(message, ai_response)
        
        logger.info(f"Ответ отправлен пользователю {user_name} (ID: {user_id}) через {current_bot}")
        
    except Exception as e:
        logger.error(f"Ошибка при обработке сообщения: {e}")
        bot.reply_to(message, "Извините, произошла ошибка. Попробуйте еще раз.")

@bot.message_handler(content_types=['photo', 'video', 'audio', 'document', 'sticker'])
def handle_non_text_message(message):
    """Обработчик нетекстовых сообщений"""
    response = (
        "Извините, я могу обрабатывать только текстовые сообщения. "
        "Пожалуйста, отправьте ваш вопрос текстом."
    )
    bot.reply_to(message, response)

def main():
    """Основная функция запуска бота"""
    logger.info("🚀 Запуск универсального переключателя Telegram ботов...")
    
    # Проверяем доступность токенов
    if GIGACHAT_API_KEY:
        logger.info(f"GigaChat API ключ: {mask_secret(GIGACHAT_API_KEY)}")
    else:
        logger.warning("GigaChat API ключ не найден")
    
    if YANDEX_FOLDER_ID and YANDEX_AUTH_TOKEN:
        logger.info(f"YandexCloud folder_id: {YANDEX_FOLDER_ID}")
    else:
        logger.warning("YandexCloud токены не найдены")
    
    try:
        logger.info("✅ Бот успешно запущен и готов к работе!")
        logger.info("Нажмите Ctrl+C для остановки")
        
        # Запускаем бота в режиме polling
        bot.polling(none_stop=True, interval=0)
        
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен пользователем")
    except Exception as e:
        logger.error(f"❌ Ошибка при запуске бота: {e}")

if __name__ == "__main__":
    main()
