from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
import numpy as np
from PIL import Image
import base64
from io import BytesIO


class ImageSimilarityMetric(BaseMetric):
    """图像相似度指标：基于 MSE 和简化 SSIM 评估文生图/图生图复刻效果"""

    @property
    def metric_id(self) -> str:
        return "image_similarity"

    @property
    def name(self) -> str:
        return "图像相似度"

    @property
    def description(self) -> str:
        return """计算生成图像与参考图像的结构相似度（MSE + 简化 SSIM）。
公式：SSIM = (2μₓμᵧ+c₁)(2σₓᵧ+c₂) / ((μₓ²+μᵧ²+c₁)(σₓ²+σᵧ²+c₂))
值域：[0, 1]，越接近 1 越相似"""

    @property
    def category(self) -> str:
        return "multimodal"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["multimodal"]

    def _to_image(self, obj: Any) -> Image.Image:
        """将各种输入格式转为 PIL Image"""
        if isinstance(obj, Image.Image):
            return obj
        if isinstance(obj, str) and obj.startswith("data:image"):
            # data URI
            b64 = obj.split(",")[1]
            return Image.open(BytesIO(base64.b64decode(b64)))
        if isinstance(obj, str):
            # base64 字符串
            return Image.open(BytesIO(base64.b64decode(obj)))
        if isinstance(obj, bytes):
            return Image.open(BytesIO(obj))
        raise ValueError(f"Unsupported image type: {type(obj)}")

    def _compute_ssim_simple(self, img1: Image.Image, img2: Image.Image) -> float:
        """简化的 SSIM：基于均值、方差和协方差"""
        arr1 = np.array(img1.convert("L"), dtype=np.float64)
        arr2 = np.array(img2.convert("L"), dtype=np.float64)

        mu1 = arr1.mean()
        mu2 = arr2.mean()
        sigma1 = arr1.std()
        sigma2 = arr2.std()
        sigma12 = ((arr1 - mu1) * (arr2 - mu2)).mean()

        k1, k2 = 0.01, 0.03
        L = 255.0
        c1 = (k1 * L) ** 2
        c2 = (k2 * L) ** 2

        ssim = ((2 * mu1 * mu2 + c1) * (2 * sigma12 + c2)) / ((mu1**2 + mu2**2 + c1) * (sigma1**2 + sigma2**2 + c2))
        return float(np.clip(ssim, -1.0, 1.0))

    def _compute_text_similarity(self, text1: str, text2: str) -> float:
        """基于 Jaccard 系数的文本相似度（作为图像对比的回退）"""
        s1 = set(text1.lower().split())
        s2 = set(text2.lower().split())
        if not s1 or not s2:
            return 0.0
        intersection = len(s1 & s2)
        union = len(s1 | s2)
        return intersection / union if union > 0 else 0.0

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"mse": 0.0, "ssim": 0.0, "text_similarity": 0.0}

        mse_list = []
        ssim_list = []
        text_sim_list = []

        for item in parsed_results:
            pred = item.get("output") or item.get("images", [None])[0]
            ref = item.get("reference", {})
            ref_img = ref.get("image") or ref.get("reference_image")

            # 尝试图像比较（模型输出为图像时）
            image_compared = False
            if pred is not None and ref_img is not None:
                try:
                    img1 = self._to_image(pred).convert("RGB").resize((512, 512))
                    img2 = self._to_image(ref_img).convert("RGB").resize((512, 512))

                    arr1 = np.array(img1, dtype=np.float64)
                    arr2 = np.array(img2, dtype=np.float64)

                    mse = np.mean((arr1 - arr2) ** 2)
                    mse_list.append(float(mse))

                    ssim = self._compute_ssim_simple(img1, img2)
                    ssim_list.append(ssim)
                    image_compared = True
                except Exception:
                    pass

            # 回退：文本描述相似度（模型输出为文本描述时）
            if not image_compared:
                pred_text = str(item.get("output", "")).strip()
                ref_text = str(ref.get("caption", ref.get("text", ref.get("description", ref.get("answer", ""))))).strip()
                if pred_text and ref_text:
                    sim = self._compute_text_similarity(pred_text, ref_text)
                    text_sim_list.append(sim)

        result = {
            "mse": round(sum(mse_list) / len(mse_list), 4) if mse_list else 0.0,
            "ssim": round(sum(ssim_list) / len(ssim_list), 4) if ssim_list else 0.0,
            "text_similarity": round(sum(text_sim_list) / len(text_sim_list), 4) if text_sim_list else 0.0,
        }
        return result
