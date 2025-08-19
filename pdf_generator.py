import os
import json
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')  # Используем неинтерактивный бэкенд
import io
import base64

class PDFReportGenerator:
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self.setup_fonts()
        self.setup_custom_styles()
    
    def setup_fonts(self):
        """Настройка шрифтов с поддержкой кириллицы"""
        try:
            # Пытаемся зарегистрировать шрифт DejaVu Sans (если доступен)
            font_path = self.find_font_file()
            if font_path:
                pdfmetrics.registerFont(TTFont('DejaVuSans', font_path))
                self.default_font = 'DejaVuSans'
                print(f"✅ Используется шрифт: {font_path}")
            else:
                # Используем встроенный шрифт с поддержкой кириллицы
                self.default_font = 'Helvetica'
                print("⚠️ Используется стандартный шрифт Helvetica")
        except Exception as e:
            print(f"⚠️ Ошибка при настройке шрифтов: {e}")
            self.default_font = 'Helvetica'
    
    def find_font_file(self):
        """Ищет файл шрифта с поддержкой кириллицы"""
        # Список возможных путей к шрифтам
        font_paths = [
            # Windows
            "C:/Windows/Fonts/dejavusans.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/tahoma.ttf",
            # Linux
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/TTF/DejaVuSans.ttf",
            # macOS
            "/System/Library/Fonts/Arial.ttf",
            "/Library/Fonts/Arial.ttf"
        ]
        
        for path in font_paths:
            if os.path.exists(path):
                return path
        
        return None
    
    def setup_custom_styles(self):
        """Настройка пользовательских стилей"""
        # Стиль для заголовка
        self.styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=18,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor=colors.darkblue,
            fontName=self.default_font
        ))
        
        # Стиль для подзаголовков
        self.styles.add(ParagraphStyle(
            name='CustomHeading',
            parent=self.styles['Heading2'],
            fontSize=14,
            spaceAfter=12,
            spaceBefore=20,
            textColor=colors.darkblue,
            fontName=self.default_font
        ))
        
        # Стиль для обычного текста
        self.styles.add(ParagraphStyle(
            name='CustomBody',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=6,
            alignment=TA_LEFT,
            fontName=self.default_font
        ))
        
        # Стиль для AI анализа
        self.styles.add(ParagraphStyle(
            name='AIAnalysis',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=8,
            alignment=TA_LEFT,
            fontName=self.default_font,
            leftIndent=20,
            rightIndent=20,
            backColor=colors.lightgrey
        ))
    
    def generate_pdf_report(self, filename, analytics, charts, ai_analysis=None, output_path="reports"):
        """Генерирует PDF отчет"""
        
        # Создаем папку для отчетов если её нет
        if not os.path.exists(output_path):
            os.makedirs(output_path)
        
        # Формируем имя файла отчета
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_filename = f"report_{filename}_{timestamp}.pdf"
        report_path = os.path.join(output_path, report_filename)
        
        # Создаем документ
        doc = SimpleDocTemplate(report_path, pagesize=A4)
        story = []
        
        # Заголовок отчета
        title = f"Аналитический отчет: {filename}"
        story.append(Paragraph(title, self.styles['CustomTitle']))
        story.append(Spacer(1, 20))
        
        # Информация о файле
        story.append(Paragraph("Информация о файле", self.styles['CustomHeading']))
        file_info = f"Название файла: {filename}<br/>"
        file_info += f"Дата создания отчета: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}<br/>"
        file_info += f"Общее количество строк: {analytics.get('total_rows', 'N/A')}<br/>"
        file_info += f"Общее количество столбцов: {analytics.get('total_columns', 'N/A')}"
        story.append(Paragraph(file_info, self.styles['CustomBody']))
        story.append(Spacer(1, 20))
        
        # Аналитика по столбцам
        if 'columns_info' in analytics:
            story.append(Paragraph("Аналитика по столбцам", self.styles['CustomHeading']))
            
            for column_name, column_info in analytics['columns_info'].items():
                col_text = f"<b>{column_name}</b><br/>"
                col_text += f"Тип данных: {column_info.get('data_type', 'N/A')}<br/>"
                col_text += f"Уникальных значений: {column_info.get('unique_count', 'N/A')}<br/>"
                col_text += f"Пустых значений: {column_info.get('null_count', 'N/A')}<br/>"
                
                # Добавляем статистику для числовых столбцов
                if 'sum' in column_info:
                    col_text += f"Сумма: {column_info.get('sum', 'N/A'):,.2f}<br/>"
                    col_text += f"Среднее: {column_info.get('mean', 'N/A'):,.2f}<br/>"
                    col_text += f"Минимум: {column_info.get('min', 'N/A'):,.2f}<br/>"
                    col_text += f"Максимум: {column_info.get('max', 'N/A'):,.2f}<br/>"
                
                story.append(Paragraph(col_text, self.styles['CustomBody']))
                story.append(Spacer(1, 10))
        
        # Диаграммы
        if charts:
            print(f"📊 Обрабатываем {len(charts)} диаграмм")
            story.append(Paragraph("Диаграммы", self.styles['CustomHeading']))
            
            for i, chart in enumerate(charts):
                print(f"📊 Диаграмма {i+1}: {chart.get('type', 'unknown')} - {chart.get('title', 'Без названия')}")
                if 'data' in chart and 'type' in chart:
                    chart_title = chart.get('title', f'Диаграмма {i+1}')
                    story.append(Paragraph(f"<b>{chart_title}</b>", self.styles['CustomBody']))
                    
                    # Создаем диаграмму
                    chart_image = self.create_chart_image(chart)
                    if chart_image:
                        print(f"✅ Диаграмма {i+1} создана успешно")
                        story.append(chart_image)
                        story.append(Spacer(1, 10))
                    else:
                        print(f"❌ Ошибка создания диаграммы {i+1}")
                        # Добавляем текст об ошибке
                        error_text = f"<i>Ошибка при создании изображения диаграммы</i>"
                        story.append(Paragraph(error_text, self.styles['CustomBody']))
                        story.append(Spacer(1, 10))
                else:
                    print(f"❌ Диаграмма {i+1} не содержит необходимых данных")
        else:
            print("📊 Диаграммы не найдены")
        
        # Анализ от нейросети
        if ai_analysis:
            story.append(Paragraph("Анализ от нейросети", self.styles['CustomHeading']))
            
            if isinstance(ai_analysis, dict):
                # Если это словарь с результатом анализа
                analysis_text = ai_analysis.get('analysis', '')
                if analysis_text:
                    # Разбиваем длинный текст на абзацы
                    paragraphs = analysis_text.split('\n\n')
                    for para in paragraphs:
                        if para.strip():
                            story.append(Paragraph(para.strip(), self.styles['AIAnalysis']))
                            story.append(Spacer(1, 6))
            else:
                # Если это просто текст
                paragraphs = str(ai_analysis).split('\n\n')
                for para in paragraphs:
                    if para.strip():
                        story.append(Paragraph(para.strip(), self.styles['AIAnalysis']))
                        story.append(Spacer(1, 6))
        
        # Строим PDF
        doc.build(story)
        
        return report_path
    
    def create_chart_image(self, chart_data):
        """Создает изображение диаграммы из данных"""
        print(f"🔧 create_chart_image: создаем изображение для диаграммы '{chart_data.get('title', 'Без названия')}'")
        print(f"📊 Тип диаграммы: {chart_data.get('type', 'неизвестен')}")
        print(f"📊 Данные диаграммы: {list(chart_data.get('data', {}).keys())}")
        
        try:
            # Настройка matplotlib для поддержки кириллицы
            plt.rcParams['font.family'] = ['DejaVu Sans', 'Arial', 'sans-serif']
            plt.rcParams['font.size'] = 10
            
            plt.figure(figsize=(8, 6))
            
            chart_type = chart_data.get('type', 'bar')
            data = chart_data.get('data', {})
            
            print(f"📊 Обрабатываем диаграмму типа: {chart_type}")
            print(f"📊 Структура данных: {data}")
            
            if chart_type == 'bar':
                labels = data.get('labels', [])
                values = data.get('values', [])
                
                # Если данные в формате Chart.js, извлекаем их
                if not values and 'datasets' in data and len(data['datasets']) > 0:
                    values = data['datasets'][0].get('data', [])
                    print(f"📊 Извлечены значения из Chart.js формата: {len(values)} значений")
                
                print(f"📊 Labels: {labels}")
                print(f"📊 Values: {values}")
                
                if labels and values:
                    plt.bar(labels, values)
                    plt.title(chart_data.get('title', 'Столбчатая диаграмма'))
                    plt.xlabel(chart_data.get('x_label', ''))
                    plt.ylabel(chart_data.get('y_label', ''))
                    plt.xticks(rotation=45)
                    plt.tight_layout()
                    print("✅ Столбчатая диаграмма создана")
                else:
                    print("❌ Недостаточно данных для столбчатой диаграммы")
                    return None
            
            elif chart_type == 'pie':
                labels = data.get('labels', [])
                values = data.get('values', [])
                
                # Если данные в формате Chart.js, извлекаем их
                if not values and 'datasets' in data and len(data['datasets']) > 0:
                    values = data['datasets'][0].get('data', [])
                    print(f"📊 Извлечены значения из Chart.js формата: {len(values)} значений")
                
                print(f"📊 Labels: {labels}")
                print(f"📊 Values: {values}")
                
                if labels and values:
                    plt.pie(values, labels=labels, autopct='%1.1f%%')
                    plt.title(chart_data.get('title', 'Круговая диаграмма'))
                    plt.axis('equal')
                    print("✅ Круговая диаграмма создана")
                else:
                    print("❌ Недостаточно данных для круговой диаграммы")
                    return None
            
            elif chart_type == 'line':
                x_values = data.get('x_values', [])
                y_values = data.get('y_values', [])
                
                # Если данные в формате Chart.js, извлекаем их
                if not x_values and 'labels' in data:
                    x_values = data.get('labels', [])
                if not y_values and 'datasets' in data and len(data['datasets']) > 0:
                    y_values = data['datasets'][0].get('data', [])
                    print(f"📊 Извлечены значения из Chart.js формата: {len(y_values)} значений")
                
                print(f"📊 X values: {x_values}")
                print(f"📊 Y values: {y_values}")
                
                if x_values and y_values:
                    plt.plot(x_values, y_values, marker='o')
                    plt.title(chart_data.get('title', 'Линейная диаграмма'))
                    plt.xlabel(chart_data.get('x_label', ''))
                    plt.ylabel(chart_data.get('y_label', ''))
                    plt.xticks(rotation=45)
                    plt.tight_layout()
                    print("✅ Линейная диаграмма создана")
                else:
                    print("❌ Недостаточно данных для линейной диаграммы")
                    return None
            
            # Сохраняем диаграмму во временный буфер
            img_buffer = io.BytesIO()
            plt.savefig(img_buffer, format='png', dpi=150, bbox_inches='tight')
            img_buffer.seek(0)
            
            # Создаем объект Image для ReportLab
            img = Image(img_buffer)
            img.drawHeight = 4 * inch
            img.drawWidth = 6 * inch
            
            plt.close()  # Закрываем фигуру для освобождения памяти
            
            print("✅ Изображение диаграммы успешно создано")
            return img
            
        except Exception as e:
            print(f"❌ Ошибка при создании диаграммы: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def create_simple_chart(self, chart_type, data, title):
        """Создает простую диаграмму для отчета"""
        try:
            plt.figure(figsize=(8, 6))
            
            if chart_type == 'bar':
                plt.bar(range(len(data)), data)
                plt.title(title)
                plt.xticks(range(len(data)), [f'Столбец {i+1}' for i in range(len(data))], rotation=45)
            
            elif chart_type == 'pie':
                plt.pie(data, labels=[f'Столбец {i+1}' for i in range(len(data))], autopct='%1.1f%%')
                plt.title(title)
                plt.axis('equal')
            
            # Сохраняем диаграмму
            img_buffer = io.BytesIO()
            plt.savefig(img_buffer, format='png', dpi=150, bbox_inches='tight')
            img_buffer.seek(0)
            
            img = Image(img_buffer)
            img.drawHeight = 4 * inch
            img.drawWidth = 6 * inch
            
            plt.close()
            
            return img
            
        except Exception as e:
            print(f"Ошибка при создании простой диаграммы: {e}")
            return None



