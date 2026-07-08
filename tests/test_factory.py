import os
import tempfile
import unittest
from unittest.mock import patch

from ai_kids_bot import factory


class TestFactory(unittest.TestCase):
    def test_get_telegram_api_url(self):
        self.assertEqual(
            factory.get_telegram_api_url("abc123", "sendMessage"),
            "https://api.telegram.org/botabc123/sendMessage",
        )

    def test_create_spreadsheet_backup_creates_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = os.path.join(tmpdir, "test.csv")
            with open(src_path, "w", encoding="utf-8") as src_file:
                src_file.write("target_id,status,chat_id,script_snippet\n")
                src_file.write("t1,approved,100,Hello world\n")

            original_script_dir = factory.SCRIPT_DIR
            factory.SCRIPT_DIR = tmpdir
            try:
                dest_path = factory.create_spreadsheet_backup(src_path)
                self.assertTrue(os.path.exists(dest_path))
                self.assertTrue(os.path.basename(dest_path).startswith("test_"))
                self.assertTrue(os.path.basename(dest_path).endswith(".csv"))
            finally:
                factory.SCRIPT_DIR = original_script_dir

    def test_content_factory_updates_approved_row_status(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "matrix.csv")
            with open(csv_path, "w", encoding="utf-8") as csv_file:
                csv_file.write(
                    "target_id,status,chat_id,script_snippet,visual_rules,scene_action,image_engine,video_engine\n"
                )
                csv_file.write("t1,approved,100,Hello,*stars*,run,dalle3,video_stub\n")

            with patch.object(
                factory.AudioFactory,
                "generate_voiceover",
                return_value=os.path.join(tmpdir, "audio.mp3"),
            ):
                with patch.object(
                    factory.MediaFactory,
                    "generate_image",
                    return_value="https://image.example.com",
                ):
                    with patch.object(
                        factory.VideoFactory,
                        "generate_video",
                        return_value="https://video.example.com",
                    ):
                        with patch.object(
                            factory, "publish_video_fallback_aware", return_value=True
                        ):
                            with patch.object(
                                factory,
                                "create_spreadsheet_backup",
                                return_value=os.path.join(tmpdir, "backup.csv"),
                            ):
                                factory.ContentFactory(csv_path, "token123").run()

            with open(csv_path, "r", encoding="utf-8") as csv_file:
                contents = csv_file.read()
                self.assertIn("Posted", contents)

    def test_content_factory_skips_non_approved_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "matrix.csv")
            with open(csv_path, "w", encoding="utf-8") as csv_file:
                csv_file.write(
                    "target_id,status,chat_id,script_snippet,visual_rules,scene_action,image_engine,video_engine\n"
                )
                csv_file.write(
                    "t1,pending,100,Hello world,rule,act,dalle3,video_stub\n"
                )

            with patch.object(
                factory.AudioFactory,
                "generate_voiceover",
                return_value=os.path.join(tmpdir, "audio.mp3"),
            ):
                with patch.object(
                    factory.MediaFactory,
                    "generate_image",
                    return_value="https://image.example.com",
                ):
                    with patch.object(
                        factory.VideoFactory,
                        "generate_video",
                        return_value="https://video.example.com",
                    ):
                        with patch.object(
                            factory, "publish_video_fallback_aware", return_value=True
                        ):
                            factory.ContentFactory(csv_path, "token123").run()

            with open(csv_path, "r", encoding="utf-8") as csv_file:
                contents = csv_file.read()
                self.assertIn("pending", contents)
                self.assertNotIn("Posted", contents)


if __name__ == "__main__":
    unittest.main()
