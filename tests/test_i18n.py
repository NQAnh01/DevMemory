import re
from pathlib import Path

from app import i18n


def test_catalogs_cover_page_and_script_labels():
    root = Path(i18n.__file__).parent
    en, vi = i18n._CATALOGS["en"], i18n._CATALOGS["vi"]
    assert en.keys() == vi.keys()
    assert all(text.strip() for catalog in [en, vi] for text in catalog.values())
    assert set(i18n._CLIENT_KEYS) <= en.keys()
    for pattern, available in [
        ("templates/*.html", en),
        ("static/*.js", i18n._CLIENT_KEYS),
    ]:
        for file in root.glob(pattern):
            keys = set(re.findall(r"\bui\.(\w+)", file.read_text(encoding="utf-8")))
            assert not keys.difference(available), file.name
