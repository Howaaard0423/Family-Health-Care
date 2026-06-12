# theme_manager.py
# 主题管理器，支持纯色主题、自定义背景图、亮/暗模式，菜单动态切换
# 纯色主题下右侧详情页背景面板透明，自定义背景模式下为半透明圆角

import config
import os

from PySide6.QtWidgets import QFileDialog
from PySide6.QtGui import QAction, QPixmap, QPalette, QBrush
from PySide6.QtCore import Qt, QTimer, QSettings

class ThemeManager:
    """主题管理器，管理纯色主题和自定义背景图"""

    # ---------- 纯色主题样式表 ----------
    # 注意：纯色主题下，右侧详情页背景面板 QFrame#detailBgFrame 无特殊背景
    SOLID_THEMES = {
        "light": """
            QWidget {
                background-color: #f5f5f5;
                color: #000000;
            }
            QMenuBar {
                border-bottom: 1px solid #cccccc;
                background-color: #f0f0f0;
            }
            QMenuBar::item:selected {
                background-color: #d9d9d9;
            }
            QMenu {
                background-color: #f0f0f0;
                color: black;
            }
            QMenu::item:selected {
                background-color: #d9d9d9;
            }
            QTreeView {
                background-color: white;
                alternate-background-color: #f0f0f0;
                border: 1px solid #cccccc;
                border-radius: 5px;
            }
            QTreeView::item:hover {
                background-color: #d9d9d9;
            }
            QTreeView::item:selected {
                background-color: #4a90e2;
                color: white;
            }
            QTreeView::item:selected:!focus {
                background-color: #b0b0b0;
                color: black;
            }
            QPushButton {
                background-color: #e0e0e0;
                border: 1px solid #cccccc;
                padding: 5px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #d0d0d0;
            }
            QLineEdit {
                background-color: white;
                border: 1px solid #cccccc;
                padding: 4px;
                border-radius: 4px;
            }
            QLabel {
                background-color: transparent;
            }
            QListWidget {
                background-color: white;
                alternate-background-color: #fafafa;
                border-radius: 5px;
            }
            QScrollArea {
                background-color: white;
                border: 1px solid #cccccc;
                border-radius: 5px;
            }
            QDialog {
                background-color: #f5f5f5;
            }
            /* 下拉框样式 */
            QComboBox {
                background-color: white;
                color: black;
                border: 1px solid #cccccc;
                padding: 4px;
                border-radius: 3px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;  /* 去掉默认箭头，可替换为自定义图标 */
            }
            QComboBox QAbstractItemView {
                background-color: white;
                color: black;
                selection-background-color: #4a90e2;
                selection-color: white;
            }
            /* 标签页按钮样式 */
            QTabWidget::pane {
                border: 1px solid #cccccc;
                background-color: transparent;
            }
            QTabBar::tab {
                background-color: #e0e0e0;
                color: #000000;
                padding: 6px 12px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background-color: #4a90e2;
                color: white;
            }
            QTabBar::tab:hover:!selected {
                background-color: #d0d0d0;
            }
            /* 纯色主题下，右侧详情页背景面板无特殊背景（透明） */
            QFrame#detailBgFrame {
                background-color: transparent;
                border: none;
            }
            QFrame#detailBgFrame QLabel,
            QFrame#detailBgFrame QListWidget,
            QFrame#detailBgFrame QPushButton,
            QFrame#detailBgFrame QScrollArea {
                background-color: transparent;
            }
        """,
        "dark": """
            QWidget {
                background-color: #2b2b2b;
                color: #ffffff;
            }
            QMenuBar {
                border-bottom: 1px solid #4d4d4d;
                background-color: #3c3c3c;
            }
            QMenuBar::item:selected {
                background-color: #4a4a4a;
            }
            QMenu {
                background-color: #3c3c3c;
                color: #ffffff;
            }
            QMenu::item:selected {
                background-color: #4a4a4a;
            }
            QTreeView {
                background-color: #3c3c3c;
                alternate-background-color: #2e2e2e;
                border: 1px solid #4d4d4d;
                border-radius: 5px;
            }
            QTreeView::item:hover {
                background-color: #4a4a4a;
            }
            QTreeView::item:selected {
                background-color: #2a6ebb;
                color: white;
            }
            QTreeView::item:selected:!focus {
                background-color: #555555;
                color: #e0e0e0;
            }
            QPushButton {
                background-color: #5a5a5a;
                border: 1px solid #6e6e6e;
                color: white;
                padding: 5px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #6e6e6e;
            }
            QLineEdit {
                background-color: #3c3c3c;
                border: 1px solid #4d4d4d;
                color: white;
                padding: 4px;
                border-radius: 4px;
            }
            QLabel {
                background-color: transparent;
            }
            QListWidget {
                background-color: #3c3c3c;
                alternate-background-color: #333333;
                border-radius: 5px;
            }
            QScrollArea {
                background-color: #2b2b2b;
                border: 1px solid #4d4d4d;
                border-radius: 5px;
            }
            QDialog {
                background-color: #2b2b2b;
            }
            /* 下拉框样式 */
            QComboBox {
                background-color: #3c3c3c;
                color: white;
                border: 1px solid #4d4d4d;
                padding: 4px;
                border-radius: 3px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
            }
            QComboBox QAbstractItemView {
                background-color: #3c3c3c;
                color: white;
                selection-background-color: #2a6ebb;
                selection-color: white;
            }
            /* 标签页按钮样式 */
            QTabWidget::pane {
                border: 1px solid #4d4d4d;
                background-color: transparent;
            }
            QTabBar::tab {
                background-color: #5a5a5a;
                color: #ffffff;
                padding: 6px 12px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background-color: #2a6ebb;
                color: white;
            }
            QTabBar::tab:hover:!selected {
                background-color: #6e6e6e;
            }
            QFrame#detailBgFrame {
                background-color: transparent;
                border: none;
            }
            QFrame#detailBgFrame QLabel,
            QFrame#detailBgFrame QListWidget,
            QFrame#detailBgFrame QPushButton,
            QFrame#detailBgFrame QScrollArea {
                background-color: transparent;
            }
        """,
        "blue": """
            QWidget {
                background-color: #e8f0fe;
                color: #1a3c6e;
            }
            QMenuBar {
                border-bottom: 1px solid #7ba0c0;
                background-color: #e8f0fe;
            }
            QMenuBar::item:selected {
                background-color: #cce0ff;
            }
            QMenu {
                background-color: #e8f0fe;
                color: #1a3c6e;
            }
            QMenu::item:selected {
                background-color: #cce0ff;
            }
            QTreeView {
                background-color: #ffffff;
                alternate-background-color: #f0f6ff;
                border: 1px solid #7ba0c0;
                border-radius: 5px;
            }
            QTreeView::item:hover {
                background-color: #cce0ff;
            }
            QTreeView::item:selected {
                background-color: #337ab7;
                color: white;
            }
            QTreeView::item:selected:!focus {
                background-color: #b0c4de;
                color: #1a3c6e;
            }
            QPushButton {
                background-color: #cce0ff;
                border: 1px solid #7ba0c0;
                padding: 5px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #b3d0ff;
            }
            QLineEdit {
                background-color: #ffffff;
                border: 1px solid #7ba0c0;
                padding: 4px;
                border-radius: 4px;
            }
            QLabel {
                background-color: transparent;
            }
            QListWidget {
                background-color: #ffffff;
                alternate-background-color: #f0f6ff;
                border-radius: 5px;
            }
            QScrollArea {
                background-color: #e8f0fe;
                border: 1px solid #7ba0c0;
                border-radius: 5px;
            }
            QDialog {
                background-color: #e8f0fe;
            }
            /* 下拉框样式 */
            QComboBox {
                background-color: #ffffff;
                color: #1a3c6e;
                border: 1px solid #7ba0c0;
                padding: 4px;
                border-radius: 3px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
            }
            QComboBox QAbstractItemView {
                background-color: #ffffff;
                color: #1a3c6e;
                selection-background-color: #cce0ff;
                selection-color: #1a3c6e;
            }
            /* 标签页按钮样式 */
            QTabWidget::pane {
                border: 1px solid #7ba0c0;
                background-color: transparent;
            }
            QTabBar::tab {
                background-color: #cce0ff;
                color: #1a3c6e;
                padding: 6px 12px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background-color: #337ab7;
                color: white;
            }
            QTabBar::tab:hover:!selected {
                background-color: #b3d0ff;
            }
            QFrame#detailBgFrame {
                background-color: transparent;
                border: none;
            }
            QFrame#detailBgFrame QLabel,
            QFrame#detailBgFrame QListWidget,
            QFrame#detailBgFrame QPushButton,
            QFrame#detailBgFrame QScrollArea {
                background-color: transparent;
            }
        """
    }

        # ---------- 自定义背景模式样式表 ----------
    # 自定义背景模式下，右侧详情页背景面板使用半透明圆角背景
    BG_BASE_STYLE_LIGHT = """
        QWidget {
            background-color: transparent;
            color: #000000;
        }
        QMenuBar {
            background-color: #f0f0f0;
            border-bottom: 1px solid #cccccc;
        }
        QMenuBar::item:selected {
            background-color: #d9d9d9;
        }
        QMenu {
            background-color: #f0f0f0;
            color: black;
        }
        QMenu::item:selected {
            background-color: #d9d9d9;
        }
        QTreeView {
            background-color: rgba(255, 255, 255, 0.85);
            alternate-background-color: rgba(240, 240, 240, 0.9);
            border: 1px solid rgba(204, 204, 204, 0.8);
            border-radius: 5px;
        }
        QTreeView::item:hover {
            background-color: rgba(217, 217, 217, 0.7);
        }
        QTreeView::item:selected {
            background-color: rgba(74, 144, 226, 0.8);
            color: white;
        }
        QTreeView::item:selected:!focus {
            background-color: rgba(176, 176, 176, 0.8);
            color: black;
        }
        QPushButton {
            background-color: rgba(224, 224, 224, 0.8);
            border: 1px solid rgba(204, 204, 204, 0.8);
            padding: 5px;
            border-radius: 5px;
        }
        QPushButton:hover {
            background-color: rgba(208, 208, 208, 0.9);
        }
        QLineEdit {
            background-color: rgba(255, 255, 255, 0.9);
            border: 1px solid rgba(204, 204, 204, 0.8);
            padding: 4px;
            border-radius: 4px;
        }
        QLabel {
            background-color: transparent;
        }
        QListWidget {
            background-color: rgba(255, 255, 255, 0.85);
            alternate-background-color: rgba(250, 250, 250, 0.9);
            border-radius: 5px;
        }
        QScrollArea {
            background-color: rgba(255, 255, 255, 0.7);
            border: 1px solid rgba(204, 204, 204, 0.8);
            border-radius: 5px;
        }
        QDialog {
            background-color: rgba(245, 245, 245, 0.9);
        }
        QComboBox {
            background-color: rgba(255, 255, 255, 0.75);
            border: 1px solid rgba(204, 204, 204, 0.8);
            padding: 4px;
            border-radius: 3px;
        }
        QComboBox::drop-down {
            border: none;
        }
        QComboBox::down-arrow {
            image: none;
        }
        QComboBox QAbstractItemView {
            background-color: rgba(255, 255, 255, 0.75);
            color: black;
            selection-background-color: rgba(220, 220, 220, 0.8);
            selection-color: black;
        }
        /* 日期选择器日历控件背景白色 */
        QDateEdit QCalendarWidget {
            background-color: white;
            color: black;
        }
        QDateEdit QCalendarWidget QToolButton {
            background-color: transparent;
            color: black;
        }
        QDateEdit QCalendarWidget QMenu {
            background-color: white;
            color: black;
        }
        QDateEdit QCalendarWidget QSpinBox {
            background-color: white;
            color: black;
            selection-background-color: #4a90e2;
        }
        /* 自定义背景亮色模式下，右侧详情页背景面板半透明白色圆角 */
        QFrame#detailBgFrame {
            background-color: rgba(255, 255, 255, 0.75);
            border-radius: 12px;
        }
        QFrame#detailBgFrame QLabel,
        QFrame#detailBgFrame QListWidget,
        QFrame#detailBgFrame QPushButton,
        QFrame#detailBgFrame QScrollArea {
            background-color: transparent;
        }
        QFrame#detailBgFrame QListWidget {
            border: 1px solid rgba(204, 204, 204, 0.6);
        }
    """

    BG_BASE_STYLE_DARK = """
        QWidget {
            background-color: transparent;
            color: #ffffff;
        }
        QMenuBar {
            background-color: #3c3c3c;
            border-bottom: 1px solid #4d4d4d;
        }
        QMenuBar::item:selected {
            background-color: #4a4a4a;
        }
        QMenu {
            background-color: #3c3c3c;
            color: white;
        }
        QMenu::item:selected {
            background-color: #4a4a4a;
        }
        QTreeView {
            background-color: rgba(60, 60, 60, 0.85);
            alternate-background-color: rgba(46, 46, 46, 0.9);
            border: 1px solid rgba(77, 77, 77, 0.8);
            border-radius: 5px;
        }
        QTreeView::item:hover {
            background-color: rgba(74, 74, 74, 0.8);
        }
        QTreeView::item:selected {
            background-color: rgba(42, 110, 187, 0.8);
            color: white;
        }
        QTreeView::item:selected:!focus {
            background-color: rgba(85, 85, 85, 0.8);
            color: #e0e0e0;
        }
        QPushButton {
            background-color: rgba(90, 90, 90, 0.8);
            border: 1px solid rgba(110, 110, 110, 0.8);
            color: white;
            padding: 5px;
            border-radius: 5px;
        }
        QPushButton:hover {
            background-color: rgba(110, 110, 110, 0.9);
        }
        QLineEdit {
            background-color: rgba(60, 60, 60, 0.9);
            border: 1px solid rgba(77, 77, 77, 0.8);
            color: white;
            padding: 4px;
            border-radius: 4px;
        }
        QLabel {
            background-color: transparent;
        }
        QListWidget {
            background-color: rgba(60, 60, 60, 0.85);
            alternate-background-color: rgba(51, 51, 51, 0.9);
            border-radius: 5px;
        }
        QScrollArea {
            background-color: rgba(43, 43, 43, 0.7);
            border: 1px solid rgba(77, 77, 77, 0.8);
            border-radius: 5px;
        }
        QDialog {
            background-color: rgba(60, 60, 60, 0.85);
        }
        QComboBox {
            background-color: rgba(60, 60, 60, 0.75);
            border: 1px solid rgba(77, 77, 77, 0.8);
            padding: 4px;
            border-radius: 3px;
        }
        QComboBox::drop-down {
            border: none;
        }
        QComboBox::down-arrow {
            image: none;
        }
        QComboBox QAbstractItemView {
            background-color: rgba(60, 60, 60, 0.75);
            color: white;
            selection-background-color: rgba(42, 110, 187, 0.8);
            selection-color: white;
        }
        /* 自定义背景暗色模式下，右侧详情页背景面板半透明黑色圆角 */
        QFrame#detailBgFrame {
            background-color: rgba(43, 43, 43, 0.75);
            border-radius: 12px;
        }
        QFrame#detailBgFrame QLabel,
        QFrame#detailBgFrame QListWidget,
        QFrame#detailBgFrame QPushButton,
        QFrame#detailBgFrame QScrollArea {
            background-color: transparent;
        }
        QFrame#detailBgFrame QListWidget {
            border: 1px solid rgba(77, 77, 77, 0.6);
        }
    """

        # ---------- 初始化与设置持久化 ----------
    def __init__(self, main_window):
        self.main_window = main_window
        self.custom_bg_mode = False
        self.bg_image_path = None
        self.bg_pixmap = None
        self.current_dark_mode = False
        self.current_solid_theme = "light"   # 记录上次使用的纯色主题
        self.settings = QSettings(config.ORG_NAME, config.APP_NAME)
        self.load_settings()
        QTimer.singleShot(100, self.apply_initial_theme)

    def apply_initial_theme(self):
        """根据加载的设置应用初始主题"""
        if self.custom_bg_mode and self.bg_image_path and os.path.exists(self.bg_image_path):
            self.apply_custom_bg(self.bg_image_path, self.current_dark_mode)
        else:
            self.apply_solid_theme(self.current_solid_theme)

    def load_settings(self):
        """从 QSettings 加载自定义背景和纯色主题"""
        path = self.settings.value("custom_bg/path", "", type=str)
        dark_mode = self.settings.value("custom_bg/dark_mode", False, type=bool)
        if path and os.path.exists(path):
            self.custom_bg_mode = True
            self.bg_image_path = path
            self.current_dark_mode = dark_mode
        else:
            self.current_solid_theme = self.settings.value("solid_theme/name", "light", type=str)
            if self.current_solid_theme not in self.SOLID_THEMES:
                self.current_solid_theme = "light"

    def save_settings(self):
        """保存当前设置到 QSettings"""
        if self.custom_bg_mode and self.bg_image_path:
            self.settings.setValue("custom_bg/path", self.bg_image_path)
            self.settings.setValue("custom_bg/dark_mode", self.current_dark_mode)
            self.settings.remove("solid_theme/name")
        else:
            self.settings.setValue("solid_theme/name", self.current_solid_theme)
            self.settings.remove("custom_bg/path")
            self.settings.remove("custom_bg/dark_mode")

    def apply_solid_theme(self, theme_name):
        self.custom_bg_mode = False
        self.current_solid_theme = theme_name
        self.main_window.setStyleSheet(self.SOLID_THEMES[theme_name])
        # 清除背景图
        palette = self.main_window.palette()
        palette.setBrush(QPalette.Window, QBrush(Qt.NoBrush))
        self.main_window.setPalette(palette)
        self.save_settings()
        self.update_theme_menu()

    def apply_custom_bg(self, image_path, dark_mode=False):
        self.custom_bg_mode = True
        self.bg_image_path = image_path
        self.current_dark_mode = dark_mode
        self.update_background_image()
        if dark_mode:
            self.main_window.setStyleSheet(self.BG_BASE_STYLE_DARK)
        else:
            self.main_window.setStyleSheet(self.BG_BASE_STYLE_LIGHT)
        self.save_settings()
        self.update_theme_menu()

        # ---------- 背景图像处理 ----------
    def update_background_image(self):
        if not self.bg_image_path or not self.custom_bg_mode:
            return
        original = QPixmap(self.bg_image_path)
        if original.isNull():
            return
        win_size = self.main_window.size()
        if win_size.width() <= 1 or win_size.height() <= 1:
            QTimer.singleShot(100, self.update_background_image)
            return
        # 等比例缩放，cover 效果
        img_ratio = original.width() / original.height()
        win_ratio = win_size.width() / win_size.height()
        if img_ratio > win_ratio:
            scaled = original.scaledToHeight(win_size.height(), Qt.SmoothTransformation)
        else:
            scaled = original.scaledToWidth(win_size.width(), Qt.SmoothTransformation)
        if scaled.width() > win_size.width() or scaled.height() > win_size.height():
            x = (scaled.width() - win_size.width()) // 2
            y = (scaled.height() - win_size.height()) // 2
            scaled = scaled.copy(x, y, win_size.width(), win_size.height())
        self.bg_pixmap = scaled
        palette = self.main_window.palette()
        palette.setBrush(QPalette.Window, QBrush(self.bg_pixmap))
        self.main_window.setPalette(palette)
        self.main_window.update()

    def clear_custom_bg(self):
        if self.custom_bg_mode:
            self.apply_solid_theme("light")

    # ---------- 菜单动态更新 ----------
    def update_theme_menu(self):
        menubar = self.main_window.menuBar()
        theme_menu = None
        for action in menubar.actions():
            if action.text() == "主题":
                theme_menu = action.menu()
                break
        if theme_menu is None:
            theme_menu = menubar.addMenu("主题")
        else:
            theme_menu.clear()
        custom_action = QAction("Custom", self.main_window)
        custom_action.triggered.connect(self.on_custom_bg)
        theme_menu.addAction(custom_action)
        if self.custom_bg_mode:
            light_action = QAction("Light", self.main_window)
            light_action.triggered.connect(lambda: self.apply_custom_bg(self.bg_image_path, dark_mode=False))
            theme_menu.addAction(light_action)
            dark_action = QAction("Dark", self.main_window)
            dark_action.triggered.connect(lambda: self.apply_custom_bg(self.bg_image_path, dark_mode=True))
            theme_menu.addAction(dark_action)
            clear_action = QAction("Clear", self.main_window)
            clear_action.triggered.connect(self.clear_custom_bg)
            theme_menu.addAction(clear_action)
        else:
            light_action = QAction("Light", self.main_window)
            light_action.triggered.connect(lambda: self.apply_solid_theme("light"))
            theme_menu.addAction(light_action)
            dark_action = QAction("Dark", self.main_window)
            dark_action.triggered.connect(lambda: self.apply_solid_theme("dark"))
            theme_menu.addAction(dark_action)
            blue_action = QAction("Blue", self.main_window)
            blue_action.triggered.connect(lambda: self.apply_solid_theme("blue"))
            theme_menu.addAction(blue_action)

    def on_custom_bg(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self.main_window, "选择背景图片", "", "图片文件 (*.jpg *.jpeg *.png *.bmp)"
        )
        if file_path:
            self.apply_custom_bg(file_path, dark_mode=False)

    def resize_event(self, size):
        if self.custom_bg_mode and self.bg_image_path:
            self.update_background_image()