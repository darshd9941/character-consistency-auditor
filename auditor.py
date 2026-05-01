"""Core comparison engine using Claude API vision."""

import base64
import json
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from PIL import Image

load_dotenv()

CHECKLIST_ITEMS = [
    "face_shape",
    "hair_style",
    "hair_color",
    "eye_color",
    "skin_tone",
    "outfit",
    "accessories",
    "props",
    "lighting",
    "background",
]

SYSTEM_PROMPT = (
    "You are a professional character consistency auditor. "
    "You will receive a reference image of a canonical character and a generated image. "
    "Compare them strictly on each checklist dimension below. "
    "For every item return a drift score from 0.0 (identical) to 1.0 (completely different) "
    "and a short textual description of the difference.\n\n"
    "Checklist dimensions: face_shape, hair_style, hair_color, eye_color, skin_tone, "
    "outfit, accessories, props, lighting, background.\n\n"
    "Respond ONLY with valid JSON in this exact schema:\n"
    "{\n"
    '  "comparisons": [\n'
    '    {"item": "<dimension_name>", "score": <0.0-1.0>, "description": "<drift description>"},\n'
    "    ...\n"
    "  ],\n"
    '  "overall_score": <0.0-1.0>,\n'
    '  "summary": "<one-paragraph overall drift summary>"\n'
    "}"
)

USER_PROMPT = (
    "Reference image is the canonical character. "
    "Compare the second image against it on every checklist dimension. "
    "Return the structured JSON comparison."
)


def _encode_image(image_path: str) -> tuple[str, str]:
    ext = Path(image_path).suffix.lower()
    media_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
    media_type = media_map.get(ext, "image/png")
    with open(image_path, "rb") as f:
        data = base64.standard_b64encode(f.read()).decode("utf-8")
    return data, media_type


def _load_pil(path: str) -> Image.Image:
    return Image.open(path)


def compare_images(
    reference_path: str,
    generated_path: str,
    *,
    checklist_items: Optional[list[str]] = None,
    model: str = "claude-sonnet-4-20250514",
) -> dict:
    """Compare a single generated image against the reference. Returns parsed JSON."""
    import anthropic

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set in environment or .env file")

    client = anthropic.Anthropic(api_key=api_key)

    ref_data, ref_media = _encode_image(reference_path)
    gen_data, gen_media = _encode_image(generated_path)

    items = checklist_items or CHECKLIST_ITEMS
    system = SYSTEM_PROMPT.replace(
        "face_shape, hair_style, hair_color, eye_color, skin_tone, outfit, accessories, props, lighting, background",
        ", ".join(items),
    )

    response = client.messages.create(
        model=model,
        max_tokens=2048,
        system=system,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Reference (canonical) image:"},
                    {"type": "image", "source": {"type": "base64", "media_type": ref_media, "data": ref_data}},
                    {"type": "text", "text": "Generated image to compare:"},
                    {"type": "image", "source": {"type": "base64", "media_type": gen_media, "data": gen_data}},
                    {"type": "text", "text": USER_PROMPT},
                ],
            }
        ],
    )

    raw = response.content[0].text
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    return json.loads(raw)


def audit_batch(
    reference_path: str,
    generated_folder: str,
    *,
    output_path: Optional[str] = None,
    checklist_items: Optional[list[str]] = None,
    model: str = "claude-sonnet-4-20250514",
) -> dict:
    """Audit every image in *generated_folder* against *reference_path*.

    Returns the full report dict. Optionally writes JSON to *output_path*.
    """
    gen_dir = Path(generated_folder)
    if not gen_dir.is_dir():
        raise NotADirectoryError(f"{generated_folder} is not a directory")

    extensions = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    images = sorted(p for p in gen_dir.iterdir() if p.suffix.lower() in extensions)

    if not images:
        raise FileNotFoundError(f"No image files found in {generated_folder}")

    report = {
        "reference": str(Path(reference_path).resolve()),
        "generated_folder": str(gen_dir.resolve()),
        "results": [],
        "summary": {},
    }

    for img_path in images:
        print(f"Auditing: {img_path.name} ...")
        result = compare_images(
            str(reference_path),
            str(img_path),
            checklist_items=checklist_items,
            model=model,
        )
        result["filename"] = img_path.name
        result["path"] = str(img_path.resolve())
        report["results"].append(result)

    scores = [r.get("overall_score", 0.0) for r in report["results"]]
    report["summary"] = {
        "total_images": len(scores),
        "average_drift": round(sum(scores) / len(scores), 4) if scores else 0.0,
        "max_drift": round(max(scores), 4) if scores else 0.0,
        "min_drift": round(min(scores), 4) if scores else 0.0,
        "drift_threshold": 0.3,
        "flagged_images": [
            r["filename"] for r in report["results"] if r.get("overall_score", 0.0) > 0.3
        ],
    }

    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"Report saved to {out}")

    return report
