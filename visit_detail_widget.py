# visit_detail_widget.py
# 右侧就诊详情页面

import os
import sys
import config

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QFrame, QMessageBox
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont

class VisitDetailWidget(QWidget):
    closeRequested = Signal()
    editRequested = Signal(int)
    deleteRequested = Signal(int)

    def __init__(self, db, visit_id, parent=None, font_family=None):
        super().__init__(parent)
        self.db = db
        self.visit_id = visit_id
        self.font_family = font_family or config.DEFAULT_FONT_FAMILY
        self.setup_ui()
        self.load_data()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        self.bg_frame = QFrame(self)
        self.bg_frame.setObjectName("detailBgFrame")
        main_layout.addWidget(self.bg_frame)

        bg_layout = QVBoxLayout(self.bg_frame)
        bg_layout.setContentsMargins(10, 10, 10, 10)

        # 顶部栏
        top_bar = QHBoxLayout()
        title_label = QLabel("就诊详情")
        title_label.setFont(QFont(self.font_family, 16, QFont.Weight.Bold))
        top_bar.addWidget(title_label)
        top_bar.addStretch()
        self.close_btn = QPushButton("✖")
        self.close_btn.setFixedSize(25, 25)
        self.close_btn.clicked.connect(self.closeRequested.emit)
        top_bar.addWidget(self.close_btn)
        bg_layout.addLayout(top_bar)

        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        bg_layout.addWidget(self.info_label)

        file_label = QLabel("相关资料文件：")
        file_label.setFont(QFont(self.font_family, 10, QFont.Weight.Bold))
        bg_layout.addWidget(file_label)
        self.file_list = QListWidget()
        self.file_list.itemDoubleClicked.connect(self.open_file)
        bg_layout.addWidget(self.file_list)

        btn_layout = QHBoxLayout()
        self.edit_btn = QPushButton("编辑")
        self.delete_btn = QPushButton("删除就诊")
        self.edit_btn.clicked.connect(lambda: self.editRequested.emit(self.visit_id))
        self.delete_btn.clicked.connect(self.delete_visit)
        btn_layout.addStretch()
        btn_layout.addWidget(self.edit_btn)
        btn_layout.addWidget(self.delete_btn)
        bg_layout.addLayout(btn_layout)

    def load_data(self):
        data = self.db.get_visit_by_id(self.visit_id)
        if not data:
            self.info_label.setText("未找到该就诊记录")
            return
        info_text = (f"患者：{data['patient_name']}\n"
                     f"报告时间：{data['report_date']}\n"
                     f"诊断：{data['diagnosis']}\n"
                     f"医院：{data['hospital']}")
        self.info_label.setText(info_text)
        docs = self.db.get_documents_by_visit(self.visit_id)
        self.file_list.clear()
        for doc_id, doc_type, img_path, _, _ in docs:
            item = QListWidgetItem(f"{doc_type} - {os.path.basename(img_path)}")
            item.setData(Qt.UserRole, img_path)
            self.file_list.addItem(item)

    def open_file(self, item):
        img_path = item.data(Qt.UserRole)
        if not img_path or not os.path.exists(img_path):
            QMessageBox.warning(self, "文件丢失", f"文件不存在: {img_path}")
            return
        if sys.platform == "win32":
            os.startfile(img_path)
        elif sys.platform == "darwin":
            import subprocess
            subprocess.run(["open", img_path])
        else:
            import subprocess
            subprocess.run(["xdg-open", img_path])

    def delete_visit(self):
        reply = QMessageBox.question(self, "确认删除",
                                     "删除后将同时删除该就诊下所有文件，是否删除？",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.db.delete_visit(self.visit_id)
            QMessageBox.information(self, "已删除", "就诊记录已删除")
            self.deleteRequested.emit(self.visit_id)