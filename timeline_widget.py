# timeline_widget.py
# 患者时间线视图，支持筛选、导出图片

import sqlite3
import config
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from config import resource_path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QComboBox, QLineEdit, QMessageBox,
    QFileDialog, QFrame
)
from PySide6.QtCore import Signal
from PySide6.QtGui import QFont

# 添加自定义字体文件（需要提供正确路径）
font_path = resource_path("AlibabaHealthFont2.0CN-85B.ttf")   # 需实现 resource_path
fm.fontManager.addfont(font_path)
prop = fm.FontProperties(fname=font_path)
font_name = prop.get_name()   # 获取字体家族名称，例如 "LXGW Neo XiHei Plus"

# 设置 matplotlib 默认字体为该家族名称
plt.rcParams['font.sans-serif'] = [font_name]
plt.rcParams['axes.unicode_minus'] = False


class TimeLineCard(QWidget):
    """时间线卡片，代表一次就诊事件"""
    clicked = Signal(int)  # 传递 visit_id

    def __init__(self, visit_id, date, diagnosis, hospital, file_count, remark_preview, parent=None):
        super().__init__(parent)
        self.visit_id = visit_id
        self.date = date
        self.diagnosis = diagnosis
        self.hospital = hospital
        self.file_count = file_count
        self.remark_preview = remark_preview
        self.setup_ui()
        self.setMouseTracking(True)

    def setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # 左侧竖线模拟时间轴
        self.timeline_label = QLabel()
        self.timeline_label.setFixedWidth(20)
        self.timeline_label.setStyleSheet("border-left: 2px solid #aaa;")
        layout.addWidget(self.timeline_label)

        # 内容区域
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setSpacing(5)

        # 第一行：日期和诊断
        top_layout = QHBoxLayout()
        date_label = QLabel(f"<b>{self.date}</b>")
        date_label.setStyleSheet("font-size: 14px;")
        diag_label = QLabel(self.diagnosis)
        diag_label.setWordWrap(True)
        top_layout.addWidget(date_label)
        top_layout.addWidget(diag_label, 1)
        content_layout.addLayout(top_layout)

        # 第二行：医院
        hospital_label = QLabel(f"🏥医院： {self.hospital}")
        content_layout.addWidget(hospital_label)

        # 第三行：文件数
        file_icon = QLabel(f"📄文件： {self.file_count}")
        content_layout.addWidget(file_icon)

        # 第四行：备注预览
        #remark_label = QLabel(f"📝备注： {self.remark_preview[:30]}{'...' if len(self.remark_preview)>30 else ''}")
        #remark_label.setWordWrap(True)
        #content_layout.addWidget(remark_label)

        # 查看详情按钮
        btn_layout = QHBoxLayout()
        self.detail_btn = QPushButton("查看详情")
        self.detail_btn.setFixedSize(80, 30)
        self.detail_btn.clicked.connect(lambda: self.clicked.emit(self.visit_id))
        btn_layout.addStretch()
        btn_layout.addWidget(self.detail_btn)
        content_layout.addLayout(btn_layout)

        layout.addWidget(content_widget, 1)

    def enterEvent(self, event):
        self.setStyleSheet("background-color: rgba(100,100,100,0.1); border-radius: 5px;")

    def leaveEvent(self, event):
        self.setStyleSheet("")


class TimeLineWidget(QWidget):
    def __init__(self, db_path, patient_id, patient_name, font_family=None, parent=None):
        super().__init__(parent)
        self.db_path = db_path
        self.patient_id = patient_id
        self.patient_name = patient_name
        self.font_family = font_family or config.DEFAULT_FONT_FAMILY  # 后备字体
        self.raw_data = []
        self.setup_ui()
        self.load_data()
        
    def setup_ui(self):
        # 外层布局（控制整个控件的边距）
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # 背景面板（与详情页统一）
        self.bg_frame = QFrame(self)
        self.bg_frame.setObjectName("detailBgFrame")
        main_layout.addWidget(self.bg_frame)

        # 背景面板内的布局
        bg_layout = QVBoxLayout(self.bg_frame)
        bg_layout.setContentsMargins(10, 10, 10, 10)

        # 标题栏 + 刷新按钮/导出按钮
        title_layout = QHBoxLayout()
        title_label = QLabel(f"患者时间线：{self.patient_name}")
        title_label.setFont(QFont(self.font_family, 16, QFont.Weight.Bold))
        title_layout.addWidget(title_label)
        title_layout.addStretch()
        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.clicked.connect(self.load_data)
        title_layout.addWidget(self.refresh_btn)
        self.export_btn = QPushButton("导出为图片")
        self.export_btn.clicked.connect(self.export_as_image)
        title_layout.addWidget(self.export_btn)
        bg_layout.addLayout(title_layout)

        # 筛选栏
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("按年份:"))
        self.year_combo = QComboBox()
        self.year_combo.addItem("全部")
        self.year_combo.currentTextChanged.connect(self.apply_filter)
        filter_layout.addWidget(self.year_combo)
        filter_layout.addWidget(QLabel("按诊断:"))
        self.diagnosis_edit = QLineEdit()
        self.diagnosis_edit.setPlaceholderText("输入诊断关键词")
        self.diagnosis_edit.textChanged.connect(self.apply_filter)
        filter_layout.addWidget(self.diagnosis_edit)
        bg_layout.addLayout(filter_layout)

        # 时间线列表
        self.list_widget = QListWidget()
        self.list_widget.setSpacing(10)
        bg_layout.addWidget(self.list_widget)

    def load_data(self):
        """从数据库加载就诊数据，更新年份下拉列表和卡片列表"""
        self.raw_data = []
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("""
                SELECT id, report_date, diagnosis, hospital
                FROM visits
                WHERE patient_id = ?
                ORDER BY report_date ASC
            """, (self.patient_id,))
            visits = c.fetchall()
            for visit_id, report_date, diagnosis, hospital in visits:
                # 获取文件数量
                c.execute("SELECT COUNT(*) FROM documents WHERE visit_id = ?", (visit_id,))
                file_count = c.fetchone()[0]
                # 获取备注预览（取第一个非空备注的前30字）
                c.execute("SELECT remark FROM documents WHERE visit_id = ? AND remark != '' LIMIT 1", (visit_id,))
                remark_row = c.fetchone()
                remark_preview = remark_row[0] if remark_row else "无备注"
                self.raw_data.append((visit_id, report_date, diagnosis, hospital, file_count, remark_preview))

        # 更新年份下拉列表
        years = set()
        for _, date, _, _, _, _ in self.raw_data:
            if date and len(date) >= 4:
                years.add(date[:4])
        self.year_combo.clear()
        self.year_combo.addItem("全部")
        self.year_combo.addItems(sorted(years, reverse=True))

        self.apply_filter()

    def apply_filter(self):
        """根据筛选条件显示卡片"""
        selected_year = self.year_combo.currentText()
        keyword = self.diagnosis_edit.text().strip().lower()

        self.list_widget.clear()
        for visit_id, date, diagnosis, hospital, file_count, remark_preview in self.raw_data:
            # 年份过滤
            if selected_year != "全部" and (not date or not date.startswith(selected_year)):
                continue
            # 诊断关键词过滤
            if keyword and keyword not in diagnosis.lower():
                continue

            card = TimeLineCard(visit_id, date, diagnosis, hospital, file_count, remark_preview)
            card.clicked.connect(self.show_visit_detail)
            item = QListWidgetItem(self.list_widget)
            item.setSizeHint(card.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, card)

    def show_visit_detail(self, visit_id):
        """跳转到就诊详情（调用主窗口方法）"""
        main_window = self.window()
        if hasattr(main_window, 'show_visit_detail'):
            main_window.show_visit_detail(visit_id)

    def export_as_image(self):
        if not self.raw_data:
            QMessageBox.warning(self, "导出失败", "没有数据可导出")
            return

        dates = [d for (_, d, _, _, _, _) in self.raw_data]
        diagnoses = [d for (_, _, d, _, _, _) in self.raw_data]
        hospitals = [h for (_, _, _, h, _, _) in self.raw_data]
        file_counts = [f for (_, _, _, _, f, _) in self.raw_data]

        fig, ax = plt.subplots(figsize=(10, max(3, len(dates)*0.5)))
        ax.set_title(f"{self.patient_name} 就诊时间线", fontsize=16)
        ax.set_xlabel("就诊日期/年-月-日")
        ax.set_ylabel("文件数量")
        colors = plt.cm.viridis([i/len(dates) for i in range(len(dates))])
        bars = ax.bar(dates, file_counts, color=colors, alpha=0.7)
        ax.set_xticks(range(len(dates)))
        ax.set_xticklabels(dates, rotation=45, ha='right')

        # 为文本预留额外Y轴空间（估算每两行文本约占轴高度的8%）
        max_text_height = len(dates) * 0.08  # 经验值，可根据文本长度调整
        current_ylim = ax.get_ylim()
        new_ylim_top = max(current_ylim[1], max(file_counts)) * (1 + max_text_height)
        ax.set_ylim(0, new_ylim_top)

        for i, (bar, diag, hosp) in enumerate(zip(bars, diagnoses, hospitals)):
            # 动态字号：柱越高字号越大（范围 6~8）
            height = bar.get_height()
            max_file_count = max(file_counts) if file_counts else 1
            fontsize = 6 + int(2 * (height / max_file_count)) if max_file_count > 0 else 6
            fontsize = min(8, max(6, fontsize))
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.5,
                    f"{diag}\n{hosp}", ha='center', va='bottom',
                    fontsize=fontsize, wrap=True, clip_on=False)

        fig.tight_layout()
        file_path, _ = QFileDialog.getSaveFileName(self, "保存图片", "", "PNG文件 (*.png)")
        if file_path:
            fig.savefig(file_path, dpi=300, bbox_inches='tight')
            QMessageBox.information(self, "导出成功", f"图片已保存至 {file_path}")
        plt.close(fig)