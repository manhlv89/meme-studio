from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")

    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"

    # Ảnh và TTS: để trống base_url/api_key thì dùng lại giá trị của LLM.
    # Không có key thì dùng provider mẫu offline (ảnh placeholder, giọng im lặng).
    image_base_url: str = ""
    image_api_key: str = ""
    image_model: str = "gpt-image-1"
    image_size: str = "1024x1536"
    image_style_prefix: str = (
        "Flat vector meme illustration, vertical 9:16, high contrast, "
        "lemon-yellow and black palette, expressive big-eyed cartoon characters, "
        "minimal background, no text. "
    )

    tts_base_url: str = ""
    tts_api_key: str = ""
    tts_model: str = "gpt-4o-mini-tts"
    tts_voices: str = "alloy,nova,onyx,echo"  # gán lần lượt cho từng nhân vật

    motion_enabled: bool = True  # tạo clip zoom/pan từ ảnh bằng FFmpeg

    # V3: đăng bài qua API chính thức. Redirect URI phải trùng khớp với URI đã khai báo trong app.
    oauth_port: int = 8765
    ai_content_label: bool = True  # gắn nhãn nội dung AI khi nền tảng hỗ trợ

    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    tiktok_scopes: str = "user.info.basic,video.publish,video.list"
    tiktok_redirect_uri: str = ""  # mặc định http://localhost:{oauth_port}/callback/tiktok

    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_graph_version: str = "v27.0"
    meta_scopes: str = (
        "instagram_basic,instagram_content_publish,instagram_manage_insights,"
        "pages_show_list,pages_read_engagement"
    )
    meta_redirect_uri: str = ""  # mặc định http://localhost:{oauth_port}/callback/instagram

    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    font_path: str = ""

    data_dir: Path = ROOT / "data"
    output_dir: Path = ROOT / "output"
    logs_dir: Path = ROOT / "logs"
    brand_preset: Path = ROOT / "config" / "brand_presets" / "nao_ca_vang.json"


settings = Settings()
