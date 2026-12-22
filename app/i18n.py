"""Page labels are translated at render time. Never translate user content."""

import json
from pathlib import Path

_DIR = Path(__file__).parent / "locales"
_CATALOGS = {
    language: json.loads((_DIR / f"{language}.json").read_text(encoding="utf-8"))
    for language in ("en", "vi")
}
_ERRORS = {value: key for key, value in _CATALOGS["vi"].items()}
_CLIENT_KEYS = [
    "knowledge",
    "hookCount",
    "hookInjected",
    "hookBaseline",
    "hookDifference",
    "hookRequests",
    "hookInput",
    "hookOutput",
    "relatedFeatures",
    "menuAdd",
    "menuConflict",
    "menuInvalid",
    "features",
    "featureReport",
    "allFeatures",
    "unclassified",
    "allModules",
    "featureFind",
    "featureFilter",
    "featureLabels",
    "sourcePaths",
    "relatedFlows",
    "emptyPaths",
    "emptyFlows",
    "emptyFeature",
    "descEmpty",
    "featureIntro",
    "unclassifiedHint",
    "emptyUnclassified",
    "catalogMissing",
    "catalogUnreadable",
    "catalogConflict",
    "catalogSkipped",
    "unavailableLabels",
    "featureHint",
    "noFeatures",
    "expandFeature",
    "catalogTitle",
    "allSearch",
    "statusBreakdown",
    "scopeHint",
    "noDetails",
    "unknownCode",
    "treeHint",
    "catalogError",
    "chooseFeature",
    "clearFilters",
    "moduleLabel",
    "noteKey",
    "architecture",
    "badForm",
    "bugSingle",
    "conflict",
    "copied",
    "created",
    "denied",
    "disabled",
    "draft",
    "edit",
    "enabled",
    "expired",
    "expiredSession",
    "exportError",
    "exportMd",
    "exporting",
    "fixed",
    "flowSingle",
    "hybrid",
    "invalidModules",
    "invalidNote",
    "keyword",
    "page",
    "linked",
    "loadError",
    "loading",
    "manualCopy",
    "manyMembers",
    "manyNotes",
    "missing",
    "modelError",
    "network",
    "newNote",
    "noNotes",
    "oneMember",
    "oneNote",
    "open",
    "openCount",
    "pending",
    "projectSaved",
    "proof",
    "recent",
    "removed",
    "resetDone",
    "review",
    "revoked",
    "roleSaved",
    "ruleSingle",
    "running",
    "settings",
    "sleeping",
    "unlinked",
    "verified",
    "workspace",
]


def language(request):
    return "vi" if request.cookies.get("dm_language") == "vi" else "en"


def translate(request, message):
    return _CATALOGS[language(request)].get(_ERRORS.get(message), message)


def template_context(request):
    lang = language(request)
    catalog = _CATALOGS[lang]
    return {
        "language": lang,
        "ui": catalog,
        "messages": {key: catalog[key] for key in _CLIENT_KEYS},
    }
