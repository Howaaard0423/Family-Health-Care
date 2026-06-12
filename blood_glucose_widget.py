# blood_glucose_widget.py
import sqlite3
from datetime import datetime, timedelta
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QTableWidget, QTableWidgetItem, QDateEdit, QTimeEdit, QDoubleSpinBox,
    QMessageBox, QFrame, QHeaderView, QMenu, QDialog, QFormLayout,
    QDialogButtonBox, QSizePolicy, QLineEdit, QFileDialog
)
from PySide6.QtCore import Qt, Signal, QDate, QTime, QDateTime
from PySide6.QtGui import QFont
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import numpy as np

import config

class BloodGlucoseWidget(QWidget):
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
        title_label = QLabel("血糖跟踪")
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

        add_layout.addWidget(QLabel("血糖值:"))
        self.glucose_spin = QDoubleSpinBox()
        self.glucose_spin.setRange(0, 50)
        self.glucose_spin.setSuffix(" mmol/L")
        self.glucose_spin.setSingleStep(0.1)
        add_layout.addWidget(self.glucose_spin)

        add_layout.addWidget(QLabel("测量时间:"))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDate(QDate.currentDate())
        add_layout.addWidget(self.date_edit)
        self.time_edit = QTimeEdit()
        self.time_edit.setTime(QTime.currentTime())
        add_layout.addWidget(self.time_edit)

        add_layout.addWidget(QLabel("餐食状态:"))
        self.meal_combo = QComboBox()
        self.meal_combo.addItems(["", "空腹", "餐后2小时", "随机", "餐前", "餐后1小时"])
        self.meal_combo.setEditable(True)
        add_layout.addWidget(self.meal_combo)

        add_layout.addWidget(QLabel("备注:"))
        self.remark_edit = QLineEdit()
        self.remark_edit.setPlaceholderText("可选")
        add_layout.addWidget(self.remark_edit)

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
        self.table.setHorizontalHeaderLabels(["时间", "血糖值", "餐食状态", "备注", "操作"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_table_menu)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        bg_layout.addWidget(self.table)

        # 导出按钮
        btn_layout = QHBoxLayout()
        self.export_chart_btn = QPushButton("导出血糖趋势图")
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
        start_date = None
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

        self.records = self.db.get_blood_glucose_by_patient(
            self.current_patient_id, start_date=start_date, end_date=None
        )
        self.update_table()
        self.update_chart()
        self.update_summary()

    def on_range_changed(self):
        self.load_data()

    def update_table(self):
        self.table.setRowCount(0)
        for idx, (rid, glucose, dt_str, meal_status, remark) in enumerate(self.records):
            self.table.insertRow(idx)
            dt = datetime.fromisoformat(dt_str)
            dt_display = dt.strftime("%Y-%m-%d %H:%M")
            
            time_item = QTableWidgetItem(dt_display)
            time_item.setFlags(time_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 0, time_item)
            
            glucose_item = QTableWidgetItem(f"{glucose:.1f}")
            glucose_item.setFlags(glucose_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 1, glucose_item)
            
            meal_item = QTableWidgetItem(meal_status if meal_status else "-")
            meal_item.setFlags(meal_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 2, meal_item)
            
            remark_item = QTableWidgetItem(remark if remark else "-")
            remark_item.setFlags(remark_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(idx, 3, remark_item)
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
        if not self.figure.axes:
            ax = self.figure.add_subplot(111)
        else:
            ax = self.figure.axes[0]
            ax.clear()
        if not self.records:
            self.canvas.draw()
            return
        dates = [datetime.fromisoformat(r[2]) for r in self.records]
        values = [r[1] for r in self.records]
        ax.plot(dates, values, marker='o', label='血糖', color='orange')
        ax.set_xlabel("测量时间")
        ax.set_ylabel("血糖 (mmol/L)")
        ax.set_title("血糖趋势")
        ax.legend()
        ax.grid(True, linestyle='--', alpha=0.5)
        self.figure.tight_layout()
        self.canvas.draw()

    def update_summary(self):
        if not self.records:
            self.summary_label.setText("暂无血糖数据。")
            return
        values = [r[1] for r in self.records]
        avg = np.mean(values)
        std = np.std(values)
        cv = (std / avg) * 100 if avg != 0 else 0
        high_count = sum(1 for v in values if v > 7.0)
        low_count = sum(1 for v in values if v < 3.9)
        summary = f"📊 统计总结 (共{len(values)}次记录)\n"
        summary += f"平均血糖: {avg:.1f} mmol/L\n"
        summary += f"血糖变异系数: {cv:.1f}% (越低越好，反映血糖稳定性)\n"
        if avg > 7.0:
            summary += "⚠️ 平均血糖偏高，建议控制饮食、增加运动，并咨询医生。\n"
        elif avg < 4.0:
            summary += "⚠️ 平均血糖偏低，请注意预防低血糖，随身携带糖果。\n"
        else:
            summary += "✅ 平均血糖在常规范围内。\n"
        if high_count > len(values) * 0.3:
            summary += f"⚠️ 有{high_count}次血糖偏高（>7.0），占{high_count/len(values)*100:.0f}%。\n"
        if low_count > 0:
            summary += f"⚠️ 有{low_count}次血糖偏低（<3.9），请注意防范。\n"
        if len(values) >= 3:
            x = np.arange(len(values))
            slope = np.polyfit(x, values, 1)[0]
            if slope > 0.05:
                summary += "📈 血糖呈上升趋势，请密切监测。\n"
            elif slope < -0.05:
                summary += "📉 血糖呈下降趋势，请留意。\n"
        self.summary_label.setText(summary)

    def add_record(self):
        if not self.current_patient_id:
            QMessageBox.warning(self, "警告", "请先选择患者")
            return
        glucose = self.glucose_spin.value()
        if glucose <= 0:
            QMessageBox.warning(self, "警告", "血糖值必须大于0")
            return
        meal_status = self.meal_combo.currentText().strip()
        if meal_status == "":
            meal_status = None
        remark = self.remark_edit.text().strip()
        if not remark:
            remark = None
        dt = QDateTime(self.date_edit.date(), self.time_edit.time())
        dt_str = dt.toString("yyyy-MM-dd HH:mm:ss")
        self.db.add_blood_glucose(self.current_patient_id, glucose, dt_str, meal_status, remark)
        self.load_data()
        # 清空输入
        self.glucose_spin.setValue(0)
        self.meal_combo.setCurrentIndex(0)
        self.remark_edit.clear()

    def edit_record(self, record_id):
        record = None
        for r in self.records:
            if r[0] == record_id:
                record = r
                break
        if not record:
            return
        _, glucose, dt_str, meal_status, remark = record
        dt = datetime.fromisoformat(dt_str)
        dialog = QDialog(self)
        dialog.setWindowTitle("编辑血糖记录")
        layout = QFormLayout(dialog)
        glucose_edit = QDoubleSpinBox()
        glucose_edit.setRange(0, 50)
        glucose_edit.setSingleStep(0.1)
        glucose_edit.setValue(glucose)
        layout.addRow("血糖值 (mmol/L):", glucose_edit)
        meal_edit = QComboBox()
        meal_edit.addItems(["", "空腹", "餐后2小时", "随机", "餐前", "餐后1小时"])
        meal_edit.setEditable(True)
        idx = meal_edit.findText(meal_status) if meal_status else 0
        meal_edit.setCurrentIndex(idx if idx >= 0 else 0)
        layout.addRow("餐食状态:", meal_edit)
        remark_edit = QLineEdit(remark if remark else "")
        layout.addRow("备注:", remark_edit)
        date_edit = QDateEdit()
        date_edit.setDate(QDate(dt.year, dt.month, dt.day))
        time_edit = QTimeEdit()
        time_edit.setTime(QTime(dt.hour, dt.minute))
        layout.addRow("测量日期:", date_edit)
        layout.addRow("测量时间:", time_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec() == QDialog.Accepted:
            new_glucose = glucose_edit.value()
            new_meal = meal_edit.currentText().strip()
            if new_meal == "":
                new_meal = None
            new_remark = remark_edit.text().strip() or None
            new_dt = QDateTime(date_edit.date(), time_edit.time()).toString("yyyy-MM-dd HH:mm:ss")
            self.db.update_blood_glucose(record_id, new_glucose, new_dt, new_meal, new_remark)
            self.load_data()

    def delete_record(self, record_id):
        reply = QMessageBox.question(self, "确认删除", "删除后无法恢复，是否继续？",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.db.delete_blood_glucose(record_id)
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