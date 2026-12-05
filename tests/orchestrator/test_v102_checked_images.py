"""PR-06 (1.0.2, 2026-11-27): a stored image is sent to a model as the bytes that were checked, never read again from
its path, so an image replaced, or replaced and restored, after its check cannot be shown in its place; the record
check's receipt binds the SHA-256 of what was sent. Offline: a fake client, no provider call."""
from __future__ import annotations

import base64
import hashlib
from io import BytesIO
from types import SimpleNamespace

import pytest

from adroit.agents.llm import _attach_images, _image_block
from adroit.core.images import ImageBytes
from adroit.library.experimental import ExperimentalCatalog
from adroit.library.personal import Catalog


def _png(colour: tuple[int, int, int]) -> bytes:
    from PIL import Image
    out = BytesIO()
    Image.new("RGB", (4, 4), colour).save(out, format="PNG")
    return out.getvalue()


A, B = _png((255, 0, 0)), _png((0, 0, 255))


def _sent(block: dict) -> bytes:
    return base64.standard_b64decode(block["source"]["data"])


def _stored(catalog, asset):
    return catalog.root / "assets" / f"{asset.sha256}{asset.suffix}"


@pytest.mark.parametrize("which", ["experimental", "model_library"])
def test_the_checked_bytes_are_sent_after_a_restored_or_lasting_replacement(tmp_path, which) -> None:
    catalog = ExperimentalCatalog(tmp_path / "x") if which == "experimental" else Catalog(tmp_path / "m")
    asset = catalog.asset_bytes("page.png", A, "page_preview" if which == "experimental" else "image")
    checked = catalog.asset_image(asset)                         # unchanged: A, checked
    assert checked.data == A and checked.sha256 == asset.sha256
    stored = _stored(catalog, asset)
    stored.write_bytes(B)                                        # replaced after the check ...
    block = _image_block(checked)
    stored.write_bytes(A)                                        # ... and restored: A→B→A
    assert _sent(block) == A and block["source"]["media_type"] == "image/png"
    stored.write_bytes(B)                                        # a lasting replacement is refused at the check
    with pytest.raises(ValueError, match="integrity|modified|size changed"):
        catalog.asset_image(asset)
    convo = _attach_images([{"role": "user", "content": "read the figure"}], [checked])
    assert _sent(convo[0]["content"][1]) == A                    # the encoder sends the checked bytes, not the file's


def test_a_record_check_sends_and_binds_the_bytes_it_checked(tmp_path, monkeypatch) -> None:
    """The record check's page image: replaced with B after ``sources`` checked A, the model is shown A and the receipt
    names A's hash."""
    from adroit.orchestrator import experimental_extraction, record_check
    catalog = ExperimentalCatalog(tmp_path / "x")
    image = catalog.asset_bytes("page.png", A, "page_preview")
    unit = SimpleNamespace(unit_id="u1", source_name="paper.pdf", page=3, row_low=None, row_high=None, text="Fig. 3",
                           image=image, asset_sha256="a" * 64)
    monkeypatch.setattr(experimental_extraction, "source_units", lambda *a, **k: [unit])
    checker = record_check.RecordChecker(catalog, search=lambda *a, **k: [], lookup=lambda *a, **k: {})
    value = {"scientific": {"claims": [{"sources": [{"asset_sha256": "a" * 64, "page": 3, "method": "visual"}]}]}}
    _, images = checker.sources("rev", value, "claude-opus-5-5")
    assert [i.sha256 for i in images] == [hashlib.sha256(A).hexdigest()]
    _stored(catalog, image).write_bytes(B)
    sent = _attach_images([{"role": "user", "content": "check"}], images)
    assert _sent(sent[0]["content"][1]) == A
    assert isinstance(images[0], ImageBytes)
