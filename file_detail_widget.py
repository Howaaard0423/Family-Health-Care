# file_detail_widget.py
# 右侧文件详情页面，支持图片预览和普通文件信息

import os
import config
import shutil
import sqlite3
from pathlib import Path
from datetime import datetime

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QScrollArea, QStackedWidget, QTextEdit, QMessageBox, QFileDialog, QCheckBox
)
from PySide6.QtCore import Qt, Signal, QUrl
from PySide6.QtGui import QFont, QPixmap, QDesktopServices, QTextOption
from file_info_utils import is_image_file, get_file_icon_char, get_file_size_str, get_mime_type

class FileDetailWidget(QWidget):
    closeRequested = Signal()
    editRequested = Signal(int, str, str, str)   # doc_id, doc_type, file_path, remark

    def __init__(self, db, doc_id, file_path, doc_type, remark, main_window, parent=None, font_family=None):
        super().__init__(parent)
        self.db = db
        self.doc_id = doc_id
        self.file_path = file_path
        self.doc_type = doc_type
        self.remark = remark
        self.main_window = main_window
        self.font_family = font_family or config.DEFAULT_FONT_FAMILY
        self.is_text_file = file_path.lower().endswith('.txt')
        self.file_type = 'image' if is_image_file(file_path) else 'document'
        if self.is_text_file:
            self.file_type = 'text'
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
        bg_layout.setSpacing(0)

        # 顶部栏
        top_bar = QHBoxLayout()
        title_label = QLabel("文件详情")
        title_label.setFont(QFont(self.font_family, 16, QFont.Weight.Bold))
        top_bar.addWidget(title_label)
        top_bar.addStretch()
        self.close_btn = QPushButton("✖")
        self.close_btn.setFixedSize(25, 25)
        self.close_btn.clicked.connect(lambda: self.closeRequested.emit())
        top_bar.addWidget(self.close_btn)
        bg_layout.addLayout(top_bar)
        bg_layout.addSpacing(8)

        # 资料类型行
        self.type_label = QLabel()
        self.type_label.setWordWrap(True)
        bg_layout.addWidget(self.type_label)
        self.type_label.setObjectName("type_label")
        bg_layout.addSpacing(2)

        # 备注区域
        remark_header = QHBoxLayout()
        self.remark_title = QLabel("备注：")
        self.remark_title.setObjectName("remark_title")
        remark_header.addWidget(self.remark_title)
        remark_header.addStretch()
        self.remark_toggle_btn = QPushButton("▼")
        self.remark_toggle_btn.setFixedSize(20, 20)
        self.remark_toggle_btn.setFlat(True)
        self.remark_toggle_btn.clicked.connect(self.toggle_remark)
        remark_header.addWidget(self.remark_toggle_btn)
        bg_layout.addLayout(remark_header)
        bg_layout.addSpacing(2)

        self.remark_text = QTextEdit()
        self.remark_text.setReadOnly(True)
        self.remark_text.setFrameShape(QFrame.NoFrame)
        self.remark_text.setStyleSheet("background-color: transparent;")
        self.remark_text.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.remark_text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.remark_text.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        bg_layout.addWidget(self.remark_text)
        bg_layout.addSpacing(8)

        # 内容栈：图片预览 / 普通文件信息
        self.stacked_widget = QStackedWidget()
        bg_layout.addWidget(self.stacked_widget)
        bg_layout.addSpacing(8)

        # 页面0：图片预览（使用 scroll_area）
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignCenter)
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.scroll_area.setWidget(self.preview_label)
        self.stacked_widget.addWidget(self.scroll_area)

        # 页面1：普通文件信息
        self.file_info_widget = QWidget()
        file_info_layout = QVBoxLayout(self.file_info_widget)
        file_info_layout.setAlignment(Qt.AlignCenter)
        self.file_icon_label = QLabel()
        self.file_icon_label.setAlignment(Qt.AlignCenter)
        file_info_layout.addWidget(self.file_icon_label)
        self.file_name_label = QLabel()
        self.file_name_label.setWordWrap(True)
        self.file_name_label.setAlignment(Qt.AlignCenter)
        file_info_layout.addWidget(self.file_name_label)
        self.file_size_label = QLabel()
        self.file_size_label.setAlignment(Qt.AlignCenter)
        file_info_layout.addWidget(self.file_size_label)
        self.file_mime_label = QLabel()
        self.file_mime_label.setAlignment(Qt.AlignCenter)
        file_info_layout.addWidget(self.file_mime_label)
        self.open_file_btn = QPushButton("在外部程序中打开")
        self.open_file_btn.clicked.connect(self.open_external)
        file_info_layout.addWidget(self.open_file_btn)
        self.stacked_widget.addWidget(self.file_info_widget)

        # 页面2：文本文件预览
        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setFrameShape(QFrame.NoFrame)
        self.text_edit.setStyleSheet("background-color: transparent;")
        self.text_edit.setLineWrapMode(QTextEdit.WidgetWidth)
        self.stacked_widget.addWidget(self.text_edit)

        # 底部按钮
        btn_layout = QHBoxLayout()
        self.edit_btn = QPushButton("编辑")
        self.edit_btn.clicked.connect(self.on_edit)
        self.fullscreen_btn = QPushButton("⛶ 全屏")
        self.fullscreen_btn.clicked.connect(self.enter_fullscreen)
        btn_layout.addStretch()
        btn_layout.addWidget(self.edit_btn)
        btn_layout.addSpacing(5)
        btn_layout.addWidget(self.fullscreen_btn)
        bg_layout.addLayout(btn_layout)

        self.remark_expanded = False
        self.preview_label.mouseDoubleClickEvent = self.on_preview_double_click

    def load_data(self):
        self.type_label.setText(f"资料类型：{self.doc_type}")
        self.full_remark = self.remark if self.remark else ""
        self.update_remark_display()

        if self.is_text_file:
            self.stacked_widget.setCurrentIndex(2)
            self.fullscreen_btn.setVisible(False)
            self.display_text_content()
        elif self.file_type == 'image':
            self.stacked_widget.setCurrentIndex(0)
            self.fullscreen_btn.setVisible(True)
            if not os.path.exists(self.file_path):
                self.show_missing_preview()
                if not self.main_window.suppress_missing_warning:
                    self.show_missing_file_dialog()
            else:
                self.load_preview()
        else:
            self.stacked_widget.setCurrentIndex(1)
            self.fullscreen_btn.setVisible(False)
            self.display_file_info()
            if not os.path.exists(self.file_path) and not self.main_window.suppress_missing_warning:
                self.show_missing_file_dialog()

    def display_text_content(self):
        if not os.path.exists(self.file_path):
            self.text_edit.setPlainText("文件不存在或已被移动")
            return
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            self.text_edit.setPlainText(content)
        except Exception as e:
            self.text_edit.setPlainText(f"无法读取文件: {str(e)}")

    def update_remark_display(self):
        if not self.full_remark:
            self.remark_text.setPlainText("无")
            font_metrics = self.remark_text.fontMetrics()
            line_height = font_metrics.lineSpacing()
            self.remark_text.setMaximumHeight(line_height)
            self.remark_text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            return

        if self.remark_expanded:
            self.remark_text.setPlainText(self.full_remark)
            self.remark_text.setMaximumHeight(100)
            self.remark_text.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            self.remark_toggle_btn.setText("▲")
        else:
            if len(self.full_remark) > 10:
                truncated = self.full_remark[:10] + "…"
            else:
                truncated = self.full_remark
            self.remark_text.setPlainText(truncated)
            font_metrics = self.remark_text.fontMetrics()
            line_height = font_metrics.lineSpacing()
            two_line_height = line_height * 2
            self.remark_text.setMaximumHeight(two_line_height)
            self.remark_text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.remark_toggle_btn.setText("▼")

    def toggle_remark(self):
        self.remark_expanded = not self.remark_expanded
        self.update_remark_display()

    def load_preview(self):
        pixmap = QPixmap(self.file_path)
        if not pixmap.isNull():
            scaled = pixmap.scaled(self.scroll_area.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.preview_label.setPixmap(scaled)
            self.preview_label.resize(scaled.size())
        else:
            self.preview_label.setText("无法加载图片")

    def show_missing_preview(self):
        self.preview_label.setText("文件缺失")

    def show_missing_file_dialog(self):
        msg_box = QMessageBox(self.main_window)
        msg_box.setWindowTitle("文件缺失")
        msg_box.setText(f"对应文件已缺失：\n{os.path.basename(self.file_path)}\n是否选择替换文件？")
        msg_box.setIcon(QMessageBox.Warning)
        check_box = QCheckBox("本次不再提醒")
        msg_box.setCheckBox(check_box)
        replace_btn = msg_box.addButton("确定", QMessageBox.AcceptRole)
        cancel_btn = msg_box.addButton("取消", QMessageBox.RejectRole)
        msg_box.setDefaultButton(replace_btn)

        def on_replace():
            if check_box.isChecked():
                self.main_window.suppress_missing_warning = True
            msg_box.close()
            self.replace_missing_file()

        def on_cancel():
            if check_box.isChecked():
                self.main_window.suppress_missing_warning = True
            msg_box.close()
            self.show_missing_preview()

        replace_btn.clicked.disconnect()
        cancel_btn.clicked.disconnect()
        replace_btn.clicked.connect(on_replace)
        cancel_btn.clicked.connect(on_cancel)

        msg_box.open()

    def replace_missing_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self.main_window, "选择新文件", "",
            config.ALL_FILES_COMBINED
        )
        if not file_path:
            if self.file_type == 'image':
                self.show_missing_preview()
            else:
                self.display_file_info()
            return

        try:
            visit_id = self.db.get_visit_id_by_document(self.doc_id)
            if visit_id is None:
                QMessageBox.warning(self, "错误", "无法获取文档关联的就诊信息")
                return
            #print(f"[DEBUG] 文档 {self.doc_id} 关联的 visit_id = {visit_id}")
                
            # 可选：让用户确认目标就诊是否正确
            reply = QMessageBox.question(self, "确认就诊",
                                        f"文档 {self.doc_id} 关联的就诊 ID 为 {visit_id}\n"
                                        f"文件将被归入就诊 ID {visit_id} 的文件夹，是否继续？",
                                        QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.No:
                return

            patient_name = self.db.get_patient_name_by_visit(visit_id)
            #print(f"[DEBUG] 患者名: {patient_name}")

            target_dir = self.db.get_visit_patient_folder(self.db.db_path, visit_id)
            #print(f"[DEBUG] 目标目录: {target_dir}")
            target_dir.mkdir(parents=True, exist_ok=True)
            orig_path = Path(file_path)
            new_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{orig_path.name}"
            new_path = target_dir / new_filename
            shutil.copy2(orig_path, new_path)
            
            # 更新数据库
            self.db.update_document_image(self.doc_id, str(new_path))
            
            # 验证数据库更新
            with sqlite3.connect(self.db.db_path) as conn:
                c = conn.cursor()
                c.execute("SELECT image_path FROM documents WHERE id = ?", (self.doc_id,))
                db_path = c.fetchone()[0]
                #print(f"[DEBUG] 数据库中的新路径: {db_path}")
                if db_path != str(new_path):
                    print("[WARN] 数据库路径未正确更新！")
            
            self.file_path = str(new_path)
            self.is_text_file = self.file_path.lower().endswith('.txt')
            self.file_type = 'image' if is_image_file(self.file_path) else 'document'
            
            # 刷新当前显示
            if self.is_text_file:
                self.stacked_widget.setCurrentIndex(2)
                self.fullscreen_btn.setVisible(False)
                self.display_text_content()
            elif self.file_type == 'image':
                self.stacked_widget.setCurrentIndex(0)
                self.fullscreen_btn.setVisible(True)
                self.load_preview()
            else:
                self.stacked_widget.setCurrentIndex(1)
                self.fullscreen_btn.setVisible(False)
                self.display_file_info()
            # 关键：刷新树形视图，更新树节点中存储的文件路径
            self.main_window.refresh_tree()
            QMessageBox.information(self, "成功", "文件已替换")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"复制文件失败: {str(e)}")
            if self.file_type == 'image':
                self.show_missing_preview()
            else:
                self.display_file_info()

    def display_file_info(self):
        if not os.path.exists(self.file_path):
            self.file_name_label.setText("文件不存在或已被移动")
            self.file_size_label.setText("")
            self.file_mime_label.setText("")
            self.file_icon_label.setText("❌")
            self.open_file_btn.setEnabled(False)
            return
        icon_char = get_file_icon_char(self.file_path)
        self.file_icon_label.setText(f"<span style='font-size:48px;'>{icon_char}</span>")
        self.file_name_label.setText(f"文件名：{os.path.basename(self.file_path)}")
        self.file_size_label.setText(f"大小：{get_file_size_str(self.file_path)}")
        self.file_mime_label.setText(f"类型：{get_mime_type(self.file_path)}")
        self.open_file_btn.setEnabled(True)

    def open_external(self):
        if os.path.exists(self.file_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.file_path))
        else:
            QMessageBox.warning(self, "文件不存在", "该文件已丢失，无法打开。")

    def on_edit(self):
        self.editRequested.emit(self.doc_id, self.doc_type, self.file_path, self.remark)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.file_type == 'image' and hasattr(self, 'preview_label') and os.path.exists(self.file_path):
            pixmap = QPixmap(self.file_path)
            if not pixmap.isNull():
                scaled = pixmap.scaled(self.scroll_area.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.preview_label.setPixmap(scaled)

    def on_preview_double_click(self, event):
        self.enter_fullscreen()

    def enter_fullscreen(self):
        if self.file_type != 'image':
            return
        from fullscreen_preview import FullScreenPreview
        if os.path.exists(self.file_path):
            self.fullscreen_view = FullScreenPreview(self.file_path, self)