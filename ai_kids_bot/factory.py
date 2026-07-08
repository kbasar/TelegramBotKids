import csv
import datetime
import io
import os
import shutil
import subprocess
import traceback
from typing import Any

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None  # type: ignore[assignment]

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover

    def load_dotenv(*args: Any, **kwargs: Any) -> bool:
        return False


try:
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None

try:
    from google import genai
except ImportError:  # pragma: no cover
    genai = None

try:
    from elevenlabs.client import ElevenLabs
except ImportError:  # pragma: no cover
    ElevenLabs = None

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(SCRIPT_DIR, "..", ".env")
CSV_FILE_PATH = os.path.join(SCRIPT_DIR, "..", "distribution_matrix.csv")
TELEGRAM_API_BASE = "https://api.telegram.org"


def get_telegram_api_url(bot_token: str, method: str) -> str:
    return f"{TELEGRAM_API_BASE}/bot{bot_token}/{method}"


load_dotenv(os.path.abspath(ENV_PATH))

_openai_client = None
gemini_client = None
_eleven_client = None


def get_openai_client():
    global _openai_client
    if _openai_client is not None:
        return _openai_client
    if OpenAI is None:
        raise RuntimeError(
            "OpenAI SDK is unavailable. Install openai to use image generation."
        )
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is missing from environment.")
    _openai_client = OpenAI(api_key=api_key)
    return _openai_client


def get_genai_client():
    global gemini_client
    if gemini_client is not None:
        return gemini_client
    if genai is None:
        raise RuntimeError(
            "google-genai SDK is unavailable. Install google-genai to use Gemini."
        )
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing from environment.")
    gemini_client = genai.Client(api_key=api_key)
    return gemini_client


def get_eleven_client():
    global _eleven_client
    if _eleven_client is not None:
        return _eleven_client
    if ElevenLabs is None:
        raise RuntimeError(
            "ElevenLabs SDK is unavailable. Install elevenlabs to generate audio."
        )
    api_key = os.getenv("ELEVENLABS_API_KEY")
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is missing from environment.")
    _eleven_client = ElevenLabs(api_key=api_key)
    return _eleven_client


class SystemLogger:
    """Manages writing technical logs locally and alerting admins via Telegram."""

    @staticmethod
    def log_failure(target_id: str, error_message: str, stack_trace: str = ""):
        log_dir = os.path.join(SCRIPT_DIR, "logs")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "pipeline_errors.txt")
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with open(log_path, "a", encoding="utf-8") as log_file:
            log_file.write(f"[{timestamp}] TARGET: {target_id}\n")
            log_file.write(f"ERROR: {error_message}\n")
            if stack_trace:
                log_file.write(f"TRACE:\n{stack_trace}\n")
            log_file.write("-" * 60 + "\n")
        print(f"   📝 Trace history logged to: {log_path}")

    @staticmethod
    def notify_admin_channel(
        bot_token: str, chat_id: str, target_id: str, context: str, error_message: str
    ):
        url = get_telegram_api_url(bot_token, "sendMessage")
        alert_text = (
            f"⚠️ *AI Pipeline Alert Notification*\n\n"
            f"• *Target ID:* `{target_id}`\n"
            f"• *Context:* {context}\n"
            f"• *Error Details:* `{error_message}`\n\n"
            f"📌 _System skipped this item. Review your local logs directory for trace dumps._"
        )
        if requests is None:
            print("   ⚠️ Telegram admin alert skipped because requests is unavailable.")
            return
        try:
            requests.post(
                url,
                json={"chat_id": chat_id, "text": alert_text, "parse_mode": "Markdown"},
                timeout=15,
            )
        except Exception as e:
            print(f"   ❌ Critical: Failed to transmit Telegram admin alert: {str(e)}")


class AudioFactory:
    @staticmethod
    def generate_voiceover(text: str, target_id: str) -> str:
        if ElevenLabs is None:
            raise RuntimeError(
                "ElevenLabs SDK is unavailable. Install elevenlabs to generate audio."
            )

        audio_dir = os.path.join(SCRIPT_DIR, "output_audio")
        os.makedirs(audio_dir, exist_ok=True)
        local_output_path = os.path.join(audio_dir, f"{target_id}_voiceover.mp3")

        voice_id = "26615b14-3c66-41e9-9154-1596280459c0"
        audio_generator = get_eleven_client().generate(
            text=text,
            voice=voice_id,
            model="eleven_multilingual_v2",
        )

        with open(local_output_path, "wb") as audio_file:
            for chunk in audio_generator:
                if chunk:
                    audio_file.write(chunk)

        return local_output_path


class MediaFactory:
    @staticmethod
    def generate_image(provider: str, prompt: str) -> str:
        provider = provider.lower().strip()
        if provider == "dalle3":
            res = get_openai_client().images.generate(
                model="dall-e-3", prompt=prompt, n=1, size="1024x1024"
            )
            return getattr(res.data, "url", None) or res.data[0].url
        if provider == "imagen3":
            return "https://example.com"
        raise ValueError(f"Target asset generation engine invalid: {provider}")


class VideoFactory:
    @staticmethod
    def generate_video(provider: str, image_url: str, action: str) -> str:
        provider = provider.lower().strip()
        if provider in {"video_stub", "default", "mock"}:
            return image_url or "https://googleapis.com"
        if provider == "youtube_preview":
            return image_url
        raise ValueError(f"Video provider unsupported: {provider}")


class ContentFactory:
    def __init__(self, csv_path: str, bot_token: str):
        self.csv_path = csv_path
        self.bot_token = bot_token

    def run(self) -> None:
        if not os.path.exists(self.csv_path):
            print(
                f"❌ Execution Blocked: Spreadsheet footprint missing at absolute coordinates: {self.csv_path}"
            )
            return

        rows = self._load_rows_from_csv()
        updated_count = 0
        for row in rows:
            if self._process_row(row):
                updated_count += 1
        self._flush_updates(rows, updated_count)

    def _load_rows_from_csv(self) -> list[dict]:
        rows = []
        with open(self.csv_path, mode="r", encoding="utf-8") as csv_file:
            reader = csv.DictReader(csv_file)
            for row in reader:
                rows.append(dict(row))
        return rows

    def _process_row(self, row: dict) -> bool:
        target = row.get("target_id", "")
        status = row.get("status", "").strip().lower()
        if status != "approved":
            return False

        try:
            clean_text = row.get("script_snippet", "").replace("*", "").replace("🌟", "")
            audio_file_path = AudioFactory.generate_voiceover(clean_text, target)
        except Exception as e:
            SystemLogger.log_failure(target, str(e), traceback.format_exc())
            audio_file_path = ""

        try:
            image_prompt = (
                f"3D animated claymation style educational asset for kids. {row.get('visual_rules', '')} "
                f"Action: {row.get('scene_action', '')}"
            )
            img_url = MediaFactory.generate_image(
                row.get("image_engine", ""), image_prompt
            )
        except Exception as img_err:
            SystemLogger.log_failure(
                target, f"Image Pipeline Drop: {str(img_err)}", traceback.format_exc()
            )
            SystemLogger.notify_admin_channel(
                self.bot_token,
                row.get("chat_id", ""),
                target,
                "Image Factory Phase",
                str(img_err),
            )
            return False

        try:
            vid_url = VideoFactory.generate_video(
                row.get("video_engine", ""), img_url, row.get("scene_action", "")
            )
        except Exception as vid_err:
            SystemLogger.log_failure(
                target, f"Video Pipeline Drop: {str(vid_err)}", traceback.format_exc()
            )
            SystemLogger.notify_admin_channel(
                self.bot_token,
                row.get("chat_id", ""),
                target,
                "Video Factory Phase",
                str(vid_err),
            )
            return False

        success = publish_video_fallback_aware(
            self.bot_token, row, target, vid_url, audio_file_path
        )
        if success:
            row["status"] = "Posted"
            return True

        err_msg = "Content engine failed unrecoverable delivery metrics."
        SystemLogger.log_failure(target, err_msg)
        SystemLogger.notify_admin_channel(
            self.bot_token,
            row.get("chat_id", ""),
            target,
            "Broadcast Distribution Loop",
            err_msg,
        )
        return False

    def _flush_updates(self, rows: list[dict], updated_count: int) -> None:
        if updated_count > 0:
            create_spreadsheet_backup(self.csv_path)
            with open(
                self.csv_path, mode="w", encoding="utf-8", newline=""
            ) as csv_file:
                writer = csv.DictWriter(
                    csv_file, fieldnames=rows[0].keys() if rows else []
                )
                writer.writeheader()
                writer.writerows(rows)


def create_spreadsheet_backup(source_csv_path: str) -> str:
    if not os.path.exists(source_csv_path):
        return ""
    backup_dir = os.path.join(SCRIPT_DIR, "backups")
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = os.path.basename(source_csv_path)
    final_backup_path = os.path.join(
        backup_dir,
        f"{os.path.splitext(base_name)[0]}_{timestamp}{os.path.splitext(base_name)[1]}",
    )
    shutil.copy2(source_csv_path, final_backup_path)
    print(f"   💾 Backup created: {final_backup_path}")
    return final_backup_path


def publish_video_fallback_aware(
    bot_token: str,
    row_data: dict,
    target_id: str,
    web_video_url: str,
    local_audio_path: str,
) -> bool:
    if requests is None:
        raise RuntimeError(
            "Requests library is unavailable. Install requests for Telegram distribution."
        )

    chat_id = row_data.get("chat_id", "")
    caption = row_data.get("script_snippet", "")
    url = get_telegram_api_url(bot_token, "sendVideo")

    try:
        local_stitched_path = stitch_audio_and_video(
            web_video_url, local_audio_path, target_id
        )
        if os.path.exists(local_stitched_path):
            with open(local_stitched_path, "rb") as video_file:
                res = requests.post(
                    url,
                    data={
                        "chat_id": chat_id,
                        "caption": caption,
                        "parse_mode": "Markdown",
                    },
                    files={"video": video_file},
                    timeout=90,
                )
                return res.status_code == 200
    except Exception as e:
        SystemLogger.log_failure(
            target_id, f"FFmpeg processing crashed: {str(e)}", traceback.format_exc()
        )

    if (
        not web_video_url
        or web_video_url.startswith("[")
        or "example.com" in web_video_url
    ):
        return False

    try:
        video_stream = requests.get(web_video_url, stream=True, timeout=30)
        video_stream.raise_for_status()
        video_buffer = io.BytesIO(video_stream.content)
        fallback_caption = f"{caption}\n\n_#AudioFallbackActive_"

        res = requests.post(
            url,
            data={
                "chat_id": chat_id,
                "caption": fallback_caption,
                "parse_mode": "Markdown",
            },
            files={"video": ("lesson.mp4", video_buffer, "video/mp4")},
            timeout=60,
        )
        return res.status_code == 200
    except Exception as e:
        SystemLogger.log_failure(
            target_id,
            f"Strategy B stream crash exception: {str(e)}",
            traceback.format_exc(),
        )
        return False


def stitch_audio_and_video(
    video_url: str, local_audio_path: str, target_id: str
) -> str:
    output_dir = os.path.join(SCRIPT_DIR, "output_final_videos")
    os.makedirs(output_dir, exist_ok=True)
    final_output_path = os.path.join(output_dir, f"{target_id}_final_lesson.mp4")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            video_url,
            "-i",
            local_audio_path,
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-shortest",
            final_output_path,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return final_output_path
