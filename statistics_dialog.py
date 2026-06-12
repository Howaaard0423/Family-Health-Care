# statistics_dialog.py
# 统计分析对话框：诊断标签云、就诊时间分布、资料类型占比
# 支持按患者筛选

import config
import sys
import os
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.figure import Figure

from PySide6.QtWidgets import (
    QVBoxLayout, QTabWidget, QWidget, QHBoxLayout,
    QPushButton, QMessageBox, QLabel, QTabWidget
)
from PySide6.QtCore import Qt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from wordcloud import WordCloud

def resource_path(relative_path):
    """获取资源文件的绝对路径，兼容开发环境和 PyInstaller 打包"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


# 添加自定义字体文件（需要提供正确路径）
font_path = resource_path(config.CUSTOM_FONT_FILENAME)   # 需实现 resource_path
fm.fontManager.addfont(font_path)
prop = fm.FontProperties(fname=font_path)
font_name = prop.get_name()   # 获取字体家族名称，例如 "LXGW Neo XiHei Plus"

# 设置 matplotlib 默认字体为该家族名称
plt.rcParams['font.sans-serif'] = [font_name]
plt.rcParams['axes.unicode_minus'] = False


class StatisticsDialog(QWidget):
    """统计看板对话框，非模态，支持患者筛选"""
    def __init__(self, db, parent=None, font_family=None, font_path=None):
        super().__init__(parent)
        self.db = db
        self.font_family = font_family
        self.font_path = font_path
        self.patient_id = None          # None 表示全部患者
        self.setWindowTitle("统计分析")
        self.setWindowFlags(Qt.Window)          # 独立窗口，非模态
        self.setAttribute(Qt.WA_DeleteOnClose)  # 关闭时自动销毁
        self.setMinimumSize(800, 600)
        self.resize(900, 650)
        self.setup_ui()
        self.load_patient_buttons()
        self.load_statistics()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # 标签页
        self.tab_widget = QTabWidget()
        layout.addWidget(self.tab_widget)

        self.diagnosis_tab = QWidget()
        self.time_tab = QWidget()
        self.type_tab = QWidget()
        self.tab_widget.addTab(self.diagnosis_tab, "常见诊断 (标签云)")
        self.tab_widget.addTab(self.time_tab, "就诊时间分布")
        self.tab_widget.addTab(self.type_tab, "资料类型占比")

        self.diagnosis_layout = QVBoxLayout(self.diagnosis_tab)
        self.time_layout = QVBoxLayout(self.time_tab)
        self.type_layout = QVBoxLayout(self.type_tab)

        # 底部患者筛选按钮栏
        self.button_widget = QWidget()
        self.button_layout = QHBoxLayout(self.button_widget)
        self.button_layout.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.button_widget)

        self.diagnosis_canvas = None
        self.time_canvas = None
        self.type_canvas = None

    def load_patient_buttons(self):
        for i in reversed(range(self.button_layout.count())):
            widget = self.button_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()

        all_btn = QPushButton("全部")
        all_btn.setCheckable(True)
        all_btn.setChecked(self.patient_id is None)
        all_btn.clicked.connect(lambda: self.on_patient_selected(None))
        self.button_layout.addWidget(all_btn)

        patients = self.db.get_patient_list()
        for pid, name in patients:
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setChecked(pid == self.patient_id)
            btn.clicked.connect(lambda checked, p=pid: self.on_patient_selected(p))
            self.button_layout.addWidget(btn)

        if self.button_layout.count() > 8:
            self.button_layout.addStretch()

    def on_patient_selected(self, patient_id):
        self.patient_id = patient_id
        self.load_statistics()

    def clear_canvases(self):
        for layout in [self.diagnosis_layout, self.time_layout, self.type_layout]:
            for i in reversed(range(layout.count())):
                widget = layout.itemAt(i).widget()
                if widget and isinstance(widget, FigureCanvas):
                    widget.deleteLater()

    def load_statistics(self):
        self.clear_canvases()
        try:
            diagnosis_counts = self.db.get_diagnosis_counts_by_patient(self.patient_id)
            if diagnosis_counts:
                self.draw_wordcloud(diagnosis_counts)
            else:
                self.show_empty_message(self.diagnosis_layout, "暂无诊断记录")

            monthly_counts = self.db.get_monthly_visit_counts_by_patient(self.patient_id)
            if monthly_counts and monthly_counts[1]:
                self.draw_time_series(monthly_counts)
            else:
                self.show_empty_message(self.time_layout, "暂无就诊记录")

            type_counts = self.db.get_document_type_counts_by_patient(self.patient_id)
            if type_counts:
                self.draw_pie_chart(type_counts)
            else:
                self.show_empty_message(self.type_layout, "暂无资料记录")
        except Exception as e:
            QMessageBox.warning(self, "统计错误", f"生成统计图表时出错：{str(e)}")

    # ---------- 数据库查询（带患者筛选）----------

    # ---------- 绘图方法 ----------
    def draw_wordcloud(self, word_freq):
        # 使用自定义字体路径（如果有）
        wc = WordCloud(
            width=800, height=500,
            background_color='white',
            max_words=50,
            relative_scaling=0.5,
            colormap='viridis',
            #font_path="AlibabaHealthFont2.0CN-85B.ttf"  # 可为 None
        )
        wc.generate_from_frequencies(word_freq)
        image = wc.to_array()
        fig = Figure(figsize=(8, 5), dpi=100)
        ax = fig.add_subplot(111)
        ax.imshow(image, interpolation='bilinear')
        ax.axis('off')
        ax.set_title("常见诊断词云", fontsize=14)
        canvas = FigureCanvas(fig)
        self.diagnosis_layout.addWidget(canvas)
        self.diagnosis_canvas = canvas

    def draw_time_series(self, monthly_counts):
        months, counts = monthly_counts
        fig = Figure(figsize=(8, 5), dpi=100)
        ax = fig.add_subplot(111)
        ax.plot(months, counts, marker='o', linestyle='-', color='#2c7fb8')
        ax.set_xlabel("年-月")
        ax.set_ylabel("就诊次数")
        ax.set_title("就诊时间分布（按月）")
        ax.grid(True, linestyle='--', alpha=0.5)
        ax.tick_params(axis='x', rotation=45)
        fig.tight_layout()
        canvas = FigureCanvas(fig)
        self.time_layout.addWidget(canvas)
        self.time_canvas = canvas

    def draw_pie_chart(self, type_counts):
        labels = list(type_counts.keys())
        sizes = list(type_counts.values())
        fig = Figure(figsize=(8, 5), dpi=100)
        ax = fig.add_subplot(111)
        ax.pie(sizes, labels=labels, autopct='%1.1f%%',
               startangle=90, textprops={'fontsize': 9})
        ax.set_title("资料类型占比")
        fig.tight_layout()
        canvas = FigureCanvas(fig)
        self.type_layout.addWidget(canvas)
        self.type_canvas = canvas

    def show_empty_message(self, layout, msg):
        label = QLabel(msg)
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet("color: gray; font-size: 14pt;")
        layout.addWidget(label)