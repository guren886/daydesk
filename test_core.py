import tempfile
import unittest
from pathlib import Path

import daydesk as app


class CoreTests(unittest.TestCase):
    def test_classify_and_scan(self):
        self.assertEqual(app.classify_file(Path("a.mp4")), "视频")
        self.assertEqual(app.classify_file(Path("a.PDF")), "文档")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "a.mp4").write_bytes(b"same")
            (folder / "b.mp4").write_bytes(b"same")
            (folder / "notes.txt").write_text("hello", encoding="utf-8")
            scan = app.scan_folder(folder)
            self.assertEqual(scan["total_files"], 3)
            self.assertEqual(len(app.find_duplicates(folder)), 1)

    def test_daily_task_reset(self):
        data = app.default_data()
        data["tasks"] = [{"text": "交报告", "done": True}]
        data["last_task_date"] = "2026-12-25"
        self.assertTrue(app.ensure_daily_tasks(data, today="2026-12-26"))
        self.assertFalse(data["tasks"][0]["done"])

    def test_organize_skips_partial_and_undo_stack(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "video.mp4.part").write_bytes(b"partial")
            (folder / "a.txt").write_text("a", encoding="utf-8")
            plan = app.organize_plan(folder)
            self.assertEqual([Path(p["src"]).name for p in plan], ["a.txt"])
            old_undo = app.UNDO_FILE
            (folder / "app-data").mkdir()
            app.UNDO_FILE = folder / "app-data" / "undo_log.json"
            try:
                app.apply_organize(plan)
                (folder / "b.txt").write_text("b", encoding="utf-8")
                app.apply_organize(app.organize_plan(folder))
                self.assertEqual(app.undo_last_organize(), 1)
                self.assertTrue((folder / "b.txt").exists())
                self.assertEqual(app.undo_last_organize(), 1)
                self.assertTrue((folder / "a.txt").exists())
            finally:
                app.UNDO_FILE = old_undo

    def test_batch_rename_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "照片.jpg").write_bytes(b"jpg")
            (folder / "报告.docx").write_bytes(b"doc")
            plan = app.batch_rename_plan(folder, "旅行", add_date=True)
            self.assertEqual(len(plan), 2)
            self.assertTrue(all("旅行_" in Path(p["dest"]).name for p in plan))
            dest = folder / "backup"
            backup = app.backup_plan(folder, dest)
            self.assertGreaterEqual(len(backup), 2)
            result = app.apply_backup(backup)
            self.assertEqual(result["copied"], len(backup))
            self.assertEqual(app.backup_plan(folder, dest), [])

    def test_text_tools_and_password(self):
        self.assertEqual(app.clean_text(" a \n\n b ", "trim"), "a\nb")
        self.assertEqual(app.clean_text("a\na\nb", "dedupe_lines"), "a\nb")
        self.assertEqual(app.clean_text('{"a":1}', "json"), '{\n  "a": 1\n}')
        password = app.generate_password(20)
        self.assertEqual(len(password), 20)
        self.assertTrue(any(c.isdigit() for c in password))

    def test_file_search_old_empty_and_organize_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "旅行照片.jpg").write_bytes(b"jpg")
            (folder / "报告.docx").write_bytes(b"doc")
            (folder / "空目录").mkdir()
            self.assertEqual(len(app.search_files(folder, "旅行")), 1)
            self.assertEqual(len(app.empty_folders(folder)), 1)
            self.assertTrue(app.old_files(folder, days=1) == [])
            month_plan = app.organize_plan(folder, mode="month")
            self.assertTrue(all("_DayDesk整理" in p["dest"] for p in month_plan))

    def test_link_tools_tasks_reminders_and_verify_backup(self):
        text = "看 https://example.com/a?utm_source=x&id=1 联系 test@example.com 13800138000"
        self.assertIn("https://example.com/a?utm_source=x&id=1", app.clean_text(text, "extract_links"))
        self.assertEqual(app.clean_text(text, "clean_links").split()[1], "https://example.com/a?id=1")
        contacts = app.clean_text(text, "extract_contacts")
        self.assertIn("test@example.com", contacts)
        self.assertIn("13800138000", contacts)
        tasks = [
            {"text": "低", "priority": "低", "done": False},
            {"text": "高", "priority": "高", "done": False},
        ]
        self.assertEqual(sorted(tasks, key=app.task_sort_key)[0]["text"], "高")
        from datetime import datetime

        self.assertTrue(app.reminder_should_fire({"time": "09:00", "repeat": "每天"}, datetime(2026, 12, 28, 9, 0)))
        self.assertFalse(app.reminder_should_fire({"time": "09:00", "repeat": "工作日"}, datetime(2026, 12, 27, 9, 0)))
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / "src", Path(tmp) / "dest"
            src.mkdir()
            (src / "a.txt").write_text("a", encoding="utf-8")
            result = app.verify_backup(src, dest)
            self.assertEqual(result["missing"], 1)

    def test_corrupt_data_is_backed_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_data = app.DATA_FILE
            app.DATA_FILE = Path(tmp) / "data.json"
            try:
                app.DATA_FILE.write_text("{bad json", encoding="utf-8")
                data = app.load_data()
                self.assertIn("tasks", data)
                self.assertEqual(len(list(Path(tmp).glob("data.corrupt-*.json"))), 1)
            finally:
                app.DATA_FILE = old_data


if __name__ == "__main__":
    unittest.main()
