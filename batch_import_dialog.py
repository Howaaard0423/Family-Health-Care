# batch_import_dialog.py

import os
import sqlite3
import shutil
import config
from pathlib import Path
from datetime import datetime
from ocr_processor import OCRProcessor

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QProgressBar, QComboBox, QHeaderView, QMessageBox, QLabel
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont

class OCRThread(QThread):
    progress = Signal(int, str, str)   # 索引, 文件路径, 识别结果
    finished = Signal()
    error = Signal(str)

    def __init__(self, file_paths, default_type):
        super().__init__()
        self.file_paths = file_paths
        self.default_type = default_type
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        for idx, file_path in enumerate(self.file_paths):
            if self._is_cancelled:
                break
            try:
                current = idx + 1
                ext = os.path.splitext(file_path)[1].lower()
                if ext in config.IMAGE_EXTS:
                    doc_type = OCRProcessor.recognize_type(file_path)
                    if not doc_type:
                        doc_type = self.default_type
                else:
                    doc_type = config.EXT_TO_DOC_TYPE.get(ext, self.default_type)
                self.progress.emit(current, file_path, doc_type)
            except Exception as e:
                error_msg = f"识别失败: {str(e)}"
                print(f"[OCR Error] {file_path}: {e}")
                self.progress.emit(current, file_path, "识别失败")
                self.error.emit(error_msg)
        self.finished.emit()

class BatchImportDialog(QDialog):
    def __init__(self, db, visit_id, file_paths, default_type, parent=None, font_family=None):
        super().__init__(parent)
        self.db = db
        self.visit_id = visit_id
        self.file_paths = file_paths
        self.default_type = default_type
        self.font_family = font_family or config.DEFAULT_FONT_FAMILY
        self.ocr_thread = None
        self.setWindowTitle("批量导入文件")
        self.setMinimumSize(700, 500)
        self.setup_ui()
        self.start_ocr()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        self.info_label = QLabel(f"待导入文件数: {len(self.file_paths)}，正在识别...")
        self.info_label.setFont(QFont(self.font_family, 10, QFont.Weight.Bold))
        layout.addWidget(self.info_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, len(self.file_paths))
        layout.addWidget(self.progress_bar)

        self.table = QTableWidget(0, 2)
        self.table.setColumnWidth(1, 150)
        self.table.setHorizontalHeaderLabels(["文件名", "资料类型"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        self.confirm_btn = QPushButton("确认导入")
        self.confirm_btn.setEnabled(False)
        self.confirm_btn.clicked.connect(self.on_confirm)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self.on_cancel)
        btn_layout.addStretch()
        btn_layout.addWidget(self.confirm_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addLayout(btn_layout)

    def start_ocr(self):
        self.ocr_thread = OCRThread(self.file_paths, self.default_type)
        self.ocr_thread.progress.connect(self.add_table_row)
        self.ocr_thread.error.connect(self.show_error)
        self.ocr_thread.finished.connect(self.on_ocr_finished)
        self.ocr_thread.start()

    def add_table_row(self, idx, file_path, doc_type):
        row = self.table.rowCount()
        self.table.insertRow(row)
        name_item = QTableWidgetItem(os.path.basename(file_path))
        name_item.setData(Qt.UserRole, file_path)
        self.table.setItem(row, 0, name_item)
        combo = QComboBox()
        combo.addItems(config.DOC_TYPE_OPTIONS)
        combo.setCurrentText(doc_type)
        self.table.setCellWidget(row, 1, combo)
        self.progress_bar.setValue(idx)
        self.info_label.setText(f"识别进度: {idx}/{len(self.file_paths)}")

    def show_error(self, err_msg):
        QMessageBox.warning(self, "识别错误", err_msg)

    def on_ocr_finished(self):
        self.confirm_btn.setEnabled(True)
        self.info_label.setText("识别完成，请确认资料类型后点击导入")
        if self.ocr_thread:
            self.ocr_thread.wait()
            self.ocr_thread = None

    def on_confirm(self):
        # 收集表格中的数据（用户可能修改了类型）
        results = []
        for row in range(self.table.rowCount()):
            file_path = self.table.item(row, 0).data(Qt.UserRole)
            combo = self.table.cellWidget(row, 1)
            doc_type = combo.currentText()
            results.append((file_path, doc_type))

        try:
            # 获取患者名和目标目录
            with sqlite3.connect(self.db.db_path) as conn:
                c = conn.cursor()
                c.execute("SELECT p.name FROM visits v JOIN patients p ON v.patient_id = p.id WHERE v.id = ?", (self.visit_id,))
                row = c.fetchone()
                patient_name = row[0] if row else "未知患者"
            target_dir = Path(config.UPLOADS_DIR) / patient_name / str(self.visit_id)
            target_dir.mkdir(parents=True, exist_ok=True)

            for file_path, doc_type in results:
                orig_path = Path(file_path)
                new_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}_{orig_path.name}"
                target_path = target_dir / new_filename
                shutil.copy2(orig_path, target_path)
                self.db.add_document(self.visit_id, doc_type, str(target_path), "")
            QMessageBox.information(self, "成功", f"成功导入 {len(results)} 个文件")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导入失败: {str(e)}")

    def on_cancel(self):
        if self.ocr_thread and self.ocr_thread.isRunning():
            self.ocr_thread.cancel()
            self.ocr_thread.wait()
        self.reject()

    def closeEvent(self, event):
        self.on_cancel()
        event.accept()