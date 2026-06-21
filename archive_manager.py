# archive_manager.py
# 归档管理器：将旧就诊移动到历史表，并将物理文件移动到归档文件夹，支持恢复

import config
import os
import shutil
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta

def remove_empty_dirs(path):
    """递归删除空文件夹（与主程序逻辑一致）"""
    path_obj = Path(path)
    if not path_obj.is_dir():
        return
    for child in path_obj.iterdir():
        if child.is_dir():
            remove_empty_dirs(child)
    try:
        path_obj.rmdir()
    except OSError:
        pass

class ArchiveManager:
    def __init__(self, db_path, archive_days=config.DEFAULT_ARCHIVE_DAYS):
        self.db_path = db_path
        self.archive_days = archive_days
        self.archive_root = Path(config.ARCHIVE_UPLOADS_DIR)
        self.init_archive_tables()

    def init_archive_tables(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("""
                CREATE TABLE IF NOT EXISTS visits_archive (
                    id INTEGER PRIMARY KEY,
                    patient_id INTEGER,
                    report_date TEXT,
                    diagnosis TEXT,
                    hospital TEXT,
                    archived_at TEXT,
                    patient_name TEXT
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS documents_archive (
                    id INTEGER PRIMARY KEY,
                    visit_id INTEGER,
                    doc_type TEXT,
                    original_image_path TEXT,
                    archived_image_path TEXT,
                    sort_order INTEGER,
                    remark TEXT
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS dicom_series_archive (
                    id INTEGER PRIMARY KEY,
                    visit_id INTEGER,
                    series_uid TEXT,
                    series_description TEXT,
                    original_folder_path TEXT,
                    archived_folder_path TEXT,
                    doc_type TEXT,
                    remark TEXT,
                    sort_order INTEGER
                )
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_archive_visit_id ON documents_archive(visit_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_archive_series_visit ON dicom_series_archive(visit_id)")
            conn.commit()

    def archive_old_visits(self, dry_run=False):
        cutoff_date = (datetime.now() - timedelta(days=self.archive_days)).strftime("%Y-%m-%d")
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT id, patient_id, report_date, diagnosis, hospital FROM visits WHERE report_date < ?", (cutoff_date,))
            visits = c.fetchall()
            if not visits:
                return []
            if dry_run:
                return [v[0] for v in visits]
            archived_ids = []
            for visit_id, patient_id, report_date, diagnosis, hospital in visits:
                c.execute("SELECT name FROM patients WHERE id = ?", (patient_id,))
                patient_name = c.fetchone()[0]
                date_str = datetime.now().strftime("%Y-%m")
                archive_dir = self.archive_root / patient_name / f"visit_{visit_id}_{date_str}"
                archive_dir.mkdir(parents=True, exist_ok=True)

                # 文档
                c.execute("SELECT id, doc_type, image_path, sort_order, remark FROM documents WHERE visit_id = ?", (visit_id,))
                docs = c.fetchall()
                for doc_id, doc_type, old_path, sort_order, remark in docs:
                    if os.path.exists(old_path):
                        new_path = archive_dir / os.path.basename(old_path)
                        shutil.move(old_path, new_path)
                    else:
                        new_path = ""
                    c.execute("""
                        INSERT INTO documents_archive 
                        (id, visit_id, doc_type, original_image_path, archived_image_path, sort_order, remark)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (doc_id, visit_id, doc_type, old_path, str(new_path), sort_order, remark))

                # 序列
                c.execute("SELECT id, series_uid, series_description, folder_path, doc_type, remark, sort_order FROM dicom_series WHERE visit_id = ?", (visit_id,))
                series_list = c.fetchall()
                for ser_id, series_uid, series_desc, old_folder, doc_type, remark, sort_order in series_list:
                    if os.path.exists(old_folder):
                        new_folder = archive_dir / os.path.basename(old_folder)
                        shutil.move(old_folder, new_folder)
                    else:
                        new_folder = ""
                    c.execute("""
                        INSERT INTO dicom_series_archive 
                        (id, visit_id, series_uid, series_description, original_folder_path, archived_folder_path, doc_type, remark, sort_order)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (ser_id, visit_id, series_uid, series_desc, old_folder, str(new_folder), doc_type, remark, sort_order))

                c.execute("""
                    INSERT INTO visits_archive (id, patient_id, report_date, diagnosis, hospital, archived_at, patient_name)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (visit_id, patient_id, report_date, diagnosis, hospital, datetime.now().isoformat(), patient_name))

                c.execute("DELETE FROM visits WHERE id = ?", (visit_id,))
                archived_ids.append(visit_id)
            conn.commit()
            # 清理空文件夹
            if self.archive_root.exists():
                remove_empty_dirs(self.archive_root)
            return archived_ids

    def get_archived_visits(self):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT id, patient_name, report_date, diagnosis, hospital, archived_at FROM visits_archive ORDER BY archived_at DESC")
            return c.fetchall()

    def restore_archive(self, archive_visit_id):
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT patient_name, report_date, diagnosis, hospital FROM visits_archive WHERE id = ?", (archive_visit_id,))
            row = c.fetchone()
            if not row:
                return False, "未找到归档记录"
            patient_name, report_date, diagnosis, hospital = row

            # 补全空字段
            if not report_date or report_date.strip() == "":
                report_date = datetime.now().strftime("%Y-%m-%d")
            if not diagnosis or diagnosis.strip() == "":
                diagnosis = config.DEFAULT_DIAGNOSIS
            if not hospital or hospital.strip() == "":
                hospital = config.DEFAULT_HOSPITAL

            # 验证日期格式
            try:
                datetime.strptime(report_date, "%Y-%m-%d")
            except ValueError:
                report_date = datetime.now().strftime("%Y-%m-%d")

            # 获取或创建患者
            c.execute("SELECT id FROM patients WHERE name = ?", (patient_name,))
            exist = c.fetchone()
            if exist:
                patient_id = exist[0]
            else:
                c.execute("INSERT INTO patients (name) VALUES (?)", (patient_name,))
                patient_id = c.lastrowid

            # 插入就诊（如果仍失败，抛出详细错误）
            try:
                c.execute("INSERT INTO visits (patient_id, report_date, diagnosis, hospital) VALUES (?, ?, ?, ?)",
                        (patient_id, report_date, diagnosis, hospital))
                new_visit_id = c.lastrowid
            except sqlite3.IntegrityError as e:
                return False, f"插入就诊失败: {e} (患者:{patient_name}, 日期:{report_date})"
        
            # 恢复文档（略，与之前的代码相同，但注意不要使用原 patient_id）
            c.execute("SELECT id, doc_type, original_image_path, archived_image_path, sort_order, remark FROM documents_archive WHERE visit_id = ?", (archive_visit_id,))
            docs = c.fetchall()
            for doc_id, doc_type, original_path, archive_path, sort_order, remark in docs:
                if archive_path and os.path.exists(archive_path):
                    original_dir = Path(original_path).parent
                    original_dir.mkdir(parents=True, exist_ok=True)
                    shutil.move(archive_path, original_path)
                c.execute("""
                    INSERT INTO documents (visit_id, doc_type, image_path, sort_order, remark)
                    VALUES (?, ?, ?, ?, ?)
                """, (new_visit_id, doc_type, original_path, sort_order, remark))

            # 恢复序列（同样忽略原 patient_id，只与新就诊关联）
            c.execute("SELECT id, series_uid, series_description, original_folder_path, archived_folder_path, doc_type, remark, sort_order FROM dicom_series_archive WHERE visit_id = ?", (archive_visit_id,))
            series_list = c.fetchall()
            for ser_id, series_uid, series_desc, original_folder, archive_folder, doc_type, remark, sort_order in series_list:
                if archive_folder and os.path.exists(archive_folder):
                    original_dir = Path(original_folder).parent
                    original_dir.mkdir(parents=True, exist_ok=True)
                    shutil.move(archive_folder, original_folder)
                c.execute("""
                    INSERT INTO dicom_series (visit_id, series_uid, series_description, folder_path, doc_type, remark, sort_order, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (new_visit_id, series_uid, series_desc, original_folder, doc_type, remark, sort_order, datetime.now().isoformat()))

            # 删除归档记录
            c.execute("DELETE FROM visits_archive WHERE id = ?", (archive_visit_id,))
            c.execute("DELETE FROM documents_archive WHERE visit_id = ?", (archive_visit_id,))
            c.execute("DELETE FROM dicom_series_archive WHERE visit_id = ?", (archive_visit_id,))
            conn.commit()
            return True, f"成功恢复就诊 ID {archive_visit_id} 到新就诊 ID {new_visit_id}"