#!/usr/bin/env python3
"""
Модуль анализа таблиц с использованием нейросетей
Поддерживает GigaChat и YandexGPT
"""

import os
import ssl
import logging
import time
import urllib3
from dotenv import load_dotenv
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

class AIAnalyzer:
    """Класс для анализа таблиц с использованием нейросетей"""
    
    def __init__(self):
        self.giga_client = None
        self.yandex_sdk = None
        self.current_ai = None  # 'gigachat' или 'yandex'
        
        # Получаем токены из переменных окружения
        self.gigachat_api_key = os.getenv('GIGACHAT_API_KEY')
        self.yandex_folder_id = os.getenv('YANDEX_CLOUD_FOLDER')
        self.yandex_auth_token = os.getenv('YANDEX_CLOUD_API')
        
        logger.info("Инициализация AI Analyzer")
    
    def mask_secret(self, secret: str) -> str:
        """Маскирует секретные данные для логирования"""
        if not secret:
            return "<empty>"
        if len(secret) <= 6:
            return "*" * len(secret)
        return secret[:3] + "***" + secret[-3:]
    
    def init_gigachat(self):
        """Инициализация клиента GigaChat"""
        try:
            if not self.gigachat_api_key:
                logger.error("Не найден ключ GIGACHAT_API_KEY в .env файле")
                return False
            
            logger.info(f"Инициализация GigaChat с ключом: {self.mask_secret(self.gigachat_api_key)}")
            
            # Проверяем наличие сертификата Минцифры
            ca_bundle_file = "russian_trusted_root_ca.cer"
            if os.path.exists(ca_bundle_file):
                logger.info(f"Используем сертификат Минцифры: {ca_bundle_file}")
                self.giga_client = GigaChat(
                    credentials=self.gigachat_api_key,
                    ca_bundle_file=ca_bundle_file
                )
            else:
                logger.info("Сертификат Минцифры не найден, используем стандартное подключение")
                self.giga_client = GigaChat(credentials=self.gigachat_api_key)
            
            logger.info("✅ Клиент GigaChat инициализирован успешно")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка инициализации GigaChat: {e}")
            return False
    
    def init_yandex(self):
        """Инициализация клиента YandexCloud"""
        try:
            if not self.yandex_folder_id or not self.yandex_auth_token:
                logger.error("Не найдены ключи YANDEX_CLOUD_FOLDER или YANDEX_CLOUD_API в .env файле")
                return False
            
            logger.info(f"Инициализация YandexCloud с folder_id: {self.yandex_folder_id}")
            
            # Используем глобальные SSL настройки без дополнительных манипуляций
            self.yandex_sdk = YCloudML(
                folder_id=self.yandex_folder_id,
                auth=self.yandex_auth_token,
            )
            logger.info("✅ Клиент YandexCloud инициализирован успешно")
            return True
                
        except Exception as e:
            logger.error(f"Ошибка инициализации YandexCloud: {e}")
            return False
    
    def switch_ai(self, ai_type):
        """Переключает на указанную нейросеть"""
        try:
            if ai_type == "gigachat":
                if self.init_gigachat():
                    self.current_ai = "gigachat"
                    logger.info("✅ Переключились на GigaChat")
                    return True
                else:
                    logger.error("❌ Не удалось инициализировать GigaChat")
                    return False
                    
            elif ai_type == "yandex":
                if self.init_yandex():
                    self.current_ai = "yandex"
                    logger.info("✅ Переключились на YandexGPT")
                    return True
                else:
                    logger.error("❌ Не удалось инициализировать YandexGPT")
                    return False
                    
            else:
                logger.error(f"❌ Неизвестная нейросеть: {ai_type}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Ошибка при переключении на {ai_type}: {e}")
            return False
    
    def get_gigachat_response(self, prompt):
        """Получение ответа от GigaChat"""
        try:
            if not self.giga_client:
                if not self.init_gigachat():
                    raise Exception("Не удалось инициализировать GigaChat")
            
            response = self.giga_client.chat(prompt)
            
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
            logger.error(f"❌ Ошибка при получении ответа от GigaChat: {e}")
            raise e
    
    def get_yandex_response(self, prompt):
        """Получение ответа от YandexGPT"""
        try:
            if not self.yandex_sdk:
                if not self.init_yandex():
                    raise Exception("Не удалось инициализировать YandexGPT")
            
            # Формируем сообщения для Yandex GPT
            messages = [
                {
                    "role": "system",
                    "text": "Ты - аналитическая система с большим опытом анализа данных. Отвечай на русском языке, будь конкретным и информативным.",
                },
                {
                    "role": "user",
                    "text": prompt,
                },
            ]
            
            # Создаем модель и настраиваем параметры
            model = self.yandex_sdk.models.completions("yandexgpt")
            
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
            logger.error(f"❌ Ошибка при получении ответа от YandexGPT: {e}")
            raise e
    
    def format_table_data(self, table_data, max_lines=50, max_line_length=100):
        """Форматирует данные таблицы для отправки в нейросеть"""
        if not table_data:
            return "Таблица пуста"
        
        formatted_lines = []
        
        # Добавляем заголовок с информацией о таблице
        total_rows = len(table_data)
        if total_rows > 0:
            sample_row = table_data[0]
            columns = list(sample_row.keys()) if isinstance(sample_row, dict) else []
            formatted_lines.append(f"📊 Таблица: {total_rows} строк, {len(columns)} столбцов")
            formatted_lines.append(f"📋 Столбцы: {', '.join(columns)}")
            formatted_lines.append("")
        
        # Ограничиваем количество строк для отображения
        display_rows = table_data[:max_lines]
        
        for i, row in enumerate(display_rows, 1):
            if isinstance(row, dict):
                row_parts = []
                for k, v in row.items():
                    if v is not None:
                        v_str = str(v)
                        if len(v_str) > 30:
                            v_str = v_str[:27] + "..."
                        row_parts.append(f"{k}: {v_str}")
                    else:
                        row_parts.append(f"{k}: null")
                row_str = " | ".join(row_parts)
            else:
                row_str = str(row)
            
            # Ограничиваем общую длину строки
            if len(row_str) > max_line_length:
                row_str = row_str[:max_line_length-3] + "..."
            
            formatted_lines.append(f"{i:3d}: {row_str}")
        
        # Добавляем информацию о том, сколько строк показано
        if total_rows > max_lines:
            formatted_lines.append(f"\n... и еще {total_rows - max_lines} строк")
        
        return "\n".join(formatted_lines)
    
    def analyze_table(self, table_data, ai_type=None):
        """Анализирует таблицу с помощью выбранной нейросети"""
        try:
            # Переключаем AI если указан
            if ai_type and ai_type != self.current_ai:
                if not self.switch_ai(ai_type):
                    return {
                        'success': False,
                        'error': f'Не удалось переключиться на {ai_type}'
                    }
            
            # Проверяем, что AI выбран
            if not self.current_ai:
                return {
                    'success': False,
                    'error': 'Нейросеть не выбрана. Выберите GigaChat или YandexGPT'
                }
            
            # Анализируем все данные без ограничений
            original_rows = len(table_data)
            logger.info(f"📊 Анализируем все {original_rows} строк данных")
            
            # Форматируем данные таблицы
            formatted_data = self.format_table_data(table_data)
            
            # Формируем системный промпт
            system_prompt = f"""Ты - аналитическая система с большим опытом. Твоя задача - анализировать табличные данные, делать выводы и находить аномалии или интересные тенденции.

Вот данные таблицы ({original_rows} строк):
{formatted_data}

Пожалуйста, проанализируй эти данные и предоставь:
1. Краткое описание структуры данных
2. Основные тенденции или паттерны
3. Возможные аномалии или необычные значения
4. Рекомендации по дальнейшему анализу

Отвечай на русском языке, будь конкретным и информативным."""
            
            logger.info(f"🔍 Начинаем анализ {original_rows} строк с помощью {self.current_ai}")
            
            # Получаем ответ от соответствующей нейросети
            if self.current_ai == "gigachat":
                ai_response = self.get_gigachat_response(system_prompt)
            elif self.current_ai == "yandex":
                ai_response = self.get_yandex_response(system_prompt)
            else:
                return {
                    'success': False,
                    'error': f'Неизвестная нейросеть: {self.current_ai}'
                }
            
            return {
                'success': True,
                'analysis': ai_response,
                'ai_type': self.current_ai,
                'rows_analyzed': original_rows,
                'total_rows': original_rows
            }
            
        except Exception as e:
            logger.error(f"❌ Ошибка при анализе таблицы: {e}")
            logger.error(f"📋 Тип ошибки: {type(e).__name__}")
            return {
                'success': False,
                'error': f'Ошибка при анализе: {str(e)}'
            }
    
    def get_status(self):
        """Возвращает статус текущей нейросети"""
        return {
            'current_ai': self.current_ai,
            'gigachat_available': bool(self.gigachat_api_key),
            'yandex_available': bool(self.yandex_folder_id and self.yandex_auth_token)
        }

# Создаем глобальный экземпляр анализатора
ai_analyzer = AIAnalyzer()



