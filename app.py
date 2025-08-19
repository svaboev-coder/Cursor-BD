from flask import Flask, render_template, request, jsonify, send_from_directory
import pandas as pd
import os
import json
from datetime import datetime
import numpy as np
from werkzeug.utils import secure_filename
from ai_analyzer import ai_analyzer
from pdf_generator import PDFReportGenerator

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Создаем папку для загрузок если её нет
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'xlsx', 'xls', 'csv'}

def allowed_file(filename):
    if '.' not in filename:
        return False
    try:
        return filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    except IndexError:
        return False

def safe_get_extension(filename, original_filename):
    """Безопасно определяет расширение файла"""
    if '.' in filename:
        return filename.rsplit('.', 1)[1].lower()
    else:
        # Если расширение не найдено, определяем по оригинальному имени файла
        if '.' in original_filename:
            return original_filename.rsplit('.', 1)[1].lower()
        else:
            return 'xlsx'  # По умолчанию для Excel файлов

def safe_read_excel(filepath):
    """Безопасно читает Excel файл с несколькими методами"""
    try:
        # Пробуем стандартный метод
        return pd.read_excel(filepath)
    except Exception as excel_error:
        # Пробуем с engine='openpyxl'
        try:
            return pd.read_excel(filepath, engine='openpyxl')
        except Exception as openpyxl_error:
            # Пробуем с engine='xlrd'
            try:
                return pd.read_excel(filepath, engine='xlrd')
            except Exception as xlrd_error:
                # Если все методы не работают, возвращаем детальную ошибку
                error_msg = f"Не удалось открыть Excel файл. Ошибки:\n"
                error_msg += f"- Стандартный метод: {str(excel_error)}\n"
                error_msg += f"- OpenPyXL: {str(openpyxl_error)}\n"
                error_msg += f"- XLRD: {str(xlrd_error)}"
                raise Exception(error_msg)

def diagnose_excel_file(filepath):
    """Диагностирует проблемы с Excel файлом"""
    import os
    
    # Проверяем существование файла
    if not os.path.exists(filepath):
        return f"Файл не найден: {filepath}"
    
    # Проверяем размер файла
    file_size = os.path.getsize(filepath)
    if file_size == 0:
        return "Файл пустой (размер 0 байт)"
    
    # Проверяем расширение
    if not filepath.lower().endswith(('.xlsx', '.xls')):
        return "Файл не является Excel файлом"
    
    # Пробуем разные методы чтения
    methods = [
        ("Стандартный метод", lambda: pd.read_excel(filepath)),
        ("OpenPyXL", lambda: pd.read_excel(filepath, engine='openpyxl')),
        ("XLRD", lambda: pd.read_excel(filepath, engine='xlrd'))
    ]
    
    results = []
    for method_name, method_func in methods:
        try:
            df = method_func()
            results.append(f"✅ {method_name}: успешно (размер: {df.shape})")
        except Exception as e:
            results.append(f"❌ {method_name}: {str(e)}")
    
    return "\n".join(results)

def detect_encoding(filepath):
    """Автоматически определяет кодировку файла"""
    import chardet
    
    # Читаем первые 10KB файла для определения кодировки
    with open(filepath, 'rb') as file:
        raw_data = file.read(10240)
        result = chardet.detect(raw_data)
        encoding = result['encoding']
        confidence = result['confidence']
        
        # Проверяем, что кодировка не ASCII (не может обработать символы > 127)
        if encoding and encoding.lower() in ['ascii', 'us-ascii']:
            # Если определили как ASCII, но есть символы > 127, пробуем другие кодировки
            if any(byte > 127 for byte in raw_data):
                encoding = None
                confidence = 0.0
        
        # Если уверенность низкая или кодировка не подходит, пробуем популярные кодировки
        if confidence < 0.7 or not encoding:
            # Популярные кодировки для русских файлов
            encodings_to_try = ['utf-8', 'cp1251', 'windows-1251', 'iso-8859-1', 'latin1']
            
            for enc in encodings_to_try:
                try:
                    with open(filepath, 'r', encoding=enc) as test_file:
                        test_file.read(1024)  # Пробуем прочитать
                    return enc
                except UnicodeDecodeError:
                    continue
            
            # Если ничего не работает, возвращаем utf-8
            return 'utf-8'
        
        return encoding

def safe_read_csv(filepath):
    """Безопасно читает CSV файл с автоматическим определением кодировки и разделителя"""
    import pandas as pd
    
    # Популярные кодировки для русских файлов
    encodings_to_try = ['utf-8', 'cp1251', 'windows-1251', 'iso-8859-1', 'latin1']
    # Запятая - самый распространенный разделитель
    separators_to_try = [',', ';', '\t', '|']
    
    # Сначала пробуем автоматическое определение
    try:
        print(f"Пытаемся прочитать файл: {filepath}")
        encoding = detect_encoding(filepath)
        print(f"Определена кодировка: {encoding}")
        
        separator = detect_csv_separator(filepath)
        print(f"Определен разделитель: '{separator}'")
        
        # Пробуем прочитать с определенными параметрами
        df = pd.read_csv(filepath, sep=separator, encoding=encoding)
        print(f"✅ Файл успешно прочитан: {df.shape}")
        return df
        
    except Exception as e:
        print(f"❌ Ошибка при чтении с автоматическими параметрами: {e}")
        
        # Если не получилось, пробуем разные комбинации
        for encoding in encodings_to_try:
            for separator in separators_to_try:
                try:
                    df = pd.read_csv(filepath, sep=separator, encoding=encoding)
                    print(f"✅ Файл прочитан с кодировкой {encoding} и разделителем '{separator}': {df.shape}")
                    return df
                except Exception as inner_e:
                    continue
        
        # Если ничего не работает, пробуем без указания параметров
        try:
            df = pd.read_csv(filepath)
            print(f"✅ Файл прочитан с параметрами по умолчанию: {df.shape}")
            return df
        except Exception as final_e:
            raise Exception(f"Не удалось прочитать CSV файл. Последняя ошибка: {final_e}")

def detect_csv_separator(filepath):
    """Автоматически определяет разделитель CSV файла"""
    import csv
    
    # Популярные разделители
    separators = [',', ';', '\t', '|']
    
    with open(filepath, 'r', encoding='utf-8') as file:
        # Читаем первые несколько строк для анализа
        sample = file.read(4096)
        file.seek(0)
        
        # Пробуем разные разделители
        for sep in separators:
            try:
                reader = csv.reader(file, delimiter=sep)
                # Проверяем, что можем прочитать хотя бы одну строку
                first_row = next(reader)
                if len(first_row) > 1:  # Если есть несколько столбцов
                    return sep
                file.seek(0)
            except:
                file.seek(0)
                continue
    
    # Если не удалось определить, возвращаем запятую по умолчанию
    return ','

def detect_data_types(df):
    """Определяет типы данных для каждого столбца"""
    data_types = {}
    
    for column in df.columns:
        # Проверяем на числовые данные
        if pd.api.types.is_numeric_dtype(df[column]):
            data_types[column] = 'numeric'
        # Проверяем на даты
        elif pd.api.types.is_datetime64_any_dtype(df[column]):
            data_types[column] = 'datetime'
        else:
            data_types[column] = 'categorical'
    
    return data_types

def generate_analytics(df):
    """Генерирует базовую аналитику для данных"""
    analytics = {
        'total_rows': int(len(df)),
        'total_columns': int(len(df.columns)),
        'columns_info': {}
    }
    
    for column in df.columns:
        col_info = {
            'name': column,
            'unique_count': int(df[column].nunique()),
            'null_count': int(df[column].isnull().sum()),
            'data_type': str(df[column].dtype)
        }
        
        # Добавляем статистику для числовых столбцов
        if pd.api.types.is_numeric_dtype(df[column]):
            # Исключаем NaN и бесконечные значения для корректных вычислений
            numeric_data = df[column].dropna().replace([np.inf, -np.inf], np.nan).dropna()
            if len(numeric_data) > 0:
                col_info.update({
                    'sum': float(numeric_data.sum()),
                    'mean': float(numeric_data.mean()),
                    'min': float(numeric_data.min()),
                    'max': float(numeric_data.max())
                })
            else:
                col_info.update({
                    'sum': 0.0,
                    'mean': 0.0,
                    'min': 0.0,
                    'max': 0.0
                })
        
        analytics['columns_info'][column] = col_info
    
    return analytics

def generate_charts(df, data_types):
    """Генерирует данные для диаграмм"""
    charts = []
    
    # Ищем числовые столбцы для bar chart
    numeric_columns = [col for col, dtype in data_types.items() if dtype == 'numeric']
    categorical_columns = [col for col, dtype in data_types.items() if dtype == 'categorical']
    
    # Bar chart: числовой столбец vs категориальный
    if len(numeric_columns) > 0 and len(categorical_columns) > 0:
        numeric_col = numeric_columns[0]
        categorical_col = categorical_columns[0]
        
        # Группируем данные, исключая NaN
        grouped_data = df.groupby(categorical_col)[numeric_col].sum().dropna().head(10)
        
        # Проверяем, что есть данные для диаграммы
        if len(grouped_data) > 0:
            charts.append({
            'type': 'bar',
            'title': f'Сумма {numeric_col} по {categorical_col}',
            'data': {
                'labels': [str(x) for x in grouped_data.index.tolist()],
                'datasets': [{
                    'label': numeric_col,
                    'data': [float(x) if not pd.isna(x) else 0.0 for x in grouped_data.values.tolist()],
                    'backgroundColor': 'rgba(54, 162, 235, 0.8)',
                    'borderColor': 'rgba(54, 162, 235, 1)',
                    'borderWidth': 1
                }]
            }
        })
    
    # Line chart: если есть даты и числовые значения
    datetime_columns = [col for col, dtype in data_types.items() if dtype == 'datetime']
    if len(datetime_columns) > 0 and len(numeric_columns) > 0:
        date_col = datetime_columns[0]
        numeric_col = numeric_columns[0]
        
        # Группируем по дате
        df_copy = df.copy()
        df_copy[date_col] = pd.to_datetime(df_copy[date_col])
        df_copy = df_copy.sort_values(date_col)
        
        # Берем последние 20 точек для читаемости, исключая NaN
        line_data = df_copy.dropna(subset=[date_col, numeric_col]).tail(20)
        
        # Проверяем, что есть данные для диаграммы
        if len(line_data) > 0:
            charts.append({
            'type': 'line',
            'title': f'{numeric_col} по времени ({date_col})',
            'data': {
                'labels': line_data[date_col].dt.strftime('%Y-%m-%d').tolist(),
                'datasets': [{
                    'label': numeric_col,
                    'data': [float(x) if not pd.isna(x) else 0.0 for x in line_data[numeric_col].tolist()],
                    'borderColor': 'rgba(75, 192, 192, 1)',
                    'backgroundColor': 'rgba(75, 192, 192, 0.2)',
                    'tension': 0.1
                }]
            }
        })
    
    return charts

def generate_custom_chart_data(df, chart_type, numeric_column=None, categorical_column=None, datetime_column=None):
    """Генерирует данные для пользовательской диаграммы"""
    print(f"🔧 generate_custom_chart_data: тип={chart_type}, числовой={numeric_column}, категориальный={categorical_column}, дата={datetime_column}")
    print(f"📊 Размер данных: {df.shape}")
    print(f"📊 Доступные столбцы: {list(df.columns)}")
    
    if chart_type == 'bar' and numeric_column and categorical_column and numeric_column in df.columns and categorical_column in df.columns:
        # Столбчатая диаграмма
        grouped_data = df.groupby(categorical_column)[numeric_column].sum().dropna().head(10)
        
        return {
            'type': 'bar',
            'title': f'Сумма {numeric_column} по {categorical_column}',
            'data': {
                'labels': [str(x) for x in grouped_data.index.tolist()],
                'datasets': [{
                    'label': numeric_column,
                    'data': [float(x) if not pd.isna(x) else 0.0 for x in grouped_data.values.tolist()],
                    'backgroundColor': 'rgba(54, 162, 235, 0.8)',
                    'borderColor': 'rgba(54, 162, 235, 1)',
                    'borderWidth': 1
                }]
            }
        }
    
    elif chart_type == 'line' and numeric_column and datetime_column and numeric_column in df.columns and datetime_column in df.columns:
        # Линейная диаграмма
        df_copy = df.copy()
        df_copy[datetime_column] = pd.to_datetime(df_copy[datetime_column])
        df_copy = df_copy.sort_values(datetime_column)
        line_data = df_copy.dropna(subset=[datetime_column, numeric_column]).tail(20)
        
        return {
            'type': 'line',
            'title': f'{numeric_column} по времени ({datetime_column})',
            'data': {
                'labels': line_data[datetime_column].dt.strftime('%Y-%m-%d').tolist(),
                'datasets': [{
                    'label': numeric_column,
                    'data': [float(x) if not pd.isna(x) else 0.0 for x in line_data[numeric_column].tolist()],
                    'borderColor': 'rgba(75, 192, 192, 1)',
                    'backgroundColor': 'rgba(75, 192, 192, 0.2)',
                    'tension': 0.1
                }]
            }
        }
    
    elif chart_type == 'pie' and categorical_column and categorical_column in df.columns:
        # Круговая диаграмма
        value_counts = df[categorical_column].value_counts().head(10)
        
        return {
            'type': 'pie',
            'title': f'Распределение по {categorical_column}',
            'data': {
                'labels': [str(x) for x in value_counts.index.tolist()],
                'datasets': [{
                    'label': categorical_column,
                    'data': [int(x) for x in value_counts.values.tolist()],
                    'backgroundColor': [
                        'rgba(255, 99, 132, 0.8)',
                        'rgba(54, 162, 235, 0.8)',
                        'rgba(255, 205, 86, 0.8)',
                        'rgba(75, 192, 192, 0.8)',
                        'rgba(153, 102, 255, 0.8)',
                        'rgba(255, 159, 64, 0.8)',
                        'rgba(199, 199, 199, 0.8)',
                        'rgba(83, 102, 255, 0.8)',
                        'rgba(255, 99, 132, 0.8)',
                        'rgba(54, 162, 235, 0.8)'
                    ]
                }]
            }
        }
    
    else:
        raise ValueError('Неподдерживаемый тип диаграммы или отсутствуют необходимые столбцы')

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не выбран'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            # Определяем тип файла и читаем соответствующим образом
            # Безопасно определяем расширение файла
            file_extension = safe_get_extension(filename, file.filename)
            
            if file_extension == 'csv':
                # Для CSV файлов определяем разделитель и читаем
                separator = detect_csv_separator(filepath)
                df = pd.read_csv(filepath, sep=separator, encoding='utf-8')
            else:
                # Для Excel файлов
                df = safe_read_excel(filepath)
            
            # Определяем типы данных
            data_types = detect_data_types(df)
            
            # Генерируем аналитику
            analytics = generate_analytics(df)
            
            # Генерируем диаграммы
            charts = generate_charts(df, data_types)
            
            # Возвращаем первые 100 строк, заменяя NaN на None
            first_100 = df.head(100).replace({np.nan: None}).to_dict('records')
            
            # Очищаем временный файл
            os.remove(filepath)
            
            return jsonify({
                'success': True,
                'data': first_100,
                'columns': df.columns.tolist(),
                'analytics': analytics,
                'charts': charts,
                'total_rows': len(df)
            })
            
        except Exception as e:
            if os.path.exists(filepath):
                os.remove(filepath)
            return jsonify({'error': f'Ошибка при чтении файла: {str(e)}'}), 500
    
    return jsonify({'error': 'Неподдерживаемый формат файла'}), 400

@app.route('/get_chart_options', methods=['POST'])
def get_chart_options():
    """Возвращает доступные опции для построения диаграмм"""
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не выбран'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            # Определяем тип файла и читаем соответствующим образом
            file_extension = filename.rsplit('.', 1)[1].lower()
            
            if file_extension == 'csv':
                separator = detect_csv_separator(filepath)
                df = pd.read_csv(filepath, sep=separator, encoding='utf-8')
            else:
                df = safe_read_excel(filepath)
            
            # Определяем типы данных
            data_types = detect_data_types(df)
            
            # Формируем опции для диаграмм
            numeric_columns = [col for col, dtype in data_types.items() if dtype == 'numeric']
            categorical_columns = [col for col, dtype in data_types.items() if dtype == 'categorical']
            datetime_columns = [col for col, dtype in data_types.items() if dtype == 'datetime']
            
            chart_options = {
                'numeric_columns': numeric_columns,
                'categorical_columns': categorical_columns,
                'datetime_columns': datetime_columns,
                'available_charts': []
            }
            
            # Bar chart опции
            if len(numeric_columns) > 0 and len(categorical_columns) > 0:
                chart_options['available_charts'].append({
                    'type': 'bar',
                    'name': 'Столбчатая диаграмма',
                    'description': 'Сумма числового значения по категориям'
                })
            
            # Line chart опции
            if len(datetime_columns) > 0 and len(numeric_columns) > 0:
                chart_options['available_charts'].append({
                    'type': 'line',
                    'name': 'Линейная диаграмма',
                    'description': 'Числовое значение по времени'
                })
            
            # Pie chart опции
            if categorical_columns:
                chart_options['available_charts'].append({
                    'type': 'pie',
                    'name': 'Круговая диаграмма',
                    'description': 'Распределение по категориям'
                })
            
            # Очищаем временный файл
            os.remove(filepath)
            
            return jsonify({
                'success': True,
                'chart_options': chart_options
            })
            
        except Exception as e:
            if os.path.exists(filepath):
                os.remove(filepath)
            return jsonify({'error': f'Ошибка при анализе файла: {str(e)}'}), 500
    
    return jsonify({'error': 'Неподдерживаемый формат файла'}), 400

@app.route('/generate_custom_chart', methods=['POST'])
def generate_custom_chart():
    """Генерирует диаграмму с выбранными параметрами"""
    print("📊 Получен запрос на создание пользовательской диаграммы")
    
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не выбран'}), 400
    
    data = request.form.to_dict()
    chart_type = data.get('chart_type')
    numeric_column = data.get('numeric_column')
    categorical_column = data.get('categorical_column')
    datetime_column = data.get('datetime_column')
    
    print(f"📊 Параметры диаграммы: тип={chart_type}, числовой={numeric_column}, категориальный={categorical_column}, дата={datetime_column}")
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            # Определяем тип файла и читаем соответствующим образом
            file_extension = safe_get_extension(filename, file.filename)
            
            if file_extension == 'csv':
                separator = detect_csv_separator(filepath)
                df = pd.read_csv(filepath, sep=separator, encoding='utf-8')
            else:
                df = safe_read_excel(filepath)
            
            chart_data = generate_custom_chart_data(df, chart_type, numeric_column, categorical_column, datetime_column)
            
            print(f"✅ Пользовательская диаграмма создана: {chart_data.get('title', 'Без названия')}")
            print(f"📊 Тип диаграммы: {chart_data.get('type', 'неизвестен')}")
            print(f"📊 Данные диаграммы: {list(chart_data.get('data', {}).keys())}")
            
            # Очищаем временный файл
            os.remove(filepath)
            
            return jsonify({
                'success': True,
                'chart_data': chart_data
            })
            
        except Exception as e:
            if os.path.exists(filepath):
                os.remove(filepath)
            return jsonify({'error': f'Ошибка при генерации диаграммы: {str(e)}'}), 500
    
    return jsonify({'error': 'Неподдерживаемый формат файла'}), 400

@app.route('/diagnose_excel', methods=['POST'])
def diagnose_excel():
    """Диагностирует проблемы с Excel файлом"""
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не выбран'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        return jsonify({'error': 'Файл не является Excel файлом'}), 400
    
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    
    try:
        diagnosis = diagnose_excel_file(filepath)
        
        # Очищаем временный файл
        os.remove(filepath)
        
        return jsonify({
            'success': True,
            'diagnosis': diagnosis
        })
        
    except Exception as e:
        if os.path.exists(filepath):
            os.remove(filepath)
        return jsonify({'error': f'Ошибка при диагностике: {str(e)}'}), 500

@app.route('/load_more', methods=['POST'])
def load_more():
    """Загружает дополнительные строки данных"""
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не выбран'}), 400
    
    # Получаем данные из FormData
    data_str = request.form.get('data', '{}')
    try:
        data = json.loads(data_str)
    except json.JSONDecodeError:
        data = {}
    
    offset = data.get('offset', 0)
    limit = data.get('limit', 100)
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            # Определяем тип файла и читаем соответствующим образом
            file_extension = safe_get_extension(filename, file.filename)
            
            if file_extension == 'csv':
                separator = detect_csv_separator(filepath)
                df = pd.read_csv(filepath, sep=separator, encoding='utf-8')
            else:
                df = safe_read_excel(filepath)
            
            # Получаем дополнительные строки
            additional_data = df.iloc[offset:offset + limit].replace({np.nan: None}).to_dict('records')
            
            # Очищаем временный файл
            os.remove(filepath)
            
            return jsonify({
                'success': True,
                'data': additional_data,
                'has_more': offset + limit < len(df),
                'total_rows': len(df)
            })
            
        except Exception as e:
            if os.path.exists(filepath):
                os.remove(filepath)
            return jsonify({'error': f'Ошибка при загрузке данных: {str(e)}'}), 500
    
    return jsonify({'error': 'Неподдерживаемый формат файла'}), 400

@app.route('/recalculate_analytics', methods=['POST'])
def recalculate_analytics():
    """Пересчитывает аналитику для всех загруженных данных"""
    if 'file' not in request.files:
        return jsonify({'error': 'Файл не выбран'}), 400
    
    # Получаем данные из FormData
    data_str = request.form.get('data', '{}')
    try:
        data = json.loads(data_str)
    except json.JSONDecodeError:
        data = {}
    
    loaded_rows = data.get('loaded_rows', 100)
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Файл не выбран'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        try:
            # Определяем тип файла и читаем соответствующим образом
            file_extension = safe_get_extension(filename, file.filename)
            
            if file_extension == 'csv':
                separator = detect_csv_separator(filepath)
                df = pd.read_csv(filepath, sep=separator, encoding='utf-8')
            else:
                df = safe_read_excel(filepath)
            
            # Берем только загруженные строки для анализа
            df_subset = df.head(loaded_rows)
            
            # Определяем типы данных
            data_types = detect_data_types(df_subset)
            
            # Генерируем аналитику
            analytics = generate_analytics(df_subset)
            
            # Генерируем диаграммы
            charts = generate_charts(df_subset, data_types)
            
            # Очищаем временный файл
            os.remove(filepath)
            
            return jsonify({
                'success': True,
                'analytics': analytics,
                'charts': charts
            })
            
        except Exception as e:
            if os.path.exists(filepath):
                os.remove(filepath)
            return jsonify({'error': f'Ошибка при пересчете аналитики: {str(e)}'}), 500
    
    return jsonify({'error': 'Неподдерживаемый формат файла'}), 400

@app.route('/generate_pdf_report', methods=['POST'])
def generate_pdf_report():
    """Генерирует PDF отчет с аналитикой, диаграммами и анализом от нейросети"""
    try:
        print("📊 Получен запрос на создание PDF отчета")
        data = request.get_json()
        print(f"📄 Данные запроса: filename={data.get('filename', 'N/A')}, analytics_keys={list(data.get('analytics', {}).keys())}")
        
        filename = data.get('filename', 'Неизвестный файл')
        analytics = data.get('analytics', {})
        charts = data.get('charts', [])
        ai_analysis = data.get('ai_analysis', None)
        
        print(f"📊 Получены диаграммы: {len(charts)} штук")
        for i, chart in enumerate(charts):
            print(f"📊 Диаграмма {i+1}: {chart.get('title', 'Без названия')} (тип: {chart.get('type', 'неизвестен')})")
            if 'id' in chart:
                print(f"   ID: {chart['id']}")
            if 'data' in chart:
                print(f"   Данные: {list(chart['data'].keys())}")
        
        if not analytics:
            return jsonify({'error': 'Данные аналитики не предоставлены'}), 400
        
        # Создаем генератор отчетов
        pdf_generator = PDFReportGenerator()
        
        # Генерируем PDF отчет
        report_path = pdf_generator.generate_pdf_report(
            filename=filename,
            analytics=analytics,
            charts=charts,
            ai_analysis=ai_analysis
        )
        
        # Возвращаем путь к файлу отчета
        print(f"✅ PDF отчет создан: {report_path}")
        return jsonify({
            'success': True,
            'report_path': report_path,
            'message': 'PDF отчет успешно создан'
        })
        
    except Exception as e:
        print(f"❌ Ошибка при создании PDF отчета: {e}")
        return jsonify({'error': f'Ошибка при создании PDF отчета: {str(e)}'}), 500

@app.route('/ai/switch', methods=['POST'])
def switch_ai():
    """Переключает на указанную нейросеть"""
    try:
        data = request.get_json()
        ai_type = data.get('ai_type')
        
        if not ai_type:
            return jsonify({'error': 'Тип нейросети не указан'}), 400
        
        # Переключаем AI
        success = ai_analyzer.switch_ai(ai_type)
        
        if success:
            return jsonify({'success': True, 'message': f'Переключились на {ai_type}'})
        else:
            return jsonify({'error': f'Не удалось переключиться на {ai_type}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Ошибка при переключении AI: {str(e)}'}), 500

@app.route('/ai/status')
def get_ai_status():
    """Возвращает статус текущей нейросети"""
    try:
        status = ai_analyzer.get_status()
        return jsonify({'success': True, 'status': status})
    except Exception as e:
        return jsonify({'error': f'Ошибка при получении статуса: {str(e)}'}), 500

@app.route('/ai/analyze', methods=['POST'])
def analyze_table_with_ai():
    """Анализирует таблицу с помощью нейросети"""
    try:
        data = request.get_json()
        table_data = data.get('table_data', [])
        ai_type = data.get('ai_type')  # Опционально, если не указан, используется текущий
        
        if not table_data:
            return jsonify({'error': 'Данные таблицы не предоставлены'}), 400
        
        # Анализируем таблицу
        result = ai_analyzer.analyze_table(table_data, ai_type)
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': f'Ошибка при анализе: {str(e)}'}), 500

@app.route('/ai/analyze_file', methods=['POST'])
def analyze_file_with_ai():
    """Анализирует загруженный файл с помощью нейросети"""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'Файл не выбран'}), 400
        
        file = request.files['file']
        ai_type = request.form.get('ai_type')  # Опционально
        
        if file.filename == '':
            return jsonify({'error': 'Файл не выбран'}), 400
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            try:
                # Определяем тип файла и читаем соответствующим образом
                file_extension = safe_get_extension(filename, file.filename)
                
                if file_extension == 'csv':
                    df = safe_read_csv(filepath)
                else:
                    df = safe_read_excel(filepath)
                
                # Берем все данные для анализа
                table_data = df.replace({np.nan: None}).to_dict('records')
                
                # Анализируем с помощью нейросети
                result = ai_analyzer.analyze_table(table_data, ai_type)
                
                # Очищаем временный файл
                os.remove(filepath)
                
                return jsonify(result)
                
            except Exception as e:
                if os.path.exists(filepath):
                    os.remove(filepath)
                return jsonify({'error': f'Ошибка при обработке файла: {str(e)}'}), 500
        
        return jsonify({'error': 'Неподдерживаемый формат файла'}), 400
        
    except Exception as e:
        return jsonify({'error': f'Ошибка при анализе файла: {str(e)}'}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
