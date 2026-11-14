"""Verify PDF engine operations against real pinned pikepdf APIs."""
import pytest

pikepdf = pytest.importorskip("pikepdf")

from src.tools.pdf_tools.engines.security_engine import PDFPasswordProtection, SecuritySettings
from src.tools.pdf_tools.engines.enhancement_engine import PDFOptimizer, EnhancementSettings


@pytest.fixture
def source_pdf(tmp_path):
    source = tmp_path / "source.pdf"
    with pikepdf.new() as pdf:
        pdf.add_blank_page()
        pdf.save(source)
    return source


def test_password_protection_preserves_selected_permissions(source_pdf, tmp_path):
    output = tmp_path / "protected.pdf"
    settings = SecuritySettings(
        user_password="reader", owner_password="owner",
        allow_printing=False, allow_modification=False, allow_copying=False,
        allow_annotation=False, allow_form_filling=False, allow_assembly=False,
    )
    result = PDFPasswordProtection()._encrypt_with_pikepdf(str(source_pdf), str(output), settings)
    assert result.success, result.message
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(output)
    with pikepdf.open(output, password="reader") as pdf:
        assert pdf.is_encrypted
        assert not any((pdf.allow.print_lowres, pdf.allow.print_highres,
                        pdf.allow.modify_other, pdf.allow.extract,
                        pdf.allow.modify_annotation, pdf.allow.modify_form,
                        pdf.allow.modify_assembly))


def test_optimization_produces_readable_pdf(source_pdf, tmp_path):
    output = tmp_path / "optimized.pdf"
    result = PDFOptimizer()._optimize_with_pikepdf(
        str(source_pdf), str(output), EnhancementSettings(),
    )
    assert result.success, result.message
    with pikepdf.open(output) as pdf:
        assert len(pdf.pages) == 1
