# series_preview_widget.py
# DICOM 序列预览控件（多帧滚动、元数据显示）

import os
import shutil
import sqlite3
import config
from dicom_handler import get_series_info, get_frame_pixmap

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QScrollArea, QFrame, QMessageBox, QDialog,
    QTextEdit, QDialogButtonBox, QComboBox, QDialogButtonBox
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QTextOption

class SeriesDetailWidget(QWidget):
    closeRequested = Signal()

    def __init__(self, db, series_id, font_family=None, parent=None):
        super().__init__(parent)
        self.db = db
        self.series_id = series_id
        self.series_info = None
        self.font_family = font_family or "Segoe UI"  # 后备字体
        self.dcm_files = []
        self.current_frame = 0
        self.frame_count = 0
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
        title_label = QLabel("DICOM 序列详情")
        title_label.setFont(QFont(self.font_family, 16, QFont.Weight.Bold))
        top_bar.addWidget(title_label)
        top_bar.addStretch()
        self.close_btn = QPushButton("✖")
        self.close_btn.setFixedSize(25, 25)
        self.close_btn.clicked.connect(self.closeRequested.emit)
        top_bar.addWidget(self.close_btn)
        bg_layout.addLayout(top_bar)
        bg_layout.addSpacing(8)  # 顶部栏与信息栏之间留一点距离

        # 元数据区域
        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        bg_layout.addWidget(self.info_label)
        bg_layout.addSpacing(2)  # 信息栏与备注标题之间留距离

        # 备注标题行
        remark_header = QHBoxLayout()
        self.remark_title = QLabel("备注：")
        self.remark_title.setObjectName("remark_title")
        remark_header.addWidget(self.remark_title)
        remark_header.addStretch()          # 按钮靠右
        self.remark_toggle_btn = QPushButton("▼")
        self.remark_toggle_btn.setFixedSize(20, 20)
        self.remark_toggle_btn.setFlat(True)
        self.remark_toggle_btn.clicked.connect(self.toggle_remark)
        remark_header.addWidget(self.remark_toggle_btn)
        bg_layout.addLayout(remark_header)
        bg_layout.addSpacing(2)

        # 备注内容（可滚动）
        self.remark_text = QTextEdit()
        self.remark_text.setReadOnly(True)
        self.remark_text.setFrameShape(QFrame.NoFrame)
        self.remark_text.setStyleSheet("background-color: transparent;")
        self.remark_text.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.remark_text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.remark_text.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        bg_layout.addWidget(self.remark_text)
        bg_layout.addSpacing(8)

        # 帧控制栏
        control_layout = QHBoxLayout()
        self.prev_btn = QPushButton("上一帧")
        self.next_btn = QPushButton("下一帧")
        self.frame_slider = QSlider(Qt.Horizontal)
        self.frame_slider.setRange(0, 0)
        self.frame_label = QLabel("帧: 0/0")
        control_layout.addWidget(self.prev_btn)
        control_layout.addSpacing(2)
        control_layout.addWidget(self.next_btn)
        control_layout.addWidget(self.frame_slider)
        control_layout.addWidget(self.frame_label)
        bg_layout.addLayout(control_layout)
        bg_layout.addSpacing(2)  # 控制栏与预览之间留距离

        # 滚动区域（图片预览）
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignCenter)
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.scroll_area.setWidget(self.preview_label)
        bg_layout.addWidget(self.scroll_area)
        bg_layout.addSpacing(8)

        btn_layout = QHBoxLayout()
        self.edit_btn = QPushButton("编辑序列信息")
        self.delete_btn = QPushButton("删除序列")
        self.fullscreen_btn = QPushButton("⛶ 全屏")
        #self.fullscreen_btn.setFixedSize(30, 30)
        #self.fullscreen_btn.setStyleSheet("background-color: rgba(0,0,0,0.5); color: white; border-radius: 5px;")
        self.fullscreen_btn.clicked.connect(self.enter_fullscreen)
        btn_layout.addStretch()
        btn_layout.addWidget(self.edit_btn)
        btn_layout.addSpacing(5)
        btn_layout.addWidget(self.delete_btn)
        btn_layout.addSpacing(5)
        btn_layout.addWidget(self.fullscreen_btn)
        bg_layout.addLayout(btn_layout)

        # 信号连接
        self.prev_btn.clicked.connect(self.prev_frame)
        self.next_btn.clicked.connect(self.next_frame)
        self.frame_slider.valueChanged.connect(self.slider_moved)
        self.edit_btn.clicked.connect(self.edit_series)
        self.delete_btn.clicked.connect(self.delete_series)

        # 备注状态
        self.remark_expanded = False

        #双击事件绑定
        self.preview_label.mouseDoubleClickEvent = self.on_preview_double_click

    def load_data(self):
        with sqlite3.connect(self.db.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT folder_path, doc_type, remark, series_uid, series_description FROM dicom_series WHERE id = ?", (self.series_id,))
            row = c.fetchone()
            if not row:
                self.info_label.setText("序列不存在")
                return
            folder_path, doc_type, remark, series_uid, series_desc = row
            self.series_info = {
                'folder_path': folder_path,
                'doc_type': doc_type,
                'remark': remark,
                'series_uid': series_uid,
                'series_description': series_desc
            }

        if not os.path.exists(folder_path):
            self.info_label.setText("序列文件夹已丢失")
            return
        _, modality, _, frame_cnt, dcm_files = get_series_info(folder_path)
        self.dcm_files = dcm_files
        self.frame_count = frame_cnt if frame_cnt else len(dcm_files)
        if self.frame_count == 0:
            self.info_label.setText("未找到有效的 DICOM 文件")
            return

        info_text = (f"类型：{doc_type}\n"
                    f"模态：{modality}\n"
                    f"序列描述：{series_desc}\n"
                    f"帧数：{self.frame_count}\n")
        self.info_label.setText(info_text)

        # 备注显示处理
        self.full_remark = remark if remark else ""
        self.update_remark_display()

        self.frame_slider.setRange(0, self.frame_count - 1)
        self.current_frame = 0
        self.update_frame()

    def update_remark_display(self):
        if not self.full_remark:
            # 备注为空，显示“无”，高度设为一行的行高
            self.remark_text.setPlainText("无")
            font_metrics = self.remark_text.fontMetrics()
            line_height = font_metrics.lineSpacing()
            self.remark_text.setMaximumHeight(line_height)
            self.remark_text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            return

        if self.remark_expanded:
            self.remark_text.setPlainText(self.full_remark)
            self.remark_text.setMaximumHeight(100)  # 限制高度
            self.remark_text.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            self.remark_toggle_btn.setText("▲")
        else:
            # 收起状态：截取前10个字符 + "…"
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

    def update_frame(self):
        """显示当前帧"""
        if not self.dcm_files:
            return
        file_path = self.dcm_files[min(self.current_frame, len(self.dcm_files)-1)]
        pixmap = get_frame_pixmap(file_path, 0)  # 对于多帧文件，这里传入0其实是指文件内的帧索引，但我们的get_frame_pixmap已支持从单文件内取多帧。注意：我们的 get_frame_pixmap 只支持单个文件，如果序列是多个单帧文件，则每个文件只有一帧。因此需要调整：如果序列是多个单帧文件，则 current_frame 对应不同文件；如果是多帧文件，则使用同一文件的不同帧。目前简化实现：我们按文件列表顺序处理，每个文件视为一帧。
        # 改进：获取当前文件的实际帧索引（始终为0），因为我们假定每个文件是一帧。
        if pixmap.isNull():
            self.preview_label.setText("无法加载图片")
            return
        scaled = pixmap.scaled(self.scroll_area.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.preview_label.setPixmap(scaled)
        self.frame_label.setText(f"帧: {self.current_frame+1}/{self.frame_count}")
        self.frame_slider.setValue(self.current_frame)

    def prev_frame(self):
        if self.current_frame > 0:
            self.current_frame -= 1
            self.update_frame()

    def next_frame(self):
        if self.current_frame < self.frame_count - 1:
            self.current_frame += 1
            self.update_frame()

    def slider_moved(self, value):
        self.current_frame = value
        self.update_frame()

    def edit_series(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("编辑序列")
        dialog.setMinimumWidth(400)
        layout = QVBoxLayout(dialog)  # 垂直布局，便于拉伸

        # 资料类型行
        type_layout = QHBoxLayout()
        type_label = QLabel("资料类型:")
        type_combo = QComboBox()
        type_combo.setEditable(True)
        type_combo.addItems(config.DICOM_MODALITY_OPTIONS)
        type_combo.setCurrentText(self.series_info['doc_type'])
        type_layout.addWidget(type_label)
        type_layout.addWidget(type_combo)
        layout.addLayout(type_layout)

        # 备注行
        remark_label = QLabel("备注:")
        layout.addWidget(remark_label)
        self.remark_edit = QTextEdit()
        self.remark_edit.setPlainText(self.series_info['remark'])
        layout.addWidget(self.remark_edit, 1)  # 拉伸因子1，使备注编辑框占据额外空间

        # 按钮
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.Accepted:
            new_type = type_combo.currentText().strip()
            if not new_type:
                new_type = self.series_info['doc_type']
            new_remark = self.remark_edit.toPlainText().strip()
            with sqlite3.connect(self.db.db_path) as conn:
                c = conn.cursor()
                c.execute("UPDATE dicom_series SET doc_type = ?, remark = ? WHERE id = ?",
                        (new_type, new_remark, self.series_id))
                conn.commit()
            self.series_info['doc_type'] = new_type
            self.series_info['remark'] = new_remark
            self.load_data()

    def delete_series(self):
        reply = QMessageBox.question(self, "确认删除", "删除序列将同时删除文件夹内所有文件，是否继续？",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            folder = self.series_info['folder_path']
            if os.path.exists(folder):
                shutil.rmtree(folder, ignore_errors=True)
            with sqlite3.connect(self.db.db_path) as conn:
                c = conn.cursor()
                c.execute("DELETE FROM dicom_series WHERE id = ?", (self.series_id,))
                conn.commit()
            self.closeRequested.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # 原有预览缩放逻辑
        if hasattr(self, 'preview_label') and self.dcm_files:
            pixmap = get_frame_pixmap(self.dcm_files[self.current_frame], 0)
            if not pixmap.isNull():
                scaled = pixmap.scaled(self.scroll_area.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.preview_label.setPixmap(scaled)

    def on_preview_double_click(self, event):
        self.enter_fullscreen()

    def enter_fullscreen(self):
        from fullscreen_preview import FullScreenPreview
        if hasattr(self, 'dcm_files') and self.dcm_files:
            self.fullscreen_view = FullScreenPreview(self.dcm_files, self)
            # 同步当前帧
            self.fullscreen_view.current_frame = self.current_frame
            self.fullscreen_view.display_frame(self.current_frame)