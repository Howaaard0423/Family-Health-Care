#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
家庭病历档案 - 全病程归档平台（最终完整版，支持DICOM序列）
包含备注功能、多文件OCR、批量导入、自定义背景、DICOM序列管理
"""

import config
import sys
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from theme_manager import ThemeManager
from batch_import_dialog import BatchImportDialog
from ocr_processor import OCRProcessor
from dicom_handler import get_series_info, copy_series_folder
from series_preview_widget import SeriesDetailWidget
from statistics_dialog import StatisticsDialog
from archive_manager import ArchiveManager
from timeline_widget import TimeLineWidget
from file_info_utils import is_image_file
from backup_manager import BackupWorker, RestoreWorker
from password_dialog import PasswordDialog
from file_type_classifier import get_doc_type_by_ext
from config import resource_path
from visit_detail_widget import VisitDetailWidget
from file_detail_widget import FileDetailWidget
from hotkey_manager import HotkeyManager
from hotkey_dialog import HotkeyDialog
from blood_pressure_widget import BloodPressureWidget
from blood_glucose_widget import BloodGlucoseWidget

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QStackedWidget,
    QDialog, QFormLayout, QLineEdit, QDateEdit, QComboBox, QFileDialog,
    QMessageBox, QListWidget, QListWidgetItem, QFrame, QSplitter,
    QScrollArea, QCheckBox, QTextEdit, QProgressBar,
    QGroupBox, QInputDialog, QMenu, QTreeView, QProgressDialog, QDialogButtonBox
)
from PySide6.QtCore import (
    Qt, QDate, Signal, QEvent, QThread, QSettings, QTimer, QPropertyAnimation, 
    QEasingCurve, QSize, QSortFilterProxyModel, QRegularExpression, QSharedMemory
)
from PySide6.QtGui import (
    QFont, QAction, QFontDatabase, QIcon, QMovie, QStandardItemModel, QStandardItem
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket

CUSTOM_FONT_FAMILY = None

# ==================== 自定义代理模型，支持树形结构的过滤 ====================
class TreeFilterProxyModel(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)

    def filterAcceptsRow(self, source_row, source_parent):
        # 先检查当前节点是否匹配
        source_model = self.sourceModel()
        index = source_model.index(source_row, 0, source_parent)
        if not index.isValid():
            return False
        
        # 获取当前节点的数据（文本）
        item = source_model.itemFromIndex(index)
        text = item.text()
        if self.filterRegularExpression().match(text).hasMatch():
            return True
        
        # 如果当前节点不匹配，递归检查子节点
        for i in range(source_model.rowCount(index)):
            if self.filterAcceptsRow(i, index):
                return True
        return False


# ==================== 自定义开屏动画窗口，播放 GIF ====================
class SplashScreen(QWidget):
    def __init__(self, gif_path, width=400, height=300):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        #self.setStyleSheet("background: transparent;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.movie = QMovie(gif_path)
        self.movie.setScaledSize(QSize(width, height))
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setMovie(self.movie)
        layout.addWidget(self.label)
        
        self.movie.start()
        self.resize(width, height)
        
        # 居中显示
        screen_geo = QApplication.primaryScreen().geometry()
        x = (screen_geo.width() - width) // 2
        y = (screen_geo.height() - height) // 2
        self.move(x, y)
        
        # 淡出动画
        self.opacity_anim = QPropertyAnimation(self, b"windowOpacity")
        self.opacity_anim.setDuration(800)
        self.opacity_anim.setEndValue(0)
        self.opacity_anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.opacity_anim.finished.connect(self.close)

    def finish(self):
        """开始淡出动画，关闭 Splash"""
        if self.opacity_anim.state() == QPropertyAnimation.Running:
            return
        self.opacity_anim.start()


# ==================== 数据库管理 ====================
class Database:
    def __init__(self, db_path=None):
        self.db_path = db_path if db_path else config.DB_FILENAME
        self.init_db()
        self.migrate_db()

    def init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            )''')
            c.execute('''CREATE TABLE IF NOT EXISTS visits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                report_date TEXT NOT NULL,
                diagnosis TEXT NOT NULL,
                hospital TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            )''')
            c.execute('''CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                visit_id INTEGER NOT NULL,
                doc_type TEXT NOT NULL,
                image_path TEXT NOT NULL,
                sort_order INTEGER DEFAULT 0,
                remark TEXT DEFAULT '',
                FOREIGN KEY(visit_id) REFERENCES visits(id) ON DELETE CASCADE
            )''')
            c.execute('''CREATE TABLE IF NOT EXISTS dicom_series (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                visit_id INTEGER NOT NULL,
                series_uid TEXT,
                series_description TEXT,
                folder_path TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                remark TEXT DEFAULT '',
                sort_order INTEGER DEFAULT 0,
                created_at TEXT,
                FOREIGN KEY(visit_id) REFERENCES visits(id) ON DELETE CASCADE
            )''')
            c.execute('''CREATE TABLE IF NOT EXISTS blood_pressure (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                systolic INTEGER NOT NULL,
                diastolic INTEGER NOT NULL,
                heart_rate INTEGER,
                measure_datetime TEXT NOT NULL,   -- ISO格式 YYYY-MM-DD HH:MM:SS
                created_at TEXT,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            )''')
            c.execute('''CREATE TABLE IF NOT EXISTS blood_glucose (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                glucose_value REAL NOT NULL,       -- 血糖值 (mmol/L)
                measure_datetime TEXT NOT NULL,    -- ISO格式 YYYY-MM-DD HH:MM:SS
                meal_status TEXT,                  -- 空腹、餐后2小时、随机等
                remark TEXT,
                created_at TEXT,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            )''')
            c.execute("CREATE INDEX IF NOT EXISTS idx_visits_patient ON visits(patient_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_docs_visit ON documents(visit_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_blood_pressure_datetime ON blood_pressure(measure_datetime)")     # 血压记录按时间查询较多，建立索引加速
            c.execute("CREATE INDEX IF NOT EXISTS idx_blood_glucose_datetime ON blood_glucose(measure_datetime)")   # 血糖记录按时间查询较多，建立索引加速
            conn.commit()

    def migrate_db(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            # 添加 sort_order 列（如果不存在）
            try:
                c.execute("ALTER TABLE documents ADD COLUMN sort_order INTEGER DEFAULT 0")
                c.execute('''UPDATE documents SET sort_order = (
                    SELECT COUNT(*) FROM documents d2 
                    WHERE d2.visit_id = documents.visit_id 
                    AND d2.doc_type < documents.doc_type
                )''')
                conn.commit()
            except sqlite3.OperationalError:
                pass
            # 添加 remark 列（如果不存在）
            try:
                c.execute("ALTER TABLE documents ADD COLUMN remark TEXT DEFAULT ''")
                conn.commit()
            except sqlite3.OperationalError:
                pass
            # 创建 dicom_series 表（如果不存在，已在 init_db 中创建）
            # 但为了已存在的数据库，这里再次尝试创建
            try:
                c.execute('''CREATE TABLE IF NOT EXISTS dicom_series (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    visit_id INTEGER NOT NULL,
                    series_uid TEXT,
                    series_description TEXT,
                    folder_path TEXT NOT NULL,
                    doc_type TEXT NOT NULL,
                    remark TEXT DEFAULT '',
                    sort_order INTEGER DEFAULT 0,
                    created_at TEXT,
                    FOREIGN KEY(visit_id) REFERENCES visits(id) ON DELETE CASCADE
                )''')
                conn.commit()
            except sqlite3.OperationalError:
                pass
            try:
                c.execute('''CREATE TABLE IF NOT EXISTS blood_pressure (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id INTEGER NOT NULL,
                    systolic INTEGER NOT NULL,
                    diastolic INTEGER NOT NULL,
                    heart_rate INTEGER,
                    measure_datetime TEXT NOT NULL,
                    created_at TEXT,
                    FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
                )''')
                conn.commit()
            except sqlite3.OperationalError:
                pass
            try:
                c.execute('''CREATE TABLE IF NOT EXISTS blood_glucose (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id INTEGER NOT NULL,
                    glucose_value REAL NOT NULL,
                    measure_datetime TEXT NOT NULL,
                    meal_status TEXT,
                    remark TEXT,
                    created_at TEXT,
                    FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
                )''')
                conn.commit()
            except sqlite3.OperationalError:
                pass
            # 新增复合索引 (patient_id, report_date) 加速按患者时间排序
            try:
                c.execute("CREATE INDEX IF NOT EXISTS idx_visits_patient_date ON visits(patient_id, report_date)")
            except sqlite3.OperationalError:
                pass
            # 其他可能需要索引的字段
            try:
                c.execute("CREATE INDEX IF NOT EXISTS idx_documents_visit_sort ON documents(visit_id, sort_order)")
            except sqlite3.OperationalError:
                pass
            try:
                c.execute("CREATE INDEX IF NOT EXISTS idx_dicom_series_visit_sort ON dicom_series(visit_id, sort_order)")
            except sqlite3.OperationalError:
                pass
            conn.commit()

    def add_blood_glucose(self, patient_id, glucose_value, measure_datetime, meal_status=None, remark=""):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''INSERT INTO blood_glucose
                        (patient_id, glucose_value, measure_datetime, meal_status, remark, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)''',
                    (patient_id, glucose_value, measure_datetime, meal_status, remark, datetime.now().isoformat()))
            return c.lastrowid

    def get_blood_glucose_by_patient(self, patient_id, start_date=None, end_date=None):
        query = "SELECT id, glucose_value, measure_datetime, meal_status, remark FROM blood_glucose WHERE patient_id = ?"
        params = [patient_id]
        if start_date:
            query += " AND measure_datetime >= ?"
            params.append(start_date)
        if end_date:
            query += " AND measure_datetime <= ?"
            params.append(end_date)
        query += " ORDER BY measure_datetime ASC"
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute(query, params)
            return c.fetchall()  # (id, glucose_value, measure_datetime, meal_status, remark)

    def delete_blood_glucose(self, record_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("DELETE FROM blood_glucose WHERE id = ?", (record_id,))
            conn.commit()

    def update_blood_glucose(self, record_id, glucose_value, measure_datetime, meal_status=None, remark=""):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''UPDATE blood_glucose
                        SET glucose_value=?, measure_datetime=?, meal_status=?, remark=?
                        WHERE id=?''',
                    (glucose_value, measure_datetime, meal_status, remark, record_id))
            conn.commit()

    def add_blood_pressure(self, patient_id, systolic, diastolic, heart_rate, measure_datetime):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''INSERT INTO blood_pressure
                        (patient_id, systolic, diastolic, heart_rate, measure_datetime, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)''',
                    (patient_id, systolic, diastolic, heart_rate, measure_datetime, datetime.now().isoformat()))
            return c.lastrowid

    def get_blood_pressure_by_patient(self, patient_id, start_date=None, end_date=None):
        query = "SELECT id, systolic, diastolic, heart_rate, measure_datetime FROM blood_pressure WHERE patient_id = ?"
        params = [patient_id]
        if start_date:
            query += " AND measure_datetime >= ?"
            params.append(start_date)
        if end_date:
            query += " AND measure_datetime <= ?"
            params.append(end_date)
        query += " ORDER BY measure_datetime ASC"
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute(query, params)
            return c.fetchall()  # (id, systolic, diastolic, heart_rate, measure_datetime)

    def delete_blood_pressure(self, record_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("DELETE FROM blood_pressure WHERE id = ?", (record_id,))
            conn.commit()

    def update_blood_pressure(self, record_id, systolic, diastolic, heart_rate, measure_datetime):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''UPDATE blood_pressure
                        SET systolic=?, diastolic=?, heart_rate=?, measure_datetime=?
                        WHERE id=?''',
                    (systolic, diastolic, heart_rate, measure_datetime, record_id))
            conn.commit()

    def add_series(self, visit_id, series_uid, series_desc, folder_path, doc_type, remark=""):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT MAX(sort_order) FROM dicom_series WHERE visit_id = ?", (visit_id,))
            max_order = c.fetchone()[0]
            new_order = (max_order + 1) if max_order is not None else 0
            c.execute('''INSERT INTO dicom_series 
                         (visit_id, series_uid, series_description, folder_path, doc_type, remark, sort_order, created_at)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                      (visit_id, series_uid, series_desc, folder_path, doc_type, remark, new_order, datetime.now().isoformat()))
            return c.lastrowid

    def get_series_by_visit(self, visit_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''SELECT id, series_uid, series_description, folder_path, doc_type, remark, sort_order
                         FROM dicom_series
                         WHERE visit_id = ?
                         ORDER BY sort_order ASC''', (visit_id,))
            return c.fetchall()  # (id, series_uid, series_desc, folder_path, doc_type, remark, sort_order)

    def delete_series(self, series_id, folder_path):
        if os.path.exists(folder_path):
            shutil.rmtree(folder_path, ignore_errors=True)
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("DELETE FROM dicom_series WHERE id = ?", (series_id,))
            conn.commit()

    def update_series(self, series_id, doc_type=None, remark=None):
        updates = []
        params = []
        if doc_type is not None:
            updates.append("doc_type = ?")
            params.append(doc_type)
        if remark is not None:
            updates.append("remark = ?")
            params.append(remark)
        if updates:
            params.append(series_id)
            with sqlite3.connect(self.db_path) as conn:
                c = conn.cursor()
                c.execute(f"UPDATE dicom_series SET {', '.join(updates)} WHERE id = ?", params)
                conn.commit()

    def get_all_patients(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT id, name FROM patients ORDER BY name")
            return c.fetchall()

    def get_all_visits(self, patient_id=None):
        """返回所有就诊记录，可筛选患者"""
        query = "SELECT id, patient_id, report_date, diagnosis, hospital FROM visits"
        params = []
        if patient_id is not None:
            query += " WHERE patient_id = ?"
            params.append(patient_id)
        query += " ORDER BY report_date ASC"
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute(query, params)
            return c.fetchall()

    def get_all_documents(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT id, doc_type, image_path FROM documents")
            return c.fetchall()

    def get_all_series(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT id, doc_type, folder_path FROM dicom_series")
            return c.fetchall()

    def get_all_series_folders(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT folder_path FROM dicom_series")
            return [row[0] for row in c.fetchall() if row[0]]

    def add_or_get_patient(self, name):
        try:
            with sqlite3.connect(self.db_path) as conn:
                c = conn.cursor()
                c.execute("INSERT INTO patients (name) VALUES (?)", (name,))
                return c.lastrowid
        except sqlite3.IntegrityError:
            with sqlite3.connect(self.db_path) as conn:
                c = conn.cursor()
                c.execute("SELECT id FROM patients WHERE name = ?", (name,))
                return c.fetchone()[0]

    def get_patient_name(self, patient_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT name FROM patients WHERE id = ?", (patient_id,))
            row = c.fetchone()
            return row[0] if row else "未知患者"

    def get_patient_name_by_visit(self, visit_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("""SELECT p.name FROM visits v
                         JOIN patients p ON v.patient_id = p.id
                         WHERE v.id = ?""", (visit_id,))
            row = c.fetchone()
            return row[0] if row else "未知患者"

    def delete_patient(self, patient_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
            conn.commit()

    def get_visits_by_patient(self, patient_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''SELECT id, report_date, diagnosis, hospital
                         FROM visits WHERE patient_id = ?
                         ORDER BY report_date ASC''', (patient_id,))
            return c.fetchall()

    def add_visit(self, patient_id, report_date, diagnosis, hospital):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''INSERT INTO visits (patient_id, report_date, diagnosis, hospital)
                         VALUES (?, ?, ?, ?)''',
                      (patient_id, report_date, diagnosis, hospital))
            return c.lastrowid

    def update_visit(self, visit_id, patient_id, report_date, diagnosis, hospital):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''UPDATE visits SET patient_id=?, report_date=?, diagnosis=?, hospital=?
                         WHERE id=?''', (patient_id, report_date, diagnosis, hospital, visit_id))
            conn.commit()

    def get_visit_by_id(self, visit_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''SELECT v.id, v.report_date, v.diagnosis, v.hospital, p.name, p.id
                         FROM visits v JOIN patients p ON v.patient_id = p.id
                         WHERE v.id = ?''', (visit_id,))
            row = c.fetchone()
            if row:
                return {
                    'id': row[0], 'report_date': row[1], 'diagnosis': row[2],
                    'hospital': row[3], 'patient_name': row[4], 'patient_id': row[5]
                }
            return None

    def get_visit_id_by_document(self, doc_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT visit_id FROM documents WHERE id = ?", (doc_id,))
            row = c.fetchone()
            return row[0] if row else None

    def delete_visit(self, visit_id):
        # 1. 获取就诊下的所有系列物理文件夹并删除
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT folder_path FROM dicom_series WHERE visit_id = ?", (visit_id,))
            series_folders = [row[0] for row in c.fetchall()]
        for folder in series_folders:
            if os.path.exists(folder):
                try:
                    # 尝试移除只读属性
                    for root, dirs, files in os.walk(folder):
                        for name in files:
                            file_path = os.path.join(root, name)
                            os.chmod(file_path, 0o777)
                    shutil.rmtree(folder)
                except Exception as e:
                    print(f"删除序列文件夹失败 {folder}: {e}")

        # 2. 删除文档对应的图片文件
        docs = self.get_documents_by_visit(visit_id)
        for doc_id, _, img_path, _, _ in docs:
            if os.path.exists(img_path):
                try:
                    os.chmod(img_path, 0o777)
                    os.remove(img_path)
                except Exception as e:
                    print(f"删除文件失败 {img_path}: {e}")

        # 3. 删除就诊对应的物理文件夹（患者名/就诊ID）
        visit = self.get_visit_by_id(visit_id)
        if visit:
            patient_name = visit['patient_name']
            folder_path = Path(config.UPLOADS_DIR) / patient_name / str(visit_id)
            if folder_path.exists():
                try:
                    # 先移除文件夹内所有文件的只读属性
                    for root, dirs, files in os.walk(folder_path):
                        for name in files:
                            file_path = os.path.join(root, name)
                            os.chmod(file_path, 0o777)
                    shutil.rmtree(folder_path)
                except Exception as e:
                    print(f"删除就诊文件夹失败 {folder_path}: {e}")
                    # 可选：弹出警告框提醒用户手动删除
                    # QMessageBox.warning(None, "删除警告", f"无法删除文件夹 {folder_path}，请手动清理。\n错误：{e}")

        # 4. 最后删除数据库中的就诊记录（级联删除文档和序列记录）
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("DELETE FROM visits WHERE id = ?", (visit_id,))
            conn.commit()

    def get_documents_by_visit(self, visit_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute('''SELECT id, doc_type, image_path, sort_order, remark FROM documents
                         WHERE visit_id = ? 
                         ORDER BY sort_order ASC, doc_type ASC''', (visit_id,))
            return c.fetchall()  # (id, doc_type, image_path, sort_order, remark)

    def get_document_by_id(self, doc_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT doc_type, image_path, remark FROM documents WHERE id = ?", (doc_id,))
            row = c.fetchone()
            return row if row else None

    def add_document(self, visit_id, doc_type, image_path, remark=""):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT MAX(sort_order) FROM documents WHERE visit_id = ?", (visit_id,))
            max_order = c.fetchone()[0]
            new_order = (max_order + 1) if max_order is not None else 0
            c.execute('''INSERT INTO documents (visit_id, doc_type, image_path, sort_order, remark)
                         VALUES (?, ?, ?, ?, ?)''',
                      (visit_id, doc_type, image_path, new_order, remark))
            return c.lastrowid

    def update_document_type(self, doc_id, new_type):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("UPDATE documents SET doc_type = ? WHERE id = ?", (new_type, doc_id))
            conn.commit()

    def update_document_image(self, doc_id, new_image_path):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("UPDATE documents SET image_path = ? WHERE id = ?", (new_image_path, doc_id))
            conn.commit()

    def get_document_remark(self, doc_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT remark FROM documents WHERE id = ?", (doc_id,))
            row = c.fetchone()
            return row[0] if row else ""

    def update_document_remark(self, doc_id, remark):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("UPDATE documents SET remark = ? WHERE id = ?", (remark, doc_id))
            conn.commit()

    def delete_document(self, doc_id, image_path):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            conn.commit()
        if os.path.exists(image_path):
            try:
                os.remove(image_path)
            except:
                pass

    def update_document_sort_order(self, visit_id, ordered_doc_ids):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            for idx, doc_id in enumerate(ordered_doc_ids):
                c.execute("UPDATE documents SET sort_order = ? WHERE id = ?", (idx, doc_id))
            conn.commit()

    def get_all_hospitals(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT DISTINCT hospital FROM visits ORDER BY hospital")
            return [row[0] for row in c.fetchall()]

    def get_all_diagnosis(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT DISTINCT diagnosis FROM visits ORDER BY diagnosis")
            return [row[0] for row in c.fetchall()]

    def get_diagnosis_counts_by_patient(self, patient_id=None):
        """返回诊断名称->次数字典，可筛选患者"""
        query = """
            SELECT diagnosis, COUNT(*) as cnt
            FROM visits
            WHERE 1=1
        """
        params = []
        if patient_id is not None:
            query += " AND patient_id = ?"
            params.append(patient_id)
        query += " GROUP BY diagnosis ORDER BY cnt DESC LIMIT 20"
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute(query, params)
            rows = c.fetchall()
            return {row[0]: row[1] for row in rows}

    def get_monthly_visit_counts_by_patient(self, patient_id=None):
        query = """
            SELECT strftime('%Y-%m', report_date) as month, COUNT(*) as cnt
            FROM visits
            WHERE report_date IS NOT NULL AND report_date != ''
        """
        params = []
        if patient_id is not None:
            query += " AND patient_id = ?"
            params.append(patient_id)
        query += " GROUP BY month ORDER BY month ASC"
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute(query, params)
            rows = c.fetchall()
            if not rows:
                return [], []
            months = [row[0] for row in rows]
            counts = [row[1] for row in rows]
            return months, counts

    def get_document_type_counts_by_patient(self, patient_id=None):
        """返回资料类型（包括普通文档和DICOM序列的类型）及其总数量。可选患者筛选"""
        # 先收集需要筛选的 visit_id 列表（如果患者筛选）
        if patient_id is not None:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM visits WHERE patient_id = ?", (patient_id,))
                visit_ids = [str(row[0]) for row in cursor.fetchall()]
                if not visit_ids:
                    return {}
                # 构建 IN 子句
                placeholders = ','.join('?' for _ in visit_ids)
                doc_query = f"""
                    SELECT doc_type, COUNT(*) as cnt
                    FROM documents
                    WHERE visit_id IN ({placeholders})
                    GROUP BY doc_type
                """
                series_query = f"""
                    SELECT doc_type, COUNT(*) as cnt
                    FROM dicom_series
                    WHERE visit_id IN ({placeholders})
                    GROUP BY doc_type
                """
                cursor.execute(doc_query, visit_ids)
                doc_counts = {row[0]: row[1] for row in cursor.fetchall()}
                cursor.execute(series_query, visit_ids)
                series_counts = {row[0]: row[1] for row in cursor.fetchall()}
        else:
            # 全部患者
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT doc_type, COUNT(*) FROM documents GROUP BY doc_type")
                doc_counts = {row[0]: row[1] for row in cursor.fetchall()}
                cursor.execute("SELECT doc_type, COUNT(*) FROM dicom_series GROUP BY doc_type")
                series_counts = {row[0]: row[1] for row in cursor.fetchall()}

        total = {}
        for k, v in doc_counts.items():
            total[k] = total.get(k, 0) + v
        for k, v in series_counts.items():
            total[k] = total.get(k, 0) + v
        # 按数量降序排序，取前10，其余归为“其他”
        sorted_items = sorted(total.items(), key=lambda x: x[1], reverse=True)
        if len(sorted_items) > 10:
            top10 = dict(sorted_items[:10])
            other_sum = sum(v for _, v in sorted_items[10:])
            if other_sum > 0:
                top10["其他"] = other_sum
            return top10
        return dict(sorted_items)

    def get_visit_patient_folder(self, visit_id):
        """获取就诊对应的 uploads 文件夹路径"""
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT p.name FROM visits v JOIN patients p ON v.patient_id = p.id WHERE v.id = ?", (visit_id,))
            row = c.fetchone()
            if row:
                return Path(config.UPLOADS_DIR) / row[0] / str(visit_id)
        return None

    def get_patient_list(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT id, name FROM patients ORDER BY name")
            return c.fetchall()


# ==================== 新建档案 OCR识别进程显示 ====================
class OCRWorker(QThread):
    progress = Signal(int, int, str)   # current, total, status_info
    finished = Signal(str)             # success message
    error = Signal(str)                # error message

    def __init__(self, db, visit_id, file_paths, default_type, target_dir):
        super().__init__()
        self.db = db
        self.visit_id = visit_id
        self.file_paths = file_paths
        self.default_type = default_type
        self.target_dir = target_dir
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        success_count = 0
        total = len(self.file_paths)
        for idx, file_path in enumerate(self.file_paths):
            if self._is_cancelled:
                break
            try:
                doc_type = OCRProcessor.recognize_type(file_path)
                if not doc_type:
                    doc_type = self.default_type
                # 复制文件
                orig_path = Path(file_path)
                new_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}_{orig_path.name}"
                target_path = self.target_dir / new_filename
                shutil.copy2(orig_path, target_path)
                # 保存数据库
                self.db.add_document(self.visit_id, doc_type, str(target_path), "")
                success_count += 1
                status = f"已处理: {os.path.basename(file_path)} → {doc_type}"
            except Exception as e:
                status = f"处理失败: {os.path.basename(file_path)} - {str(e)}"
            self.progress.emit(idx + 1, total, status)
        if self._is_cancelled:
            self.error.emit("用户取消")
        else:
            self.finished.emit(f"成功，已添加 {success_count} 个文件")

class OCRProgressDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("正在处理文件")
        self.setMinimumWidth(400)
        self.setModal(True)
        layout = QVBoxLayout(self)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("准备开始...")
        layout.addWidget(self.status_label)

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self.reject)
        layout.addWidget(self.cancel_btn)

        self.worker = None

    def start_processing(self, worker):
        self.worker = worker
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def update_progress(self, current, total, status):
        percent = int(current / total * 100)
        self.progress_bar.setValue(percent)
        self.status_label.setText(status)

    def on_finished(self, message):
        self.status_label.setText(message)
        self.cancel_btn.setText("关闭")
        self.cancel_btn.clicked.disconnect()
        self.cancel_btn.clicked.connect(self.accept)

    def on_error(self, message):
        QMessageBox.critical(self, "错误", message)
        self.reject()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait()
        event.accept()


# ==================== 新建档案对话框 ====================
class NewArchiveDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.selected_image_paths = []   # 普通图片
        self.selected_doc_paths = []    # 其他文件（非图片）
        self.selected_series_path = None # DICOM序列文件夹
        self.setWindowTitle("新建档案")
        self.setMinimumWidth(650)
        self.setup_ui()
        self.resize(650, 550)   # 可根据需要调整高度

    def setup_ui(self):
        # 创建一个滚动区域作为主容器
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        # 创建一个容器 widget 来放置表单布局
        container = QWidget()
        layout = QFormLayout(container)

        # 姓名
        name_layout = QHBoxLayout()
        self.name_combo = QComboBox()
        self.name_combo.setEditable(True)
        patients = self.db.get_patient_list()
        self.name_combo.addItems([name for _, name in patients])
        name_layout.addWidget(self.name_combo)
        layout.addRow("姓名 *:", name_layout)

        # 报告时间
        self.report_date_edit = QDateEdit()
        self.report_date_edit.setCalendarPopup(True)
        self.report_date_edit.setDate(QDate.currentDate())
        self.report_date_edit.setDisplayFormat("yyyy-MM-dd")
        layout.addRow("报告时间 *:", self.report_date_edit)

        # 诊断疾病
        self.diagnosis_edit = QLineEdit()
        layout.addRow("诊断疾病 *:", self.diagnosis_edit)

        # 就诊医院
        self.hospital_combo = QComboBox()
        self.hospital_combo.setEditable(True)
        self.hospital_combo.addItems(self.db.get_all_hospitals())
        layout.addRow("就诊医院:", self.hospital_combo)

        # 默认类型（当OCR/后缀识别失败时使用）
        self.doc_type_combo = QComboBox()
        preset_types = config.DOC_TYPE_OPTIONS
        self.doc_type_combo.addItems(preset_types)
        self.doc_type_combo.setEditable(True)
        layout.addRow("默认类型(未识别时):", self.doc_type_combo)

        # ========= 仅文字记录区域 =========
        self.text_record_group = QGroupBox("文字记录（与其他类型不兼容）")
        text_layout = QVBoxLayout(self.text_record_group)
        self.text_record_cb = QCheckBox("将本次就诊记录为纯文本（不包含文件）")
        self.text_record_cb.toggled.connect(self.on_text_record_toggled)
        text_layout.addWidget(self.text_record_cb)
        self.text_record_edit = QTextEdit()
        self.text_record_edit.setPlaceholderText("请输入就诊记录、诊断详情、医嘱等...")
        self.text_record_edit.setMaximumHeight(150)
        self.text_record_edit.setEnabled(False)
        text_layout.addWidget(self.text_record_edit)
        layout.addRow(self.text_record_group)

        # ========= 图片区域（支持OCR） =========
        img_group = QGroupBox("图片文件（支持OCR识别）")
        img_layout = QVBoxLayout(img_group)
        self.img_files_list = QListWidget()
        self.img_files_list.setMinimumHeight(100)
        img_layout.addWidget(QLabel("已选图片:"))
        img_layout.addWidget(self.img_files_list)
        img_layout.setStretchFactor(self.img_files_list, 1)
        img_btn_layout = QHBoxLayout()
        self.select_images_btn = QPushButton("上传图片（可多选）")
        self.select_images_btn.clicked.connect(self.select_images)
        self.clear_images_btn = QPushButton("清空图片列表")
        self.clear_images_btn.clicked.connect(self.clear_images)
        img_btn_layout.addWidget(self.select_images_btn)
        img_btn_layout.addWidget(self.clear_images_btn)
        img_layout.addLayout(img_btn_layout)
        layout.addRow(img_group)

        # ========= 其他文件区域（按后缀分类） =========
        doc_group = QGroupBox("其他文件（按后缀自动分类）")
        doc_layout = QVBoxLayout(doc_group)
        self.doc_files_list = QListWidget()
        self.doc_files_list.setMinimumHeight(100)
        doc_layout.addWidget(QLabel("已选文件:"))
        doc_layout.addWidget(self.doc_files_list)
        doc_layout.setStretchFactor(self.doc_files_list, 1)
        doc_btn_layout = QHBoxLayout()
        self.select_docs_btn = QPushButton("上传文件（可多选）")
        self.select_docs_btn.clicked.connect(self.select_documents)
        self.clear_docs_btn = QPushButton("清空文件列表")
        self.clear_docs_btn.clicked.connect(self.clear_documents)
        doc_btn_layout.addWidget(self.select_docs_btn)
        doc_btn_layout.addWidget(self.clear_docs_btn)
        doc_layout.addLayout(doc_btn_layout)
        layout.addRow(doc_group)

        # ========= DICOM序列区域 =========
        series_group = QGroupBox("DICOM序列")
        series_layout = QVBoxLayout(series_group)
        self.series_path_label = QLabel("未选择序列文件夹")
        self.series_path_label.setWordWrap(True)
        series_layout.addWidget(self.series_path_label)
        series_btn_layout = QHBoxLayout()
        self.select_series_btn = QPushButton("选择DICOM序列文件夹")
        self.select_series_btn.clicked.connect(self.select_series_folder)
        self.clear_series_btn = QPushButton("清空序列")
        self.clear_series_btn.clicked.connect(self.clear_series)
        series_btn_layout.addWidget(self.select_series_btn)
        series_btn_layout.addWidget(self.clear_series_btn)
        series_layout.addLayout(series_btn_layout)
        layout.addRow(series_group)

        # 保存/取消按钮
        btn_layout = QHBoxLayout()
        self.save_btn = QPushButton("保存")
        self.cancel_btn = QPushButton("取消")
        self.save_btn.clicked.connect(self.accept)
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addRow(btn_layout)

        # 将 container 设置到滚动区域，并让滚动区域成为对话框的主布局
        scroll.setWidget(container)
        main_layout = QVBoxLayout(self)
        main_layout.addWidget(scroll)

    def on_text_record_toggled(self, checked):
        self.text_record_edit.setEnabled(checked)
        # 如果选中了纯文本记录，禁用其他文件选择区域
        self.select_images_btn.setEnabled(not checked)
        self.select_docs_btn.setEnabled(not checked)
        self.select_series_btn.setEnabled(not checked)
        # 清空已选文件列表
        if checked:
            self.selected_image_paths.clear()
            self.selected_doc_paths.clear()
            self.selected_series_path = None
            self.img_files_list.clear()
            self.doc_files_list.clear()
            self.series_path_label.setText("未选择序列文件夹")

    def select_documents(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "选择其他文件", "",
            config.ALL_FILES_COMBINED
        )
        for path in file_paths:
            if is_image_file(path):
                continue  # 忽略图片文件
            if path not in self.selected_doc_paths:
                self.selected_doc_paths.append(path)
                self.doc_files_list.addItem(os.path.basename(path))

    def clear_documents(self):
        self.selected_doc_paths.clear()
        self.doc_files_list.clear()

    def select_images(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "选择文件", "",
            config.IMAGE_FILTER
        )
        for path in file_paths:
            if path not in self.selected_image_paths:
                self.selected_image_paths.append(path)
                self.img_files_list.addItem(os.path.basename(path))

    def clear_images(self):
        self.selected_image_paths.clear()
        self.img_files_list.clear()

    def select_series_folder(self):
        folder_path = QFileDialog.getExistingDirectory(self, "选择包含DICOM序列的文件夹")
        if folder_path:
            series_uid, modality, series_desc, frame_cnt, _ = get_series_info(folder_path)
            if not series_uid:
                QMessageBox.warning(self, "警告", "所选文件夹未找到有效的DICOM文件")
                return
            self.selected_series_path = folder_path
            self.series_path_label.setText(f"已选序列: {os.path.basename(folder_path)} (模态: {modality}, 帧数: {frame_cnt})")

    def clear_series(self):
        self.selected_series_path = None
        self.series_path_label.setText("未选择序列文件夹")

    def get_data(self):
        name = self.name_combo.currentText().strip()
        if not name:
            QMessageBox.warning(self, "警告", "姓名不能为空")
            return None
        report_date = self.report_date_edit.date().toString("yyyy-MM-dd")
        diagnosis = self.diagnosis_edit.text().strip()
        if not diagnosis:
            QMessageBox.warning(self, "警告", "诊断疾病不能为空")
            return None
        hospital = self.hospital_combo.currentText().strip()
        if not hospital:
            hospital = config.DEFAULT_HOSPITAL
        default_type = self.doc_type_combo.currentText().strip()
        if not default_type:
            default_type = config.DEFAULT_PRESET_TYPE

        text_content = ""
        if self.text_record_cb.isChecked():
            text_content = self.text_record_edit.toPlainText().strip()
            # 如果只选择纯文本，则不需要其他文件
            if not text_content:
                QMessageBox.warning(self, "警告", "请填写文字记录内容")
                return None
        else:
            if not self.selected_image_paths and not self.selected_doc_paths and not self.selected_series_path:
                QMessageBox.warning(self, "警告", "请至少选择一个图片/文件/DICOM序列或填写文字记录")
                return None

        return {
            "patient_name": name,
            "report_date": report_date,
            "diagnosis": diagnosis,
            "hospital": hospital,
            "default_type": default_type,
            "image_paths": self.selected_image_paths.copy(),
            "doc_paths": self.selected_doc_paths.copy(),
            "series_path": self.selected_series_path,
            "text_content": text_content
        }

# ==================== 编辑就诊对话框 ====================
class EditVisitDialog(QDialog):
    def __init__(self, db, visit_id, parent=None):
        super().__init__(parent)
        self.db = db
        self.visit_id = visit_id
        self.visit_data = db.get_visit_by_id(visit_id)
        self.documents = db.get_documents_by_visit(visit_id)
        self.setWindowTitle("编辑就诊档案")
        self.setMinimumWidth(600)
        self.setup_ui()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        info_group = QFrame()
        info_layout = QFormLayout(info_group)

        self.name_combo = QComboBox()
        self.name_combo.setEditable(True)
        patients = self.db.get_patient_list()
        self.name_combo.addItems([name for _, name in patients])
        self.name_combo.setCurrentText(self.visit_data['patient_name'])
        info_layout.addRow("姓名 *:", self.name_combo)

        self.report_date_edit = QDateEdit()
        self.report_date_edit.setCalendarPopup(True)
        self.report_date_edit.setDate(QDate.fromString(self.visit_data['report_date'], "yyyy-MM-dd"))
        self.report_date_edit.setDisplayFormat("yyyy-MM-dd")
        info_layout.addRow("报告时间 *:", self.report_date_edit)

        self.diagnosis_edit = QLineEdit(self.visit_data['diagnosis'])
        info_layout.addRow("诊断疾病 *:", self.diagnosis_edit)

        self.hospital_combo = QComboBox()
        self.hospital_combo.setEditable(True)
        self.hospital_combo.addItems(self.db.get_all_hospitals())
        self.hospital_combo.setCurrentText(self.visit_data['hospital'])
        info_layout.addRow("就诊医院:", self.hospital_combo)

        main_layout.addWidget(info_group)

        file_label = QLabel("该次就诊下的资料文件:")
        file_label.setFont(QFont(CUSTOM_FONT_FAMILY, 10, QFont.Weight.Bold))
        main_layout.addWidget(file_label)

        self.file_list_widget = QListWidget()
        self.file_list_widget.setAcceptDrops(True)
        #self.file_list_widget.dragEnterEvent = self.drag_enter_event
        #self.file_list_widget.dropEvent = self.drop_event
        self.file_list_widget.installEventFilter(self)
        self.file_list_widget.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.refresh_file_list()
        main_layout.addWidget(self.file_list_widget)

        file_btn_layout = QHBoxLayout()
        self.add_file_btn = QPushButton("批量导入文件")      # 原“添加文件”改为“批量导入文件”
        self.batch_btn = QPushButton("批量导入图片")        # 原“批量导入”改为“批量导入图片”
        self.edit_file_btn = QPushButton("编辑选中文件")
        self.del_file_btn = QPushButton("删除选中文件")
        self.series_btn = QPushButton("导入DICOM序列")
        self.add_file_btn.clicked.connect(self.batch_import_documents)
        self.batch_btn.clicked.connect(self.batch_import_images)
        self.edit_file_btn.clicked.connect(self.edit_selected_file)
        self.del_file_btn.clicked.connect(self.delete_selected_file)
        self.series_btn.clicked.connect(self.upload_series)
        file_btn_layout.addWidget(self.add_file_btn)
        file_btn_layout.addWidget(self.batch_btn)
        file_btn_layout.addWidget(self.edit_file_btn)
        file_btn_layout.addWidget(self.del_file_btn)
        file_btn_layout.addWidget(self.series_btn)
        file_btn_layout.addStretch()
        main_layout.addLayout(file_btn_layout)

        btn_layout = QHBoxLayout()
        self.save_btn = QPushButton("保存修改")
        self.cancel_btn = QPushButton("取消")
        self.save_btn.clicked.connect(self.save_changes)
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.cancel_btn)
        main_layout.addLayout(btn_layout)

    #上传dcm序列方法
    def upload_series(self):
        folder_path = QFileDialog.getExistingDirectory(self, "选择包含DICOM序列的文件夹")
        if not folder_path:
            return
        series_uid, modality, series_desc, frame_cnt, _ = get_series_info(folder_path)
        if not series_uid:
            QMessageBox.warning(self, "错误", "所选文件夹未找到有效DICOM文件")
            return
        doc_type, ok = QInputDialog.getItem(self, "资料类型", "请选择资料类型:", config.DICOM_MODALITY_OPTIONS, 0, False)
        if not ok:
            return
        patient_name = self.db.get_patient_name_by_visit(self.visit_id)
        target_root = Path(config.UPLOADS_DIR) / patient_name / str(self.visit_id)
        target_root.mkdir(parents=True, exist_ok=True)
        target_folder = copy_series_folder(folder_path, target_root, self.visit_id, patient_name, series_desc)
        series_id = self.db.add_series(self.visit_id, series_uid, series_desc, target_folder, doc_type, "")
        QMessageBox.information(self, "成功", f"已添加序列: {series_desc if series_desc else '未命名'}")
        self.refresh_file_list()

    #拖拽事件处理方法
    def eventFilter(self, obj, event):
        if obj == self.file_list_widget:
            if event.type() == QEvent.DragEnter:
                if event.mimeData().hasUrls():
                    event.accept()
                    return True
                else:
                    event.ignore()
                    return True
            elif event.type() == QEvent.Drop:
                urls = event.mimeData().urls()
                allowed_ext = tuple(config.SUPPORTED_EXTS)
                file_paths = [url.toLocalFile() for url in urls 
                            if url.toLocalFile().lower().endswith(allowed_ext)]
                if file_paths:
                    self._start_batch_import(file_paths)
                event.accept()
                return True
        return super().eventFilter(obj, event)

    #三级节点内文件和序列同时显示并支持混排
    def refresh_file_list(self):
        self.file_list_widget.clear()
        # 获取文档
        docs = self.db.get_documents_by_visit(self.visit_id)
        # 获取序列
        series_list = self.db.get_series_by_visit(self.visit_id)
        items = []
        for doc_id, doc_type, img_path, order, remark in docs:
            items.append(('doc', doc_id, doc_type, img_path, order, remark))
        for series_id, series_uid, series_desc, folder, doc_type, remark, order in series_list:
            items.append(('series', series_id, doc_type, series_desc, folder, order, remark))
        items.sort(key=lambda x: x[4] if x[0]=='doc' else x[5])  # 按 sort_order 排序
        for item in items:
            if item[0] == 'doc':
                _, doc_id, doc_type, img_path, _, remark = item
                if img_path.lower().endswith('.txt'):
                    display_text = f"📄 {doc_type} - {os.path.basename(img_path)} (文字记录)"
                else:
                    display_text = f"{doc_type} - {os.path.basename(img_path)}"
                data = ('doc', doc_id, doc_type, img_path, remark)
            else:
                _, series_id, doc_type, series_desc, folder, _, remark = item
                display_text = f"[序列] {doc_type} - {series_desc[:50]}"
                data = ('series', series_id, doc_type, folder, remark)
            list_item = QListWidgetItem(display_text)
            list_item.setData(Qt.UserRole, data)
            self.file_list_widget.addItem(list_item)

    #批量导入方法
    def batch_import_images(self):
        """仅导入图片，调用OCR"""
        file_paths, _ = QFileDialog.getOpenFileNames(self, "选择图片文件", "", config.IMAGE_FILTER)
        if file_paths:
            self._start_batch_import(file_paths)

    def batch_import_documents(self):
        """仅导入非图片文件，不调用OCR"""
        file_paths, _ = QFileDialog.getOpenFileNames(self, "选择其他文件", "", 
            config.ALL_FILES_COMBINED)
        # 过滤掉图片文件（防止误选）
        file_paths = [p for p in file_paths if not is_image_file(p)]
        if file_paths:
            self._start_batch_import(file_paths)

    def _start_batch_import(self, file_paths):
        """启动批量导入对话框（通用）"""
        try:
            print(f"开始批量导入，文件数量: {len(file_paths)}")
            dialog = BatchImportDialog(self.db, self.visit_id, file_paths, "其他", parent=self, font_family=CUSTOM_FONT_FAMILY)
            print("BatchImportDialog 实例化成功")
            result = dialog.exec()
            print(f"对话框执行结果: {result}")
            if result == QDialog.Accepted:
                self.refresh_file_list()
        except Exception as e:
            print(f"批量导入异常: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "批量导入错误", f"发生错误：{str(e)}\n请检查控制台输出。")

    def edit_selected_file(self):
        current = self.file_list_widget.currentItem()
        if not current:
            QMessageBox.information(self, "提示", "请先选中一个文件或序列")
            return
        data = current.data(Qt.UserRole)
        if not data:
            return
        if data[0] == 'doc':
            # 文档编辑
            doc_id, doc_type, img_path, remark = data[1], data[2], data[3], data[4]
            dialog = QDialog(self)
            dialog.setWindowTitle("编辑文件")
            layout = QFormLayout(dialog)
            type_combo = QComboBox()
            type_combo.setEditable(True)
            type_combo.addItems(config.DOC_TYPE_OPTIONS)
            type_combo.setCurrentText(doc_type)
            layout.addRow("资料类型:", type_combo)
            is_img = is_image_file(img_path)
            replace_btn = QPushButton("替换文件")
            replace_label = QLabel("不替换则保留原文件")
            selected_path = None
            def replace():
                nonlocal selected_path
                # 使用通用文件选择器
                path, _ = QFileDialog.getOpenFileName(dialog, "选择文件", "", "所有文件 (*.*)")
                if path:
                    selected_path = path
                    replace_label.setText(os.path.basename(path))
            replace_btn.clicked.connect(replace)
            layout.addRow(replace_btn, replace_label)
            remark_edit = QTextEdit()
            remark_edit.setPlaceholderText("请输入备注（可选）")
            remark_edit.setPlainText(remark)
            remark_edit.setMaximumHeight(80)
            layout.addRow("备注:", remark_edit)
            btn_box = QHBoxLayout()
            ok_btn = QPushButton("保存")
            cancel_btn = QPushButton("取消")
            btn_box.addWidget(ok_btn)
            btn_box.addWidget(cancel_btn)
            layout.addRow(btn_box)
            ok_btn.clicked.connect(dialog.accept)
            cancel_btn.clicked.connect(dialog.reject)
            if dialog.exec() == QDialog.Accepted:
                new_type = type_combo.currentText().strip()
                if not new_type:
                    new_type = doc_type
                self.db.update_document_type(doc_id, new_type)
                new_remark = remark_edit.toPlainText().strip()
                self.db.update_document_remark(doc_id, new_remark)
                if selected_path:
                    target_dir = Path(img_path).parent
                    orig_path = Path(selected_path)
                    new_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{orig_path.name}"
                    new_path = target_dir / new_filename
                    shutil.copy2(orig_path, new_path)
                    if os.path.exists(img_path):
                        os.remove(img_path)
                    self.db.update_document_image(doc_id, str(new_path))
                self.refresh_file_list()
        elif data[0] == 'series':
            # 序列编辑提示
            QMessageBox.information(self, "提示", "请双击左侧树形视图中的序列节点进行详细编辑")
        else:
            return
    
    def delete_selected_file(self):
        current = self.file_list_widget.currentItem()
        if not current:
            QMessageBox.information(self, "提示", "请先选中一个文件或序列")
            return
        data = current.data(Qt.UserRole)
        if not data:
            return
        if data[0] == 'doc':
            # 数据结构: ('doc', doc_id, doc_type, img_path, remark)
            doc_id = data[1]
            doc_type = data[2]   # 未使用，仅用于提示
            img_path = data[3]
            reply = QMessageBox.question(self, "确认删除", f"确定删除文件 {os.path.basename(img_path)} 吗？",
                                        QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.db.delete_document(doc_id, img_path)
        elif data[0] == 'series':
            # 数据结构: ('series', series_id, doc_type, folder_path, remark)
            series_id = data[1]
            doc_type = data[2]   # 未使用
            folder_path = data[3]
            reply = QMessageBox.question(self, "确认删除", f"确定删除序列 {os.path.basename(folder_path)} 及其所有文件吗？",
                                        QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                # 需要先获取 folder_path 传递给 delete_series
                self.db.delete_series(series_id, folder_path)
        else:
            return
        self.refresh_file_list()

    def save_changes(self):
        new_patient_name = self.name_combo.currentText().strip()
        if not new_patient_name:
            QMessageBox.warning(self, "警告", "姓名不能为空")
            return
        new_diagnosis = self.diagnosis_edit.text().strip()
        if not new_diagnosis:
            QMessageBox.warning(self, "警告", "诊断疾病不能为空")
            return
        new_report_date = self.report_date_edit.date().toString("yyyy-MM-dd")
        new_hospital = self.hospital_combo.currentText().strip()
        if not new_hospital:
            new_hospital = config.DEFAULT_HOSPITAL

        old_patient_id = self.visit_data['patient_id']
        new_patient_id = self.db.add_or_get_patient(new_patient_name)
        self.db.update_visit(self.visit_id, new_patient_id, new_report_date, new_diagnosis, new_hospital)

        if new_patient_id != old_patient_id:
            old_patient_name = self.visit_data['patient_name']
            new_patient_name = new_patient_name
            old_dir = Path(config.UPLOADS_DIR) / old_patient_name / str(self.visit_id)
            new_dir = Path(config.UPLOADS_DIR) / new_patient_name / str(self.visit_id)
            if old_dir.exists() and old_dir != new_dir:
                new_dir.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old_dir), str(new_dir))
                docs = self.db.get_documents_by_visit(self.visit_id)
                for doc_id, _, old_path, _, _ in docs:
                    old_path_obj = Path(old_path)
                    if old_path_obj.parent == old_dir:
                        new_path = new_dir / old_path_obj.name
                        self.db.update_document_image(doc_id, str(new_path))
        self.accept()


# ==================== 编辑文件对话框（独立） ====================
class EditFileDialog(QDialog):
    def __init__(self, db, doc_id, doc_type, file_path, remark, parent=None):
        super().__init__(parent)
        self.db = db
        self.doc_id = doc_id
        self.old_type = doc_type
        self.old_path = file_path
        self.old_remark = remark
        self.is_text_file = file_path.lower().endswith('.txt')
        self.setWindowTitle("编辑文件")
        self.setMinimumWidth(500)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # 资料类型
        type_layout = QFormLayout()
        self.type_combo = QComboBox()
        self.type_combo.setEditable(True)
        self.type_combo.addItems(config.DOC_TYPE_OPTIONS)  # 使用 config 中的选项
        self.type_combo.setCurrentText(self.old_type)
        type_layout.addRow("资料类型:", self.type_combo)
        layout.addLayout(type_layout)

        # 替换文件按钮
        replace_layout = QHBoxLayout()
        self.replace_btn = QPushButton("替换文件")
        self.replace_label = QLabel("不替换则保留原文件")
        self.selected_path = None
        self.replace_btn.clicked.connect(self.replace_file)
        replace_layout.addWidget(self.replace_btn)
        replace_layout.addWidget(self.replace_label)
        layout.addLayout(replace_layout)

        # 对于文本文件，添加内容编辑区域
        self.content_edit = None
        if self.is_text_file:
            content_group = QGroupBox("文件内容")
            content_layout = QVBoxLayout(content_group)
            self.content_edit = QTextEdit()
            try:
                with open(self.old_path, 'r', encoding='utf-8') as f:
                    self.content_edit.setPlainText(f.read())
            except Exception as e:
                self.content_edit.setPlainText(f"无法读取文件: {e}")
            content_layout.addWidget(self.content_edit)
            layout.addWidget(content_group)

        # 备注
        remark_layout = QFormLayout()
        self.remark_edit = QTextEdit()
        self.remark_edit.setPlaceholderText("请输入备注（可选）")
        self.remark_edit.setPlainText(self.old_remark)
        self.remark_edit.setMaximumHeight(100)
        remark_layout.addRow("备注:", self.remark_edit)
        layout.addLayout(remark_layout)

        # 按钮
        btn_layout = QHBoxLayout()
        self.save_btn = QPushButton("保存")
        self.cancel_btn = QPushButton("取消")
        self.save_btn.clicked.connect(self.accept)
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addLayout(btn_layout)

    def replace_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择新文件", "", "所有文件 (*.*)")
        if path:
            self.selected_path = path
            self.replace_label.setText(os.path.basename(path))
            # 如果替换后的文件扩展名变化，提示用户
            new_is_text = path.lower().endswith('.txt')
            if self.is_text_file != new_is_text:
                self.is_text_file = new_is_text
                QMessageBox.information(self, "提示", "文件类型已改变，请保存后重新编辑内容。")

    def get_changes(self):
        new_type = self.type_combo.currentText().strip()
        if not new_type:
            new_type = self.old_type
        new_remark = self.remark_edit.toPlainText().strip()
        new_content = None
        if self.is_text_file and self.content_edit and self.selected_path is None:
            new_content = self.content_edit.toPlainText()
        return new_type, self.selected_path, new_remark, new_content


# ==================== 主窗口 ====================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # 设置窗口图标
        icon_path = resource_path("Artboard 21.ico")
        self.setWindowIcon(QIcon(icon_path))

        self.db = Database()
        self.current_visit_id = None
        self.current_doc_id = None
        self.suppress_missing_warning = False
        self.settings = QSettings(config.ORG_NAME, config.APP_NAME)
        self.hotkey_manager = HotkeyManager()
        self.setWindowTitle(config.APP_NAME)
        self.setMinimumSize(900, 600)
        self.resize(900, 600)
        self.setup_ui()
        self.setup_menu_bar()
        self.refresh_tree()
        self.show_welcome_page()
        self.setup_single_instance()
        if self.should_quit:
            QTimer.singleShot(0, self.close)

        # 主题管理器（接管所有主题切换，包括背景图）
        self.theme_manager = ThemeManager(self)
        self.theme_manager.update_theme_menu()   # 创建动态菜单
        #self.theme_manager.apply_solid_theme("light")   # 初始纯色亮主题

    def setup_ui(self):
        splitter = QSplitter(Qt.Horizontal)
        self.setCentralWidget(splitter)
        
        # 树形视图容器（包含搜索栏和树视图）
        self.tree_container = QWidget()
        tree_layout = QVBoxLayout(self.tree_container)
        tree_layout.setContentsMargins(0, 0, 0, 0)

        # 顶部搜索栏
        search_layout = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索患者、诊断或资料类型...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.on_search_text_changed)
        # 添加快捷键聚焦
        focus_action = QAction(self)
        focus_action.setShortcut(self.hotkey_manager.get_hotkey("search_focus"))
        focus_action.triggered.connect(lambda: self.search_edit.setFocus())
        self.addAction(focus_action)
        search_layout.addWidget(self.search_edit)
        tree_layout.addLayout(search_layout)

        # 左侧树形视图
        self.tree = QTreeView()
        self.tree.setHeaderHidden(True)         # 隐藏表头
        self.tree.setAlternatingRowColors(True)
        self.tree.setIndentation(20)
        self.tree.setAnimated(True)
        self.tree.setDragEnabled(False)
        self.tree.setAcceptDrops(False)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_context_menu)

        # 创建源模型（存储所有数据）
        self.source_model = QStandardItemModel(self.tree)   # 改名以便区分
        self.tree.setModel(self.source_model)   # 先设源模型，再套代理
        # 创建代理模型
        self.proxy_model = TreeFilterProxyModel(self.tree)
        self.proxy_model.setSourceModel(self.source_model)
        # 将代理模型设置为树形视图的模型
        self.tree.setModel(self.proxy_model)
        # 注意后续操作中获取 item 需要从源模型获取，但视图点击返回的是代理模型索引，需要转换

        self.tree.clicked.connect(self.on_tree_item_clicked)  # 注意信号改为 clicked
        self.tree.doubleClicked.connect(self.on_tree_item_double_clicked)
        #启用右键菜单
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_context_menu)

        tree_layout.addWidget(self.tree)
        tree_layout.setStretchFactor(self.tree, 1)

        splitter.addWidget(self.tree_container)

        self.right_stack = QStackedWidget()
        splitter.addWidget(self.right_stack)
        splitter.setSizes([300, 600])

        welcome_widget = QWidget()
        welcome_layout = QVBoxLayout(welcome_widget)
        welcome_layout.addStretch()
        self.new_btn = QPushButton("新建档案")
        self.new_btn.setFixedSize(100, 100)
        self.new_btn.clicked.connect(self.on_new_archive)
        btn_container = QHBoxLayout()
        btn_container.addStretch()
        btn_container.addWidget(self.new_btn)
        btn_container.addStretch()
        welcome_layout.addLayout(btn_container)
        welcome_layout.addStretch()
        self.right_stack.addWidget(welcome_widget)

    def setup_menu_bar(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("文件与工具")
        new_action = QAction("新建档案", self)
        new_action.setShortcut(self.hotkey_manager.get_hotkey("new_archive"))
        new_action.triggered.connect(self.on_new_archive)
        file_menu.addAction(new_action)
        # 数据校验与修复
        repair_action = QAction("完整性检测", self)
        repair_action.setShortcut(self.hotkey_manager.get_hotkey("repair"))
        repair_action.triggered.connect(self.run_data_repair)
        file_menu.addAction(repair_action)
        # 血压跟踪
        bp_action = QAction("血压跟踪", self)
        bp_action.setShortcut(self.hotkey_manager.get_hotkey("blood_pressure"))
        bp_action.triggered.connect(self.show_blood_pressure)
        file_menu.addAction(bp_action)
        # 血糖跟踪
        glucose_action = QAction("血糖跟踪", self)
        glucose_action.setShortcut(self.hotkey_manager.get_hotkey("blood_glucose"))
        glucose_action.triggered.connect(self.show_blood_glucose)
        file_menu.addAction(glucose_action)
        # 添加分隔线
        file_menu.addSeparator()
        exit_action = QAction("退出", self)
        exit_action.setShortcut(self.hotkey_manager.get_hotkey("exit"))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        view_menu = menubar.addMenu("视图")
        refresh_action = QAction("刷新视图", self)
        refresh_action.setShortcut(self.hotkey_manager.get_hotkey("refresh_tree"))
        refresh_action.triggered.connect(self.refresh_tree)        
        view_menu.addAction(refresh_action)
        # 新增统计看板菜单项
        stats_action = QAction("统计看板", self)
        stats_action.setShortcut(self.hotkey_manager.get_hotkey("statistics"))
        stats_action.triggered.connect(self.show_statistics)
        view_menu.addAction(stats_action)

        # 新增：工具菜单
        tools_menu = menubar.addMenu("归档与备份")
        # 可恢复已归档内容
        manage_archive_action = QAction("管理归档", self)
        manage_archive_action.setShortcut(self.hotkey_manager.get_hotkey("manage_archive"))
        manage_archive_action.triggered.connect(self.manage_archive)
        tools_menu.addAction(manage_archive_action)
        # 归档设置子菜单
        archive_setup_action = QAction("归档设置", self)
        archive_setup_action.setShortcut(self.hotkey_manager.get_hotkey("archive_settings"))
        archive_setup_action.triggered.connect(self.show_archive_settings)
        tools_menu.addAction(archive_setup_action)
        # 立即归档动作
        archive_run_action = QAction("立即归档", self)
        archive_run_action.setShortcut(self.hotkey_manager.get_hotkey("run_archive"))
        archive_run_action.triggered.connect(self.run_archive)
        tools_menu.addAction(archive_run_action)
        # 数据备份
        backup_action = QAction("备份数据", self)
        backup_action.setShortcut(self.hotkey_manager.get_hotkey("backup"))
        backup_action.triggered.connect(self.backup_data)
        tools_menu.addAction(backup_action)
        # 数据恢复
        restore_action = QAction("恢复数据", self)
        restore_action.setShortcut(self.hotkey_manager.get_hotkey("restore"))
        restore_action.triggered.connect(self.restore_data)
        tools_menu.addAction(restore_action)

        help_menu = menubar.addMenu("帮助")
        about_action = QAction("关于", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
        # 设置快捷键
        help_menu.addSeparator()
        hotkey_action = QAction("快捷键设置", self)
        hotkey_action.triggered.connect(self.show_hotkey_dialog)
        help_menu.addAction(hotkey_action)

        # 注意：主题菜单由 ThemeManager 动态添加，此处不要重复创建

    def setup_single_instance(self):
        """设置本地服务器，接收第二实例的激活消息"""
        self.local_server = None
        self.should_quit = False
        server_name = "FamilyHealthArchive_UniqueServer"
        try:
            # 移除可能的残留服务器
            QLocalServer.removeServer(server_name)
            self.local_server = QLocalServer(self)
            if self.local_server.listen(server_name):
                self.local_server.newConnection.connect(self.activate_window)
            else:
                self.should_quit = True
        except Exception as e:
            print(f"本地服务器启动失败: {e}")
            self.should_quit = True

    def activate_window(self):
        """收到第二实例连接时，激活主窗口"""
        if self.local_server:
            conn = self.local_server.nextPendingConnection()
            if conn:
                # 读取并丢弃消息
                conn.bytesWritten.connect(conn.deleteLater)
                conn.readyRead.connect(conn.deleteLater)
            # 激活主窗口
            self.show()
            self.raise_()
            self.activateWindow()

    def show_blood_glucose(self):
        # 获取分割器并保存原始大小
        self.splitter = self.centralWidget()
        self.original_sizes = self.splitter.sizes()  # 保存当前分割器大小（像素）
        # 将左侧宽度设为0，右侧占满
        self.splitter.setSizes([0, self.splitter.width()])
        glucose_widget = BloodGlucoseWidget(self.db, parent=self, font_family=CUSTOM_FONT_FAMILY)
        glucose_widget.closeRequested.connect(self.show_welcome_page)
        self.replace_right_widget(glucose_widget)

    def show_blood_pressure(self):
        # 获取分割器并保存原始大小
        self.splitter = self.centralWidget()
        self.original_sizes = self.splitter.sizes()  # 保存当前分割器大小（像素）
        # 将左侧宽度设为0，右侧占满
        self.splitter.setSizes([0, self.splitter.width()])
        bp_widget = BloodPressureWidget(self.db, parent=self, font_family=CUSTOM_FONT_FAMILY)
        bp_widget.closeRequested.connect(self.on_bp_closed)
        self.replace_right_widget(bp_widget)

    def on_bp_closed(self):
        # 恢复原始分割器大小
        if hasattr(self, 'original_sizes') and self.original_sizes:
            self.splitter.setSizes(self.original_sizes)
        else:
            # 回退：左侧300，右侧剩余
            total_width = self.splitter.width()
            self.splitter.setSizes([300, total_width - 300])
        self.show_welcome_page()

    def show_hotkey_dialog(self):
        dialog = HotkeyDialog(self)
        dialog.exec()

    def resizeEvent(self, event):
        if hasattr(self, 'theme_manager'):
            self.theme_manager.resize_event(event.size())
        super().resizeEvent(event)

    def run_data_repair(self):
        """数据校验与修复工具：检查数据库与uploads文件夹的一致性"""
        # 创建进度对话框
        progress = QProgressDialog("正在扫描数据...", "取消", 0, 100, self)
        progress.setWindowTitle("数据校验")
        progress.setModal(True)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        progress.show()

        # 异步执行扫描，避免界面卡顿
        QTimer.singleShot(50, lambda: self._scan_orphans(progress))

    def _scan_orphans(self, progress):
        """后台扫描孤立数据，返回结果并弹出修复对话框"""
        # 1. 获取所有 DICOM 序列的文件夹路径（用于排除）
        series_folders = set(self.db.get_all_series_folders())

        # 2. 检查文档记录对应的物理文件
        orphan_docs = []   # (doc_id, doc_type, file_path)
        db_files = set()   # 记录数据库中存在的文件路径（用于孤立文件检测）
        docs = self.db.get_all_documents()
        total = len(docs)
        for idx, (doc_id, doc_type, img_path) in enumerate(docs):
            if progress.wasCanceled():
                return
            progress.setValue(int(idx / total * 50))
            path = Path(img_path)
            if path.exists():
                db_files.add(path)
            else:
                orphan_docs.append((doc_id, doc_type, img_path))

        # 3. 检查序列记录对应的文件夹
        orphan_series = []   # (series_id, doc_type, folder_path)
        series = self.db.get_all_series()
        total = len(series)
        for idx, (series_id, doc_type, folder_path) in enumerate(series):
            if progress.wasCanceled():
                return
            progress.setValue(50 + int(idx / total * 25))
            path = Path(folder_path)
            if not path.exists():
                orphan_series.append((series_id, doc_type, folder_path))

        # 4. 扫描 uploads 文件夹，找出孤立文件（排除 DICOM 序列文件夹内的文件）
        orphan_files = []
        uploads_dir = Path(config.UPLOADS_DIR)
        if uploads_dir.exists():
            all_files = []
            # 递归遍历，但跳过 DICOM 序列文件夹内的所有内容
            for root, dirs, files in os.walk(uploads_dir):
                root_path = Path(root)
                # 检查当前路径是否属于某个序列文件夹（或其子目录）
                skip = any(root_path.is_relative_to(sf) for sf in series_folders)
                if skip:
                    # 如果当前目录是序列文件夹的子目录，则跳过文件遍历，并且阻止深入子目录
                    dirs.clear()
                    continue
                for file in files:
                    all_files.append(root_path / file)
            total = len(all_files)
            for idx, f in enumerate(all_files):
                if progress.wasCanceled():
                    return
                progress.setValue(75 + int(idx / total * 25))
                if f not in db_files:
                    orphan_files.append(f)

        progress.setValue(100)
        progress.close()

        # 汇总结果
        if not orphan_docs and not orphan_series and not orphan_files:
            QMessageBox.information(self, "数据校验", "未发现任何孤立数据，数据完整。")
            return

        # 生成报告
        report = "发现以下孤立数据：\n"
        if orphan_docs:
            report += f"\n【缺失物理文件的文档记录】{len(orphan_docs)} 条\n"
            for doc_id, doc_type, path in orphan_docs[:10]:
                report += f"  - ID:{doc_id} 类型:{doc_type} 路径:{path}\n"
            if len(orphan_docs) > 10:
                report += f"  ... 等 {len(orphan_docs)-10} 条\n"
        if orphan_series:
            report += f"\n【缺失物理文件夹的序列记录】{len(orphan_series)} 条\n"
            for series_id, doc_type, folder in orphan_series[:10]:
                report += f"  - ID:{series_id} 类型:{doc_type} 文件夹:{folder}\n"
            if len(orphan_series) > 10:
                report += f"  ... 等 {len(orphan_series)-10} 条\n"
        if orphan_files:
            report += f"\n【无数据库记录的孤立文件】{len(orphan_files)} 个\n"
            for f in orphan_files[:10]:
                report += f"  - {f}\n"
            if len(orphan_files) > 10:
                report += f"  ... 等 {len(orphan_files)-10} 个\n"

        # 修复对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("数据校验结果")
        layout = QVBoxLayout(dialog)
        text = QLabel(report)
        text.setWordWrap(True)
        layout.addWidget(text)
        cb_docs = QCheckBox("删除缺失文件的文档记录")
        cb_series = QCheckBox("删除缺失文件夹的序列记录")
        cb_files = QCheckBox("删除孤立文件（物理删除）")
        layout.addWidget(cb_docs)
        layout.addWidget(cb_series)
        layout.addWidget(cb_files)
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        layout.addWidget(button_box)

        def do_repair():
            with sqlite3.connect(self.db.db_path) as conn:
                c = conn.cursor()
                if cb_docs.isChecked():
                    for doc_id, _, _ in orphan_docs:
                        c.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
                if cb_series.isChecked():
                    for series_id, _, _ in orphan_series:
                        c.execute("DELETE FROM dicom_series WHERE id = ?", (series_id,))
                conn.commit()
            if cb_files.isChecked():
                for f in orphan_files:
                    try:
                        if f.is_file():
                            f.unlink()
                        elif f.is_dir():
                            shutil.rmtree(f)
                    except Exception as e:
                        print(f"删除失败 {f}: {e}")
            # 刷新左侧树形视图
            self.refresh_tree()
            self.show_welcome_page()
            QMessageBox.information(dialog, "修复完成", "已执行所选操作。")
            dialog.accept()

        button_box.accepted.connect(do_repair)
        button_box.rejected.connect(dialog.reject)
        dialog.exec()

    def backup_data(self):
        # 选择保存路径
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path, _ = QFileDialog.getSaveFileName(self, "保存备份", f"备份_{timestamp}.zip", "ZIP文件 (*.zip)")
        if not save_path:
            return
        # 获取密码
        password, ok = QInputDialog.getText(self, "备份加密", "请输入备份密码（用于加密）：", QLineEdit.Password)
        if not ok or not password:
            return
        # 启动后台线程
        self.backup_worker = BackupWorker(self.db.db_path, config.UPLOADS_DIR, save_path, password)
        self.backup_worker.progress.connect(self.on_backup_progress)
        self.backup_worker.finished.connect(self.on_backup_finished)
        self.backup_worker.error.connect(self.on_backup_error)

        self.backup_progress_dialog = QProgressDialog("正在备份...", "取消", 0, 100, self)
        self.backup_progress_dialog.setWindowTitle("备份进度")
        self.backup_progress_dialog.setModal(True)
        self.backup_progress_dialog.canceled.connect(self.backup_worker.quit)
        self.backup_progress_dialog.show()
        self.backup_worker.start()

    def on_backup_progress(self, percent, msg):
        self.backup_progress_dialog.setValue(percent)
        self.backup_progress_dialog.setLabelText(msg)

    def on_backup_finished(self, zip_path):
        self.backup_progress_dialog.close()
        QMessageBox.information(self, "备份成功", f"备份已保存至：{zip_path}")

    def on_backup_error(self, err):
        self.backup_progress_dialog.close()
        QMessageBox.critical(self, "备份失败", err)

    def restore_data(self):
        # 选择备份文件
        zip_path, _ = QFileDialog.getOpenFileName(self, "选择备份文件", "", "ZIP文件 (*.zip)")
        if not zip_path:
            return

        # 使用密码验证对话框
        pwd_dialog = PasswordDialog(zip_path, self)
        if pwd_dialog.exec() != QDialog.Accepted:
            return  # 用户取消或密码错误

        password = pwd_dialog.password
        if not password:
            return  # 防御性检查

        # 二次确认
        reply = QMessageBox.question(self, "确认恢复",
                                    "恢复操作将覆盖当前所有数据，并重启程序。是否继续？",
                                    QMessageBox.Yes | QMessageBox.No)
        if reply != QMessageBox.Yes:
            return

        # 启动恢复线程
        self.restore_worker = RestoreWorker(zip_path, ".", password)
        self.restore_worker.progress.connect(self.on_restore_progress)
        self.restore_worker.finished.connect(self.on_restore_finished)
        self.restore_worker.error.connect(self.on_restore_error)

        self.restore_progress_dialog = QProgressDialog("正在恢复...", "取消", 0, 100, self)
        self.restore_progress_dialog.setWindowTitle("恢复进度")
        self.restore_progress_dialog.setModal(True)
        self.restore_progress_dialog.canceled.connect(self.restore_worker.quit)
        self.restore_progress_dialog.show()
        self.restore_worker.start()

    def on_restore_progress(self, percent, msg):
        self.restore_progress_dialog.setValue(percent)
        self.restore_progress_dialog.setLabelText(msg)

    def on_restore_finished(self):
        self.restore_progress_dialog.close()
        # 提示重启
        reply = QMessageBox.question(self, "恢复完成", "数据已恢复，需要重启程序才能生效。是否立即重启？",
                                    QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.restart_program()
        else:
            QMessageBox.information(self, "提示", "请手动重启程序以应用新数据。")

    def on_restore_error(self, err):
        self.restore_progress_dialog.close()
        QMessageBox.critical(self, "恢复失败", err)

    def restart_program(self):
        """重启当前程序"""
        import sys
        import subprocess
        try:
            subprocess.Popen([sys.executable, sys.argv[0]])
            QApplication.quit()
        except Exception as e:
            QMessageBox.critical(self, "重启失败", f"无法自动重启，请手动重启程序。\n错误：{e}")

    def manage_archive(self):        
        archiver = ArchiveManager(self.db.db_path)
        with sqlite3.connect(self.db.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT id, report_date, diagnosis, patient_id FROM visits_archive ORDER BY report_date DESC")
            archived = c.fetchall()
        
        if not archived:
            QMessageBox.information(self, "管理归档", "没有已归档的就诊记录。")
            return
        
        dialog = QDialog(self)
        dialog.setWindowTitle("恢复归档记录")
        layout = QVBoxLayout(dialog)
        list_widget = QListWidget()
        list_widget.setSelectionMode(QListWidget.MultiSelection)   # 多选
        for aid, rdate, diag, pid in archived:
            list_widget.addItem(f"ID:{aid} {rdate} {diag} (患者ID:{pid})")
        layout.addWidget(list_widget)
        
        btn_restore = QPushButton("恢复选中记录")
        def do_restore():
            selected_items = list_widget.selectedItems()
            if not selected_items:
                QMessageBox.warning(dialog, "警告", "请至少选中一条记录")
                return
            # 收集所有选中的归档ID
            selected_ids = []
            for item in selected_items:
                row = list_widget.row(item)
                archive_id = archived[row][0]
                selected_ids.append(archive_id)
            
            reply = QMessageBox.question(dialog, "确认恢复", f"确定要恢复 {len(selected_ids)} 条记录吗？",
                                        QMessageBox.Yes | QMessageBox.No)
            if reply != QMessageBox.Yes:
                return
            
            success_count = 0
            for aid in selected_ids:
                success, msg = archiver.restore_archive(aid)
                if success:
                    success_count += 1
                else:
                    QMessageBox.warning(dialog, "恢复失败", f"记录 {aid} 恢复失败: {msg}")
            QMessageBox.information(dialog, "恢复完成", f"成功恢复 {success_count} 条记录")
            if success_count > 0:
                self.refresh_tree()
                dialog.accept()
        btn_restore.clicked.connect(do_restore)
        layout.addWidget(btn_restore)
        dialog.exec()

    def show_archive_settings(self):
        current_days = self.settings.value("archive_days", config.DEFAULT_ARCHIVE_DAYS, type=int)
        days, ok = QInputDialog.getInt(
            self, "归档设置", "保留多少天内的就诊记录（超过天数的将被归档）:",
            current_days, config.ARCHIVE_DAYS_MIN, config.ARCHIVE_DAYS_MAX   # 顺序: 默认值, 最小值, 最大值
        )
        if ok:
            self.settings.setValue("archive_days", days)
            QMessageBox.information(self, "归档设置", f"归档天数已设置为 {days} 天，下次执行归档时将生效。")

    def run_archive(self):        
        days = self.settings.value("archive_days", config.DEFAULT_ARCHIVE_DAYS, type=int)
        reply = QMessageBox.question(
            self, "确认归档",
            f"将归档 {days} 天以前的就诊记录及其关联文件。\n归档文件将不会在主界面显示，确认执行吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            try:
                archiver = ArchiveManager(self.db.db_path, archive_days=days)
                archived_ids = archiver.archive_old_visits(dry_run=False)
                if archived_ids:
                    QMessageBox.information(self, "归档完成", f"已归档 {len(archived_ids)} 个就诊记录。")
                    self.refresh_tree()
                    # 归档后若右侧显示的是被归档的就诊或文件，则退回欢迎页
                    self.show_welcome_page()
                else:
                    QMessageBox.information(self, "归档完成", "没有需要归档的记录。")
            except Exception as e:
                QMessageBox.critical(self, "归档错误", f"归档过程中发生错误：{str(e)}")

#    def show_about(self):
#        QMessageBox.about(self, "关于",
#            "请输入文本")

    def show_about(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("关于")
        dialog.setFixedSize(500, 400)

        layout = QVBoxLayout(dialog)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        about_text = QTextEdit()
        about_text.setReadOnly(True)
        about_text.setPlainText(
            f"{config.APP_NAME} - 全病程归档平台\n基于 PySide6 开发\n\n"
            "26/04/30 Version 1.0\n  -支持病历管理、图片查看、主题切换等功能\n\n"
            "26/05/05\n  -支持多文件拖拽上传，支持OCR识别文件类型\n"
            "26/05/06\n  -支持DICOM序列上传及预览\n  -添加程序Icon\n  -修改备注栏样式\n  -新增自动删除uploads内空文件夹\n"
            "26/05/07\n  -患者节点处可右键删除\n"
            "26/05/08\n  -修改程序的显示字体（阿里健康体2.0）\n  -支持文件和DICOM序列全屏预览\n  -新增界面启动动画（做着玩的）\n  -新增诊断统计可视化\n"
            "26/05/09\n  -支持就诊事件归档和恢复，久远病历可隐藏\n  -详情页预览双击可查看原文件\n  -树形视图渲染优化，并拖慢了启动速度（\n"
            "26/05/10\n  -新增患者就诊的时间线视图，支持筛选和图片导出\n"
            "26/05/11\n  -支持其他类型文件导入，调用外部程序打开\n"
            "26/05/16\n  -新增数据备份和恢复功能，支持加密压缩备份文件\n  -新增数据校验与修复工具，检查数据库与文件系统的一致性（暂不支持DICOM序列文件夹内缺失扫描），并提供修复选项（仅支持删除）\n"
            "26/05/19\n  -新增快捷键设置界面，支持自定义快捷键\n  -新增血压跟踪功能，支持记录和查看血压数据\n\n"
            "26/06/10\n  -新增血糖跟踪功能，支持记录和查看血糖数据\n  -新增血压和血糖数据的导出功能\n\n"
            "26/06/11\n  -新建档案模块新增纯文本记录功能\n\n"
            "非常好Vibe Coding, 爱来自半橙品\n\n"
            "Take care of yourself, and be well.")
        # 设置样式保持与主题一致
        about_text.setStyleSheet("background-color: transparent;")
        scroll.setWidget(about_text)
        layout.addWidget(scroll)
        dialog.exec()

    def show_welcome_page(self):
        self.right_stack.setCurrentIndex(0)
        self.current_visit_id = None
        self.current_doc_id = None
        self.tree.clearSelection()

    def show_patient_timeline(self, patient_id, patient_name):
        timeline_widget = TimeLineWidget(self.db.db_path, patient_id, patient_name, font_family=CUSTOM_FONT_FAMILY, parent=self)
        self.replace_right_widget(timeline_widget)

    def show_visit_detail(self, visit_id):
        detail_widget = VisitDetailWidget(self.db, visit_id, font_family=CUSTOM_FONT_FAMILY, parent=self)
        detail_widget.closeRequested.connect(self.show_welcome_page)
        detail_widget.editRequested.connect(self.on_edit_visit)
        detail_widget.deleteRequested.connect(self.on_delete_visit)
        self.replace_right_widget(detail_widget)
        self.current_visit_id = visit_id
        self.current_doc_id = None

    def show_file_detail(self, doc_id, file_path, doc_type, remark):
        file_widget = FileDetailWidget(self.db, doc_id, file_path, doc_type, remark, self, font_family=CUSTOM_FONT_FAMILY)
        file_widget.closeRequested.connect(self.show_welcome_page)
        file_widget.editRequested.connect(self.on_edit_file)
        self.replace_right_widget(file_widget)
        self.current_doc_id = doc_id
        self.current_visit_id = None

    def show_series_detail(self, series_id):
        detail_widget = SeriesDetailWidget(self.db, series_id, font_family=CUSTOM_FONT_FAMILY, parent=self)
        detail_widget.closeRequested.connect(self.show_welcome_page)
        self.replace_right_widget(detail_widget)
        self.current_series_id = series_id
        self.current_visit_id = None
        self.current_doc_id = None

    def show_statistics(self):
        # 如果已经有一个统计窗口且未关闭，则激活它
        if hasattr(self, '_stats_dialog') and self._stats_dialog is not None:
            self._stats_dialog.raise_()
            self._stats_dialog.activateWindow()
            return
        self._stats_dialog = StatisticsDialog(self.db, self)
        self._stats_dialog.show()
        # 窗口关闭后清除引用
        self._stats_dialog.destroyed.connect(lambda: setattr(self, '_stats_dialog', None))

    def replace_right_widget(self, widget):
        if self.right_stack.count() > 1:
            old = self.right_stack.widget(1)
            self.right_stack.removeWidget(old)
            old.deleteLater()
        self.right_stack.addWidget(widget)
        self.right_stack.setCurrentWidget(widget)

    def refresh_tree(self):
        self.tree.setUpdatesEnabled(False)   # 暂停视图更新
        self.source_model.clear()
        patients = self.db.get_all_patients()
        for patient_id, patient_name in patients:
            patient_item = QStandardItem(patient_name)
            patient_item.setEditable(False)
            patient_item.setData(("patient", patient_id), Qt.UserRole)
            font = patient_item.font()
            font.setBold(True)
            patient_item.setFont(font)
            self.source_model.appendRow(patient_item)

            visits = self.db.get_visits_by_patient(patient_id)
            for visit_id, report_date, diagnosis, hospital in visits:
                visit_title = f"{report_date} {diagnosis}"
                visit_item = QStandardItem(visit_title)
                visit_item.setEditable(False)
                visit_item.setData(("visit", visit_id), Qt.UserRole)
                patient_item.appendRow(visit_item)

                docs = self.db.get_documents_by_visit(visit_id)
                for doc_id, doc_type, img_path, order, remark in docs:
                    doc_item = QStandardItem(doc_type)
                    doc_item.setEditable(False)
                    doc_item.setData(("document", doc_id, doc_type, img_path), Qt.UserRole)
                    visit_item.appendRow(doc_item)

                series_list = self.db.get_series_by_visit(visit_id)
                for ser_id, ser_uid, ser_desc, folder, doc_type, remark, order in series_list:
                    series_item = QStandardItem(f"[序列] {doc_type} - {ser_desc[:30]}")
                    series_item.setEditable(False)
                    series_item.setData(("series", ser_id), Qt.UserRole)
                    visit_item.appendRow(series_item)

        # 展开一级节点
        for i in range(self.source_model.rowCount()):
            src_index = self.source_model.index(i, 0)
            proxy_index = self.proxy_model.mapFromSource(src_index)
            self.tree.setExpanded(proxy_index, True)

        self.tree.setUpdatesEnabled(True)   # 恢复视图更新

    def on_tree_item_clicked(self, index):
        if not index.isValid():
            return
        src_index = self.proxy_model.mapToSource(index)
        item = self.source_model.itemFromIndex(src_index)
        data = item.data(Qt.UserRole)
        if not data:
            return

        if data[0] == "patient":
            patient_id = data[1]
            self.show_patient_timeline(patient_id, item.text())
        elif data[0] == "visit":
            visit_id = data[1]
            self.show_visit_detail(visit_id)
        elif data[0] == "document":
            doc_id, doc_type, file_path = data[1], data[2], data[3]
            remark = self.db.get_document_remark(doc_id)
            self.show_file_detail(doc_id, file_path, doc_type, remark)
        elif data[0] == "series":
            series_id = data[1]
            self.show_series_detail(series_id)

    def on_tree_item_double_clicked(self, index):
        """双击树节点时切换展开/折叠状态"""
        if index.isValid():
            if self.tree.isExpanded(index):
                self.tree.setExpanded(index, False)
            else:
                self.tree.setExpanded(index, True)

    def on_new_archive(self):
        dialog = NewArchiveDialog(self.db, self)
        if dialog.exec() == QDialog.Accepted:
            data = dialog.get_data()
            if data:
                try:
                    patient_id = self.db.add_or_get_patient(data['patient_name'])
                    visit_id = self.db.add_visit(patient_id, data['report_date'],
                                                data['diagnosis'], data['hospital'])
                    target_dir = Path(config.UPLOADS_DIR) / data['patient_name'] / str(visit_id)
                    target_dir.mkdir(parents=True, exist_ok=True)

                    # 处理纯文本记录
                    if data['text_content']:
                        txt_filename = f"text_record_{datetime.now().strftime('%Y%m%d%H%M%S%f')}.txt"
                        txt_path = target_dir / txt_filename
                        with open(txt_path, 'w', encoding='utf-8') as f:
                            f.write(data['text_content'])
                        # 添加文档记录，类型为“文字记录”
                        self.db.add_document(visit_id, "文字记录", str(txt_path), "")
                        self.refresh_tree()
                        # 注意：如果只有纯文本，无需再处理其他文件，直接跳过后面的步骤
                        # 但为了统一，可以保留后续代码，但需要确保不重复添加空文件

                    # 处理图片文件（OCR识别）
                    if data['image_paths']:
                        worker = OCRWorker(self.db, visit_id, data['image_paths'],
                                            data['default_type'], target_dir)
                        progress_dialog = OCRProgressDialog(self)
                        progress_dialog.start_processing(worker)
                        progress_dialog.exec()
                        self.refresh_tree()

                    # 处理其他文件（按后缀自动分类）
                    if data['doc_paths']:
                        self._process_non_image_files(visit_id, data['doc_paths'], data['default_type'], target_dir)

                    # 处理DICOM序列（如果有）
                    if data['series_path']:
                        series_uid, modality, series_desc, frame_cnt, _ = get_series_info(data['series_path'])
                        if series_uid:
                            target_series_folder = copy_series_folder(
                                data['series_path'], target_dir, visit_id, data['patient_name'], series_desc
                            )
                            doc_type, ok = QInputDialog.getItem(
                                self, "资料类型", f"请为序列选择类型 (模态: {modality}):",
                                config.DICOM_MODALITY_OPTIONS, 0, False
                            )
                            if not ok:
                                doc_type = "其他"
                            self.db.add_series(visit_id, series_uid, series_desc, target_series_folder, doc_type, "")
                            self.refresh_tree()

                    QMessageBox.information(self, "成功", "档案已添加")
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"保存失败: {str(e)}")
            # 如果当前右侧是时间线，刷新它
            current = self.right_stack.currentWidget()
            if current and isinstance(current, TimeLineWidget):
                current.load_data()

    def on_edit_visit(self, visit_id):
        dialog = EditVisitDialog(self.db, visit_id, self)
        if dialog.exec() == QDialog.Accepted:
            self.refresh_tree()
            if self.current_visit_id == visit_id:
                self.show_visit_detail(visit_id)
            else:
                self.show_visit_detail(visit_id)

    def on_edit_file(self, doc_id, old_type, old_path, old_remark):
        dialog = EditFileDialog(self.db, doc_id, old_type, old_path, old_remark, self)
        if dialog.exec() == QDialog.Accepted:
            new_type, new_image, new_remark, new_content = dialog.get_changes()
            if new_type != old_type:
                self.db.update_document_type(doc_id, new_type)
            if new_remark != old_remark:
                self.db.update_document_remark(doc_id, new_remark)
            if new_image:
                # 复制新文件并更新数据库
                target_dir = Path(old_path).parent
                orig_path = Path(new_image)
                new_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{orig_path.name}"
                new_path = target_dir / new_filename
                shutil.copy2(orig_path, new_path)
                if os.path.exists(old_path):
                    os.remove(old_path)
                self.db.update_document_image(doc_id, str(new_path))
                old_path = str(new_path)
            elif new_content is not None:
                # 仅更新文本文件内容（没有替换文件）
                try:
                    with open(old_path, 'w', encoding='utf-8') as f:
                        f.write(new_content)
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"保存文件内容失败: {e}")
            # 刷新树形视图和详情显示
            self.refresh_tree()
            self.show_file_detail(doc_id, old_path, new_type, new_remark)

    def on_delete_visit(self, visit_id):
        self.refresh_tree()
        self.show_welcome_page()

    def on_search_text_changed(self, text):
        text = text.strip()
        if not text:
            # 清空过滤
            self.proxy_model.setFilterRegularExpression("")
            # 展开所有患者节点，不展开就诊节点
            for i in range(self.source_model.rowCount()):
                src_index = self.source_model.index(i, 0)
                proxy_index = self.proxy_model.mapFromSource(src_index)
                self.tree.setExpanded(proxy_index, True)
                # 可选：折叠所有就诊节点（因为默认患者节点下的就诊节点是折叠的）
                # 由于刷新时患者节点是展开的，但它下面的就诊节点默认是折叠的，无需额外操作
            return

        # 有搜索文本时设置过滤并展开匹配节点
        regex = QRegularExpression(text, QRegularExpression.CaseInsensitiveOption)
        self.proxy_model.setFilterRegularExpression(regex)
        self.expand_matched_nodes()

    def _process_non_image_files(self, visit_id, file_paths, default_type, target_dir):
        """批量处理非图片文件，根据后缀自动分类"""
        for file_path in file_paths:
            ext = os.path.splitext(file_path)[1].lower()
            doc_type = get_doc_type_by_ext(ext)
            if doc_type == config.DEFAULT_PRESET_TYPE:
                doc_type = default_type   # 使用用户指定的默认类型
            # 复制文件
            orig_path = Path(file_path)
            new_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}_{orig_path.name}"
            target_path = target_dir / new_filename
            shutil.copy2(orig_path, target_path)
            self.db.add_document(visit_id, doc_type, str(target_path), "")

    def expand_matched_nodes(self):
        """展开代理模型中所有可见行（即通过过滤的行）"""
        def expand_recursive(proxy_index):
            self.tree.setExpanded(proxy_index, True)
            for i in range(self.proxy_model.rowCount(proxy_index)):
                child = self.proxy_model.index(i, 0, proxy_index)
                expand_recursive(child)
        for i in range(self.proxy_model.rowCount()):
            expand_recursive(self.proxy_model.index(i, 0))

    def filter_tree_by_visit_ids(self, visit_ids):
        """只显示 visit_ids 中的就诊，其他隐藏"""
        def set_visible_recursive(item):
            data = item.data(0, Qt.UserRole)
            if data and data[0] == "visit":
                # 就诊节点，判断 visit_id 是否在列表中
                visit_id = data[1]
                visible = visit_id in visit_ids
                item.setHidden(not visible)
                if visible:
                    # 展开就诊节点并加载子节点（如果需要）
                    item.setExpanded(True)
                    # 触发懒加载（如果有占位符）
                    self.on_tree_item_expanded(item)
            else:
                # 其他节点（患者、文件）默认根据父节点显示
                pass
            for i in range(item.childCount()):
                child = item.child(i)
                set_visible_recursive(child)
                # 如果子节点可见，父节点必须可见（但这里由父节点控制）
            # 对于患者节点，如果所有子就诊都不可见，则隐藏患者
            if data and data[0] == "patient":
                has_visible_child = any(not item.child(i).isHidden() for i in range(item.childCount()))
                item.setHidden(not has_visible_child)

        for i in range(self.tree.topLevelItemCount()):
            set_visible_recursive(self.tree.topLevelItem(i))

    def show_context_menu(self, position):
        index = self.tree.indexAt(position)
        if not index.isValid():
            return
        src_index = self.proxy_model.mapToSource(index)
        item = self.source_model.itemFromIndex(src_index)
        data = item.data(Qt.UserRole)
        if data and data[0] == "patient":
            menu = QMenu(self)
            delete_action = menu.addAction("删除患者")
            delete_action.triggered.connect(lambda: self.delete_patient(data[1], item))
            menu.exec(self.tree.viewport().mapToGlobal(position))

    def delete_patient(self, patient_id, patient_item):
        patient_name = patient_item.text()
        # 其余逻辑不变...
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定删除患者 {patient_name} 及其所有就诊记录和文件吗？\n此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            # 1. 删除物理文件夹（uploads/患者名/）
            patient_folder = Path(config.UPLOADS_DIR) / patient_name
            if patient_folder.exists():
                try:
                    shutil.rmtree(patient_folder)
                except Exception as e:
                    print(f"删除文件夹失败: {e}")
            # 2. 删除数据库中的患者记录（由于外键级联，会自动删除就诊、文档、序列）
            self.db.delete_patient(patient_id)
            # 3. 刷新树形视图
            self.refresh_tree()
            # 4. 如果右侧显示的是该患者相关的内容，则返回欢迎页
            self.show_welcome_page()
            QMessageBox.information(self, "删除成功", f"患者 {patient_name} 已删除")

    def closeEvent(self, event):
        """主窗口关闭时，清理 uploads 和 archive_uploads 目录下的所有空文件夹"""
        uploads_dir = Path(config.UPLOADS_DIR)
        if uploads_dir.exists():
            self._remove_empty_dirs(uploads_dir)
        # 清理 archive_uploads 空文件夹（如果存在）
        archive_dir = Path(config.ARCHIVE_UPLOADS_DIR)
        if archive_dir.exists():
            self._remove_empty_dirs(archive_dir)
        event.accept()

    def _remove_empty_dirs(self, path):
        """递归删除空文件夹（不删除非空文件夹）"""
        if not path.is_dir():
            return
        # 先删除子目录中的空文件夹
        for child in path.iterdir():
            if child.is_dir():
                self._remove_empty_dirs(child)
        # 如果当前文件夹为空，则删除
        try:
            path.rmdir()  # 只能删除空目录
        except OSError:
            pass


# ==================== 程序入口 ====================
def main():
    # 检查是否已有实例在运行
    socket = QLocalSocket()
    socket.connectToServer("FamilyHealthArchive_UniqueServer")
    if socket.waitForConnected(100):  # 等待100ms
        # 已有实例，发送激活信号
        socket.write(b"activate")
        socket.flush()
        socket.waitForBytesWritten(100)
        print("已有实例运行，请返回窗口。")
        sys.exit(0)
    
    global CUSTOM_FONT_FAMILY
    app = QApplication(sys.argv)

    font_path = resource_path("AlibabaHealthFont2.0CN-85B.ttf")
    font_id = QFontDatabase.addApplicationFont(font_path)
    if font_id != -1:
        font_families = QFontDatabase.applicationFontFamilies(font_id)
        if font_families:
            CUSTOM_FONT_FAMILY = font_families[0]
            app.setFont(QFont(CUSTOM_FONT_FAMILY, 10))
        else:
            print("自定义字体文件无效")
    else:
        print("自定义字体加载失败，使用系统默认字体")
    
    app.setApplicationName(config.APP_NAME)
    
    #加载开屏动画
    gif_path = resource_path("loading.gif")
    splash = SplashScreen(gif_path, width=150, height=150)
    splash.show()
    # 模拟加载（实际应用可等待主窗口初始化完成）
    # 方法1：延迟一段时间后关闭
    #QTimer.singleShot(3000, splash.finish)
    
    # 方法2：主窗口初始化后关闭（推荐，下面展示了如何实现）
    # 注释上面的 QTimer，改用主窗口的 showEvent 关闭
    # 此处仍使用定时器，但保留 finish 方法正确性
    
    window = MainWindow()
    # 确保 splash 在主窗口显示后仍然在最前，并在关闭后显示主窗口
    def show_main():
        window.show()
        # 如果 splash 还在运行，则关闭
        if splash.isVisible():
            splash.finish()
    QTimer.singleShot(500, show_main)
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()