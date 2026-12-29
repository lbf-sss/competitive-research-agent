"""Evidence questions and admissible source IDs for this research brief."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Check:
    id: str
    subject: str
    dimension: str
    question: str
    sources: tuple[str, ...]
    ceiling: str = "documented"
    boundary: str = ""


PRODUCTS = {
    "Pippit": "pippit",
    "CapCut": "capcut",
    "invideo AI": "invideo",
    "Symphony": "symphony",
}
DIMENSIONS = {
    "input": "What inputs and first draft workflow does the product documentation describe?",
    "edit": "What editing actions after the first draft does the documentation describe?",
    "delivery": "State only the documented export, share or account handoff endpoint. Omit editing actions.",
    "cost": "What is the documented subscription, credits or access model?",
}
PRODUCT_SOURCES = {
    "Pippit": ((1, 2), (1,), (1,), (3,)),
    "CapCut": ((4,), (4, 5), (4, 5), (5,)),
    "invideo AI": ((6,), (6,), (6,), (7,)),
    "Symphony": ((8, 9), (9,), (9,), (8,)),
}

CHECKS = tuple(
    Check(f"{prefix}.{dimension}", product, dimension, f"{product} {question}",
          tuple(f"S{number:02}" for number in source_numbers))
    for product, prefix in PRODUCTS.items()
    for (dimension, question), source_numbers in zip(DIMENSIONS.items(), PRODUCT_SOURCES[product], strict=True)
) + (
    Check("symphony.url", "Symphony", "URL 入口",
          "Symphony launch product URL ingestion current target account availability",
          ("S10", "S09"), "limited",
          "发布博客曾描述 URL 入口，目标账号当前可用性待实测。"),
    Check("symphony.organic", "Symphony", "自然流量 Shop 发布",
          "Symphony Ads Manager sync versus organic TikTok Shop item-linked publishing",
          ("S09",), "unknown",
          "Ads Manager 同步属于广告交接，当前材料未证实自然流量挂品发布。"),
    Check("pippit.partial_edit", "Pippit", "事实溯源与局部重做",
          "Pippit field-level claim provenance and partial regeneration preserve unrelated scenes",
          ("S01",), "unknown",
          "产品说明覆盖 Quick Edit。字段溯源和保留无关镜头的局部重做待账号实测。"),
    Check("symphony.translation", "Symphony", "本地化",
          "Documented translation and dubbing features", ("S08",)),
    Check("shop.policy", "TikTok Shop US", "商品一致性",
          "US Shop AIGC policy actual product detail page and evidence", ("S12",)),
    Check("shop.disclosure", "TikTok Shop US", "AI 内容披露",
          "US Shop disclosure where required", ("S13",)),
    Check("shop.precheck", "TikTok Shop US", "现有成片预检",
          "US Shop Video Pre-Check location policy warnings fixes resubmission limitations",
          ("S14",), boundary="预检针对提交的视频，干净结果也无法保证后续无违规。"),
)
INTERVENTIONS = {
    "draft_speed": "缩短首版生成时间",
    "grounded_revision": "商品事实溯源与局部修正",
    "translation": "多语言翻译与配音",
}
