import base64
import io
import json

import httpx
import openai
import pytest
from PIL import Image, ImageChops

from src import cli, image_pipeline
from src.examples import DATA_DIR
from src.image_pipeline import BriefBook, ProductInput, build_image_plan


@pytest.fixture
def book():
    return BriefBook.model_validate_json((DATA_DIR / "shot_briefs.json").read_bytes())


@pytest.fixture
def luma():
    return ProductInput.model_validate_json((DATA_DIR / "AIGC_LUMA_product.json").read_bytes())


def _png(color: str = "#e5edfa") -> bytes:
    canvas = io.BytesIO()
    Image.new("RGB", (320, 240), color).save(canvas, format="PNG")
    return canvas.getvalue()


def test_layered_luma_and_orbit_shots(book, luma):
    orbit = ProductInput.model_validate_json((DATA_DIR / "AIGC_ORBIT_product.json").read_bytes())
    luma_banner, luma_pdp = build_image_plan(luma, book).shots
    orbit_banner, orbit_pdp = build_image_plan(orbit, book).shots
    assert (luma_banner.color, luma_banner.aspect_ratio) == ("White", "16:9")
    assert (luma_pdp.color, luma_pdp.aspect_ratio) == ("Light Blue", "1:1")
    assert "rail concourse" in luma_banner.variants["v2"].prompt
    assert "relaxed fit" in luma_pdp.variants["v2"].prompt
    assert (orbit_banner.color, orbit_pdp.color) == ("Forest Green", "Silver")
    assert "capacity: 600 mL" in orbit_pdp.variants["v2"].prompt
    assert "screw-top lid" in orbit_banner.variants["v2"].prompt
    assert not any("shirt" in shot.variants["v2"].prompt for shot in (orbit_banner, orbit_pdp))
    assert luma_pdp.recommended_seed == build_image_plan(luma, book).shots[1].recommended_seed


def test_invalid_color_override_is_reported(book, luma):
    luma.product.facts["colors"] = ["Gray"]
    with pytest.raises(ValueError, match="absent from the catalog"):
        build_image_plan(luma, book)


def test_manual_mode_exports_briefs_and_renders_the_final_gallery(tmp_path):
    output = tmp_path / "gallery"
    args = ["images", str(DATA_DIR / "AIGC_LUMA_product.json"), "--output", str(output)]
    assert cli.main(args) == 0
    assert sorted(item.name for item in output.iterdir()) == ["metadata.md", "prompts.json"]
    raw = output / "raw"
    raw.mkdir()
    (raw / "blog_banner_v1.png").write_bytes(_png())
    assert cli.main(args) == 1
    assert not (output / "blog_banner.png").exists()
    for name in ("blog_banner_v2.png", "pdp_image_v1.png", "pdp_image_v2.png"):
        (raw / name).write_bytes(_png())
    assert cli.main(args) == 0
    manifest = json.loads((output / "prompts.json").read_bytes())
    assert manifest["watermark"] == "AI Visual Illustration | AI视觉示意"
    assert len({item["sha256"] for item in manifest["sources"].values()}) == 1
    for image, size in [("blog_banner.png", (1536, 864)), ("pdp_image.png", (1024, 1024))]:
        with Image.open(output / image) as result:
            assert result.size == size
            flat = Image.new("RGB", size, "#e5edfa")
            changed = ImageChops.difference(result, flat).getbbox()
            assert changed[0] > size[0] / 2 and changed[1] > size[1] / 2
    assert (output / "comparison_v1_vs_v2.png").stat().st_size > 1000


def test_api_mode_uses_openai_images_and_records_requests(monkeypatch, book, luma):
    requests = []
    factory = openai.OpenAI
    rendered = base64.b64encode(_png()).decode()

    def transport(request):
        requests.append(request)
        return httpx.Response(200, json={"created": 0, "data": [{"b64_json": rendered}]})

    monkeypatch.setenv("IMAGE_API_KEY", "unit-test")
    monkeypatch.setenv("IMAGE_BASE_URL", "https://image.example/v1")
    monkeypatch.setenv("IMAGE_MODEL", "gpt-image-1")
    monkeypatch.setattr(image_pipeline.openai, "OpenAI", lambda **values: factory(
        **values, http_client=httpx.Client(transport=httpx.MockTransport(transport))
    ))
    images, record = image_pipeline.generate_api_images(build_image_plan(luma, book))
    assert len(images) == 4 and len(record.versions) == 4
    assert all(item.url.path == "/v1/images/generations" for item in requests)
    assert [json.loads(item.content)["size"] for item in requests] == [
        "1536x1024", "1536x1024", "1024x1024", "1024x1024",
    ]
    assert "Avoid:" in record.versions["pdp_image_v2"].prompt
    assert record.versions["pdp_image_v2"].applied_seed is None
