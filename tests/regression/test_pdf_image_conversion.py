"""Exercise the Pillow fallback with actual image files and failed writes."""

from datetime import datetime

import pytest

from src.tools.pdf_tools.engines import conversion_engine as engine


def convert(paths, output):
    return engine.ImageToPDFConverter()._images_to_pdf_pil(
        [str(path) for path in paths], str(output), engine.ConversionSettings(), datetime.now()
    )


def test_missing_images_do_not_report_existing_output_as_success(tmp_path):
    output = tmp_path / "existing.pdf"
    output.write_bytes(b"existing document")
    result = convert([tmp_path / "missing.png"], output)
    assert not result.success
    assert result.output_path is None
    assert output.read_bytes() == b"existing document"


def test_pillow_converts_rgb_and_transparent_images(tmp_path):
    fitz = pytest.importorskip("fitz")
    paths = []
    for mode in ("RGB", "RGBA"):
        path = tmp_path / f"{mode}.png"
        with engine.Image.new(mode, (20, 30), "red") as image:
            image.save(path)
        paths.append(path)
    output = tmp_path / "images.pdf"
    result = convert(paths, output)
    assert result.success, result.message
    assert result.page_count == 2
    with fitz.open(output) as document:
        assert len(document) == 2


@pytest.mark.parametrize("fail_save", [False, True])
def test_converted_images_are_closed_after_save(tmp_path, monkeypatch, fail_save):
    path = tmp_path / "image.png"
    with engine.Image.new("RGB", (10, 10)) as source:
        source.save(path)
    converted = []
    original_convert = engine.Image.Image.convert

    def record_conversion(self, *args, **kwargs):
        image = original_convert(self, *args, **kwargs)
        converted.append(image)
        return image

    monkeypatch.setattr(engine.Image.Image, "convert", record_conversion)
    if fail_save:
        def failed_save(*args, **kwargs):
            raise OSError("write failed")
        monkeypatch.setattr(engine.Image.Image, "save", failed_save)
    result = convert([path], tmp_path / "output.pdf")
    assert result.success is not fail_save
    assert converted
    for image in converted:
        with pytest.raises(ValueError, match="closed image"):
            image.getpixel((0, 0))
