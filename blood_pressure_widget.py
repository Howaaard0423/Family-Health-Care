# blood_pressure_widget.py
import sqlite3
from datetime import datetime, timedelta
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QTableWidget, QTableWidgetItem, QDateEdit, QTimeEdit, QSpinBox,
    QMessageBox, QFrame, QHeaderView, QMenu, QDialog, QFormLayout,
    QDialogButtonBox, QSizePolicy, QFileDialog
)
from PySide6.QtCore import Qt, Signal, QDate, QTime, QDateTime
from PySide6.QtGui import QFont
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import numpy as np

import config

class BloodPressureWidget(QWidget):
    closeRequested = Signal()

    def __init__(self, db, parent=None, font_family=None):
        super().__init__(parent)
        self.db = db
        self.font_family = font_family or config.DEFAULT_FONT_FAMILY
        self.current_patient_id = None
        self.records = []   # 存储当前显示的数据
        self.setup_ui()
        self.load_patients()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # 背景面板
        self.bg_frame = QFrame(self)
        self.bg_frame.setObjectName("detailBgFrame")
        main_layout.addWidget(self.bg_frame)

        bg_layout = QVBoxLayout(self.bg_frame)
        bg_layout.setContentsMargins(10, 10, 10, 10)

        # 顶部栏
        top_bar = QHBoxLayout()
        title_label = QLabel("血压跟踪")
        title_label.setFont(QFont(self.font_family, 16, QFont.Weight.Bold))
        top_bar.addWidget(title_label)
        top_bar.addStretch()
        close_btn = QPushButton("✖")
        close_btn.setFixedSize(25, 25)
        close_btn.clicked.connect(self.closeRequested.emit)
        top_bar.addWidget(close_btn)
        bg_layout.addLayout(top_bar)

        # 患者选择
        patient_layout = QHBoxLayout()
        patient_layout.addWidget(QLabel("患者："))
        self.patient_combo = QComboBox()
        self.patient_combo.currentIndexChanged.connect(self.on_patient_changed)
        patient_layout.addWidget(self.patient_combo, 1)
        bg_layout.addLayout(patient_layout)

        # 添加记录区域
        add_group = QFrame()
        add_group.setFrameShape(QFrame.StyledPanel)
        add_layout = QHBoxLayout(add_group)
        add_layout.addWidget(QLabel("收缩压:"))
        self.sbp_spin = QSpinBox()
        self.sbp_spin.setRange(0, 300)
        self.sbp_spin.setSuffix(" mmHg")
        add_layout.addWidget(self.sbp_spin)

        add_layout.addWidget(QLabel("舒张压:"))
        self.dbp_spin = QSpinBox()
        self.dbp_spin.setRange(0, 200)
        self.dbp_spin.setSuffix(" mmHg")
        add_layout.addWidget(self.dbp_spin)

        add_layout.addWidget(QLabel("心率:"))
        self.hr_spin = QSpinBox()
        self.hr_spin.setRange(0, 250)
        self.hr_spin.setSuffix(" bpm")
        self.hr_spin.setToolTip("可选")
        add_layout.addWidget(self.hr_spin)

        add_layout.addWidget(QLabel("测量时间:"))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDate(QDate.currentDate())
        add_layout.addWidget(self.date_edit)
        self.time_edit = QTimeEdit()
        self.time_edit.setTime(QTime.currentTime())
        add_layout.addWidget(self.time_edit)

        self.add_btn = QPushButton("添加记录")
        self.add_btn.clicked.connect(self.add_record)
        add_layout.addWidget(self.add_btn)
        bg_layout.addWidget(add_group)

        # 时间范围筛选
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("时间范围："))
        self.range_combo = QComboBox()
        self.range_combo.addItems(["全部", "最近一周", "最近一月", "最近三月"])
        self.range_combo.currentIndexChanged.connect(self.on_range_changed)
        filter_layout.addWidget(self.range_combo)

        filter_layout.addStretch()
        bg_layout.addLayout(filter_layout)

        # 图表区域
        # 在 setup_ui 中创建 figure 和 canvas 时
        self.figure = Figure(figsize=(8, 4), dpi=100)
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        bg_layout.addWidget(self.canvas)

        # 智能总结
        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet("background-color: transparent; padding: 5px; border-radius: 5px;")
        bg_layout.addWidget(self.summary_label)

        # 记录列表表格
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["时间", "收缩压", "舒张压", "心率", "操作"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_table_menu)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        bg_layout.addWidget(self.table)

        # 导出按钮
        btn_layout = QHBoxLayout()
        self.export_chart_btn = QPushButton("导出血压趋势图")
        self.export_chart_btn.clicked.connect(self.export_chart)
        btn_layout.addStretch()
        btn_layout.addWidget(self.export_chart_btn)
        bg_layout.addLayout(btn_layout)

    def load_patients(self):
        patients = self.db.get_all_patients()
        self.patient_combo.clear()
        self.patient_combo.addItem("请选择患者", None)
        for pid, name in patients:
            self.patient_combo.addItem(name, pid)

    def on_patient_changed(self):
        self.current_patient_id = self.patient_combo.currentData()
        if self.current_patient_id:
            self.load_data()

    def load_data(self):
        if not self.current_patient_id:
            return
        # 根据筛选范围计算日期
        start_date = None
        end_date = None
        range_text = self.range_combo.currentText()
        now = datetime.now()
        if range_text == "最近一周":
            start_date = (now - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        elif range_text == "最近一月":
            start_date = (now - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        elif range_text == "最近三月":
            start_date = (now - timedelta(days=90)).strftime("%Y-%m-%d %H:%M:%S")
        else:
            start_date = None

        self.records = self.db.get_blood_pressure_by_patient(
            self.current_patient_id, start_date=start_date, end_date=end_date
        )
        self.update_table()
        self.update_chart()
        self.update_summary()

    def on_range_changed(self):
        self.load_data()

    def update_table(self):
        self.table.setRowCount(0)
        for idx, (rid, sbp, dbp, hr, dt_str) in enumerate(self.records):
            self.table.insertRow(idx)
            dt = datetime.fromisoformat(dt_str)
            dt_display = dt.strftime("%Y-%m-%d %H:%M")
            
            time_item = QTableWidgetItem(dt_display)
            time_item.setFlags(time_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 0, time_item)
            
            sbp_item = QTableWidgetItem(str(sbp))
            sbp_item.setFlags(sbp_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 1, sbp_item)
            
            dbp_item = QTableWidgetItem(str(dbp))
            dbp_item.setFlags(dbp_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 2, dbp_item)
            
            hr_item = QTableWidgetItem(str(hr) if hr else "-")
            hr_item.setFlags(hr_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 3, hr_item)
            # 操作按钮部分不变...            
            btn_widget = QWidget()
            btn_layout = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(0, 0, 0, 0)
            edit_btn = QPushButton("编辑")
            edit_btn.setFixedSize(50, 25)
            edit_btn.clicked.connect(lambda checked, rid=rid: self.edit_record(rid))
            del_btn = QPushButton("删除")
            del_btn.setFixedSize(50, 25)
            del_btn.clicked.connect(lambda checked, rid=rid: self.delete_record(rid))
            btn_layout.addWidget(edit_btn)
            btn_layout.addWidget(del_btn)
            self.table.setCellWidget(idx, 4, btn_widget)

    def update_chart(self):
        # 如果尚未有轴，则创建一个；否则复用
        if not self.figure.axes:
            ax = self.figure.add_subplot(111)
        else:
            ax = self.figure.axes[0]
            ax.clear()
        if not self.records:
            self.canvas.draw()
            return
        dates = [datetime.fromisoformat(r[4]) for r in self.records]
        sbp_vals = [r[1] for r in self.records]
        dbp_vals = [r[2] for r in self.records]
        hr_vals = [r[3] for r in self.records if r[3] is not None]
        hr_dates = [datetime.fromisoformat(r[4]) for r in self.records if r[3] is not None]

        ax.plot(dates, sbp_vals, marker='o', label='收缩压', color='red')
        ax.plot(dates, dbp_vals, marker='s', label='舒张压', color='blue')
        if hr_vals:
            ax.plot(hr_dates, hr_vals, marker='^', label='心率', color='green', linestyle='--')
        ax.set_xlabel("测量时间")
        ax.set_ylabel("数值")
        ax.set_title("血压趋势")
        ax.legend()
        ax.grid(True, linestyle='--', alpha=0.5)
        self.figure.tight_layout()
        self.canvas.draw()

    def update_summary(self):
        if not self.records:
            self.summary_label.setText("暂无血压数据。")
            return
        sbp_vals = [r[1] for r in self.records]
        dbp_vals = [r[2] for r in self.records]
        hr_vals = [r[3] for r in self.records if r[3] is not None]
        total = len(sbp_vals)
        
        # 达标率：收缩压 < 140 且 舒张压 < 90
        achieve_count = sum(1 for i in range(total) if sbp_vals[i] < 140 and dbp_vals[i] < 90)
        achieve_rate = achieve_count / total * 100
        
        # 收缩压变异系数
        mean_sbp = np.mean(sbp_vals)
        std_sbp = np.std(sbp_vals)
        cv_sbp = (std_sbp / mean_sbp) * 100 if mean_sbp != 0 else 0
        
        avg_sbp = mean_sbp
        avg_dbp = np.mean(dbp_vals)
        high_sbp_count = sum(1 for v in sbp_vals if v >= 140)
        high_dbp_count = sum(1 for v in dbp_vals if v >= 90)
        
        summary = f"📊 统计总结 (共{total}次记录)\n"
        summary += f"平均收缩压: {avg_sbp:.1f} mmHg ｜ 平均舒张压: {avg_dbp:.1f} mmHg\n"
        summary += f"血压达标率: {achieve_rate:.1f}% (标准: <140/90)\n"
        summary += f"收缩压变异系数: {cv_sbp:.1f}% (波动程度)\n"
        if avg_sbp > 140 or avg_dbp > 90:
            summary += "⚠️ 血压平均值偏高，建议咨询医生并注意饮食和运动。\n"
        elif avg_sbp < 90 or avg_dbp < 60:
            summary += "⚠️ 血压平均值偏低，请注意营养和休息。\n"
        else:
            summary += "✅ 血压平均值在正常范围内。\n"
        if high_sbp_count / total > 0.3:
            summary += f"⚠️ 有{high_sbp_count}次收缩压偏高（≥140），占{high_sbp_count/total*100:.0f}%。\n"
        if high_dbp_count / total > 0.3:
            summary += f"⚠️ 有{high_dbp_count}次舒张压偏高（≥90），占{high_dbp_count/total*100:.0f}%。\n"
        # 心率部分（保持原有逻辑，略）
        if hr_vals:
            avg_hr = sum(hr_vals) / len(hr_vals)
            summary += f"平均心率: {avg_hr:.1f} bpm"
            if avg_hr > 100:
                summary += " (偏快)"
            elif avg_hr < 60:
                summary += " (偏慢)"
            summary += "\n"
        # 趋势判断（简单线性回归斜率）
        if len(sbp_vals) >= 3:
            x = np.arange(len(sbp_vals))
            slope = np.polyfit(x, sbp_vals, 1)[0]
            if slope > 0.5:
                summary += "📈 收缩压呈上升趋势，请注意监测。\n"
            elif slope < -0.5:
                summary += "📉 收缩压呈下降趋势，请留意。\n"
        self.summary_label.setText(summary)

    def add_record(self):
        if not self.current_patient_id:
            QMessageBox.warning(self, "警告", "请先选择患者")
            return
        sbp = self.sbp_spin.value()
        dbp = self.dbp_spin.value()
        if sbp == 0 or dbp == 0:
            QMessageBox.warning(self, "警告", "收缩压和舒张压不能为0")
            return
        hr = self.hr_spin.value()
        if hr == 0:
            hr = None
        dt = QDateTime(self.date_edit.date(), self.time_edit.time())
        dt_str = dt.toString("yyyy-MM-dd HH:mm:ss")
        self.db.add_blood_pressure(self.current_patient_id, sbp, dbp, hr, dt_str)
        self.load_data()
        # 清空心率输入（可选）
        self.hr_spin.setValue(0)

    def edit_record(self, record_id):
        # 查找记录
        record = None
        for r in self.records:
            if r[0] == record_id:
                record = r
                break
        if not record:
            return
        _, sbp, dbp, hr, dt_str = record
        dt = datetime.fromisoformat(dt_str)
        dialog = QDialog(self)
        dialog.setWindowTitle("编辑血压记录")
        layout = QFormLayout(dialog)
        sbp_edit = QSpinBox()
        sbp_edit.setRange(0, 300)
        sbp_edit.setValue(sbp)
        dbp_edit = QSpinBox()
        dbp_edit.setRange(0, 200)
        dbp_edit.setValue(dbp)
        hr_edit = QSpinBox()
        hr_edit.setRange(0, 250)
        hr_edit.setValue(hr if hr else 0)
        date_edit = QDateEdit()
        date_edit.setDate(QDate(dt.year, dt.month, dt.day))
        time_edit = QTimeEdit()
        time_edit.setTime(QTime(dt.hour, dt.minute))
        layout.addRow("收缩压 (mmHg):", sbp_edit)
        layout.addRow("舒张压 (mmHg):", dbp_edit)
        layout.addRow("心率 (bpm):", hr_edit)
        layout.addRow("测量日期:", date_edit)
        layout.addRow("测量时间:", time_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec() == QDialog.Accepted:
            new_sbp = sbp_edit.value()
            new_dbp = dbp_edit.value()
            new_hr = hr_edit.value() if hr_edit.value() != 0 else None
            new_dt = QDateTime(date_edit.date(), time_edit.time()).toString("yyyy-MM-dd HH:mm:ss")
            self.db.update_blood_pressure(record_id, new_sbp, new_dbp, new_hr, new_dt)
            self.load_data()

    def delete_record(self, record_id):
        reply = QMessageBox.question(self, "确认删除", "删除后无法恢复，是否继续？",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.db.delete_blood_pressure(record_id)
            self.load_data()

    def show_table_menu(self, pos):
        menu = QMenu(self)
        edit_action = menu.addAction("编辑")
        delete_action = menu.addAction("删除")
        action = menu.exec(self.table.viewport().mapToGlobal(pos))
        if action == edit_action:
            row = self.table.currentRow()
            if row >= 0:
                rid = self.records[row][0]
                self.edit_record(rid)
        elif action == delete_action:
            row = self.table.currentRow()
            if row >= 0:
                rid = self.records[row][0]
                self.delete_record(rid)

    def export_chart(self):
        if not self.records:
            QMessageBox.warning(self, "导出失败", "没有数据可导出")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "保存图片", "", "PNG文件 (*.png)")
        if file_path:
            self.figure.savefig(file_path, dpi=300, bbox_inches='tight')
            QMessageBox.information(self, "导出成功", f"图片已保存至 {file_path}")