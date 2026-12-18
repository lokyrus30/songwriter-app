import io
import json
import re
import zipfile
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sanitize_filename(name: str, default: str = "song") -> str:
    value = str(name or "")
    value = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]', " ", value)
    value = re.sub(r"[^\w\s.-]", "", value, flags=re.UNICODE)
    value = re.sub(r"\s+", " ", value).strip()
    value = value[:60].strip()
    return value or default


def build_export_meta(
    brief: str = "", provider: str = "", version: str = ""
) -> dict:
    return {
        "exported_at": _now_iso(),
        "brief": (brief or "")[:300],
        "provider": provider or "",
        "version": version or "",
    }


def _meta_lines(meta: dict | None) -> list[str]:
    if not meta:
        return []
    lines = []
    exported_at = meta.get("exported_at") or meta.get("date") or ""
    if exported_at:
        lines.append(f"Дата: {exported_at}")
    brief = str(meta.get("brief", "") or "").strip()
    if brief:
        lines.append(f"Бриф: {brief[:300]}")
    version = str(meta.get("version", "") or "").strip()
    if version:
        lines.append(f"Версия: {version}")
    provider = str(meta.get("provider", "") or "").strip()
    if provider:
        lines.append(f"Провайдер: {provider}")
    return lines


def build_txt(
    variant_text: str,
    meta: dict | None = None,
    include_meta: bool = False,
) -> str:
    text = "" if variant_text is None else str(variant_text)
    if not include_meta or not meta:
        return text
    lines = _meta_lines(meta)
    if not lines:
        return text
    return "\n".join(lines) + "\n\n" + text


def build_markdown(
    variants: dict[int, str],
    meta: dict | None = None,
    include_meta: bool = True,
) -> str:
    lines = ["# Тексты песен"]
    if include_meta and meta:
        meta_lines = _meta_lines(meta)
        if meta_lines:
            lines.append("")
            lines.extend(f"- {line}" for line in meta_lines)

    items = sorted(
        (int(slot), "" if text is None else str(text))
        for slot, text in (variants or {}).items()
    )
    for index, (slot, text) in enumerate(items):
        if index > 0:
            lines.append("")
            lines.append("---")
        lines.append("")
        lines.append(f"## Вариант {slot}")
        lines.append("")
        lines.append(text.strip())

    return "\n".join(lines).strip() + "\n"


def build_json_export(
    variants: dict[int, str],
    meta: dict | None = None,
    history: list | None = None,
) -> str:
    data = {
        "exported_at": _now_iso(),
        "meta": meta or {},
        "variants": {
            str(slot): "" if text is None else str(text)
            for slot, text in (variants or {}).items()
        },
    }
    if history is not None:
        data["history"] = history
    return json.dumps(data, ensure_ascii=False, indent=2)


def build_zip_bundle(
    variants: dict[int, str],
    meta: dict | None = None,
    history: list | None = None,
) -> bytes:
    buffer = io.BytesIO()
    variants = variants or {}
    ordered_variants = sorted(
        (int(slot), text) for slot, text in variants.items()
    )

    with zipfile.ZipFile(
        buffer, "w", compression=zipfile.ZIP_DEFLATED
    ) as archive:
        for slot, text in ordered_variants:
            content = build_txt(text or "", include_meta=False)
            archive.writestr(
                f"variant_{slot}.txt", content.encode("utf-8")
            )
        archive.writestr(
            "both.md",
            build_markdown(variants, meta=meta, include_meta=True).encode(
                "utf-8"
            ),
        )
        archive.writestr(
            "export.json",
            build_json_export(
                variants, meta=meta, history=history
            ).encode("utf-8"),
        )

    return buffer.getvalue()
