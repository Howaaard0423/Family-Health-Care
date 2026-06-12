# fullscreen_preview.py

import os
from dicom_handler import get_frame_pixmap

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QKeyEvent

class FullScreenPreview(QWidget):
    """全屏预览窗口，顶部按钮和底部控制栏始终显示，悬浮于内容上方"""
    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet("background-color: black;")
        self.is_dicom = isinstance(source, list)
        self.current_frame = 0
        self.dcm_files = source if self.is_dicom else None
        self.source_path = source if isinstance(source, str) else None
        self.setup_ui()
        if self.is_dicom:
            self.display_frame(0)
        elif self.source_path and os.path.exists(self.source_path):
            # 从原始文件加载全尺寸图片
            pixmap = QPixmap(self.source_path)
            self.display_pixmap(pixmap)
        else:
            self.image_label.setText("无法加载图片")
        self.showFullScreen()

    def setup_ui(self):
        # 主布局：不使用布局管理器，让滚动区域充满窗口，按钮浮动
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignCenter)
        self.scroll_area.setStyleSheet("background-color: black; border: none;")
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.scroll_area.setWidget(self.image_label)
        self.scroll_area.setGeometry(0, 0, self.width(), self.height())
        self.scroll_area.raise_()   # 确保滚动区域置于底层

        # 顶部退出按钮（浮动）
        self.exit_btn = QPushButton("⛶ 退出全屏 (ESC)", self)
        self.exit_btn.setStyleSheet("background-color: rgba(0,0,0,0.6); color: white; border-radius: 5px; padding: 5px;")
        self.exit_btn.setFixedHeight(40)
        self.exit_btn.clicked.connect(self.close)
        # 调整按钮宽度以适应文本
        self.exit_btn.adjustSize()

        # DICOM 控制栏（仅当序列时）
        if self.is_dicom:
            self.control_bar = QWidget(self)
            self.control_bar.setStyleSheet("background-color: rgba(0,0,0,0.6); border-radius: 5px")
            self.control_bar.setFixedHeight(50)
            ctrl_layout = QHBoxLayout(self.control_bar)
            ctrl_layout.setContentsMargins(10, 0, 10, 0)
            self.prev_btn = QPushButton("上一帧")
            self.prev_btn.setStyleSheet("color: white; background: transparent;")
            self.prev_btn.clicked.connect(self.prev_frame)
            self.next_btn = QPushButton("下一帧")
            self.next_btn.setStyleSheet("color: white; background: transparent;")
            self.next_btn.clicked.connect(self.next_frame)
            self.frame_slider = QSlider(Qt.Horizontal)
            if self.dcm_files:
                self.frame_slider.setRange(0, len(self.dcm_files) - 1)
            self.frame_slider.setFixedWidth(300)
            self.frame_slider.valueChanged.connect(self.slider_moved)
            self.frame_slider.setStyleSheet("background: transparent")
            self.frame_label = QLabel("帧: 0/0")
            self.frame_label.setStyleSheet("color: white; background: transparent")
            ctrl_layout.addWidget(self.prev_btn)
            ctrl_layout.addWidget(self.next_btn)
            ctrl_layout.addWidget(self.frame_slider)
            ctrl_layout.addWidget(self.frame_label)
            self.control_bar.setLayout(ctrl_layout)
            self.control_bar.setVisible(True)
        else:
            self.control_bar = None

        # 调整位置（需在窗口显示后调用）
        self.adjust_controls_position()

    def resizeEvent(self, event):
        # 调整滚动区域大小
        self.scroll_area.setGeometry(0, 0, self.width(), self.height())
        self.adjust_controls_position()
        # 重新缩放内容
        self.update_content_size()
        super().resizeEvent(event)

    def adjust_controls_position(self):
        """将退出按钮放在右上角，控制栏放在底部居中"""
        btn_width = self.exit_btn.width()
        btn_height = self.exit_btn.height()
        x = self.width() - btn_width - 20
        y = 20
        self.exit_btn.move(x, y)

        if self.control_bar:
            bar_width = self.control_bar.width()
            bar_height = self.control_bar.height()
            x = (self.width() - bar_width) // 2
            y = self.height() - bar_height - 20
            self.control_bar.move(x, y)

    def update_content_size(self):
        """根据当前窗口大小缩放已有的 pixmap"""
        if not hasattr(self, 'current_pixmap') or self.current_pixmap is None:
            return
        scaled = self.current_pixmap.scaled(self.scroll_area.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_label.setPixmap(scaled)
        # 调整标签大小以居中显示（可选）
        self.image_label.resize(scaled.size())

    def display_pixmap(self, pixmap):
        self.current_pixmap = pixmap
        self.image_label.setPixmap(pixmap)
        self.update_content_size()

    def display_frame(self, index):
        if not self.dcm_files or index < 0 or index >= len(self.dcm_files):
            return
        pixmap = get_frame_pixmap(self.dcm_files[index], 0)
        if not pixmap.isNull():
            self.current_pixmap = pixmap
            self.image_label.setPixmap(pixmap)
            self.update_content_size()
        else:
            self.image_label.setText("无法加载帧")
        if self.control_bar:
            self.frame_label.setText(f"帧: {index+1}/{len(self.dcm_files)}")
            self.frame_slider.setValue(index)

    def prev_frame(self):
        if self.current_frame > 0:
            self.current_frame -= 1
            self.display_frame(self.current_frame)

    def next_frame(self):
        if self.current_frame < len(self.dcm_files)-1:
            self.current_frame += 1
            self.display_frame(self.current_frame)

    def slider_moved(self, value):
        self.current_frame = value
        self.display_frame(self.current_frame)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key_Escape:
            self.close()
        elif self.is_dicom:
            if event.key() == Qt.Key_Left:
                self.prev_frame()
            elif event.key() == Qt.Key_Right:
                self.next_frame()
        super().keyPressEvent(event)