import time
import asyncio
from typing import List, Dict, Any
from backend.app.models.adapter import BaseModelAdapter
import httpx
import base64
import logging
from io import BytesIO
from PIL import Image

logger = logging.getLogger(__name__)

# 重试配置（与 OpenAIAdapter 对齐）
MAX_RETRIES = 3
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
BASE_DELAY = 1.0


class SDWebUIAdapter(BaseModelAdapter):
    """Stable Diffusion WebUI API 适配器（支持文生图/图生图），含指数退避重试"""

    @property
    def adapter_type(self) -> str:
        return "sd_webui"

    async def predict(self, inputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        results = []
        client = httpx.AsyncClient(
            base_url=self.api_base or "http://localhost:7860",
            timeout=120.0
        )

        for item in inputs:
            start_time = time.time()
            last_error = None
            for attempt in range(MAX_RETRIES + 1):
                try:
                    prompt = item.get("prompt", item.get("text", ""))
                    negative_prompt = item.get("negative_prompt", "")
                    init_image = item.get("init_image")  # base64 或文件路径

                    payload = {
                        "prompt": prompt,
                        "negative_prompt": negative_prompt,
                        "steps": item.get("steps", 20),
                        "cfg_scale": item.get("cfg_scale", 7.0),
                        "width": item.get("width", 512),
                        "height": item.get("height", 512),
                        "sampler_name": item.get("sampler", "DPM++ 2M Karras"),
                        "batch_size": 1,
                        "n_iter": 1,
                    }

                    endpoint = "/sdapi/v1/txt2img"
                    if init_image:
                        endpoint = "/sdapi/v1/img2img"
                        payload["init_images"] = [init_image]
                        payload["denoising_strength"] = item.get("denoising_strength", 0.75)

                    response = await client.post(endpoint, json=payload)

                    # 限流/服务端错误自动重试
                    if response.status_code in RETRYABLE_STATUS_CODES and attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2 ** attempt)
                        retry_after = response.headers.get("retry-after")
                        if retry_after:
                            try:
                                delay = float(retry_after)
                            except ValueError:
                                pass
                        logger.warning(f"SDWebUI API error ({response.status_code}), retry {attempt+1}/{MAX_RETRIES} after {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue

                    response.raise_for_status()
                    data = response.json()

                    images = data.get("images", [])
                    info = data.get("info", "")
                    latency = round(time.time() - start_time, 3)

                    # 将 base64 图片转为 PIL Image
                    pil_images = []
                    for img_b64 in images:
                        img_data = base64.b64decode(img_b64)
                        pil_images.append(Image.open(BytesIO(img_data)))

                    results.append({
                        "output": images[0] if images else "",
                        "images": pil_images,
                        "metadata": {
                            "info": info,
                            "prompt": prompt,
                            "image_count": len(images),
                            "latency": latency,
                            # SD WebUI 不涉及 token，显式设为 0 以保持元数据契约一致
                            "prompt_tokens": 0,
                            "completion_tokens": 0,
                            "total_tokens": 0,
                        }
                    })
                    break  # 成功，跳出重试循环

                except httpx.HTTPStatusError as e:
                    last_error = e
                    if e.response.status_code in RETRYABLE_STATUS_CODES and attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2 ** attempt)
                        logger.warning(f"SDWebUI HTTP {e.response.status_code}, retry {attempt+1}/{MAX_RETRIES} after {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue
                    results.append({"output": "", "images": [], "metadata": {"error": str(e)}})
                    break

                except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout) as e:
                    last_error = e
                    if attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2 ** attempt)
                        logger.warning(f"SDWebUI connection error ({type(e).__name__}), retry {attempt+1}/{MAX_RETRIES} after {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue
                    results.append({"output": "", "images": [], "metadata": {"error": str(e)}})
                    break

                except Exception as e:
                    results.append({"output": "", "images": [], "metadata": {"error": str(e)}})
                    break
            else:
                # 所有重试都失败
                results.append({"output": "", "images": [], "metadata": {"error": f"All {MAX_RETRIES} retries failed: {last_error}"}})

        await client.aclose()
        return results
