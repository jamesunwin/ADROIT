"""CC5-01 (1.0.2): every test, in any folder and any module order, has its own model and experimental library."""
from __future__ import annotations


def test_a_test_outside_the_ui_folder_has_its_own_libraries(tmp_path) -> None:
    from adroit.core.config import get_settings
    settings = get_settings()
    assert settings.model_library_dir == tmp_path / "model_library"
    assert settings.experimental_library_dir == tmp_path / "experimental_library"
