"""
Spec parser for AutoForge-v2.

Parses the XML project_specification format used by .autoforge/prompts/app_spec.txt
and converts it into Feature objects suitable for the feature graph.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

import anthropic

from .models import Feature, FeatureStatus

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# XML parsing
# ------------------------------------------------------------------

def parse_spec(spec_text: str) -> Dict[str, Any]:
    """
    Parse an XML project_specification document.

    Returns a dict with keys:
      name, overview, tech_stack, features (dict of category -> [str]),
      db_schema, api_endpoints, implementation_steps, success_criteria
    """
    # Strip leading/trailing whitespace and BOM
    spec_text = spec_text.strip().lstrip("\ufeff")

    # Try to parse as XML; fall back to regex-based extraction
    try:
        root = ET.fromstring(spec_text)
    except ET.ParseError:
        logger.warning("XML parse failed; attempting partial extraction")
        return _extract_via_regex(spec_text)

    result: Dict[str, Any] = {
        "name": _text(root, "project_name") or "Unknown Project",
        "overview": _text(root, "overview") or "",
        "tech_stack": _parse_tech_stack(root),
        "features": _parse_features(root),
        "db_schema": _elem_text(root.find("database_schema")) or "",
        "api_endpoints": _elem_text(root.find("api_endpoints_summary")) or "",
        "implementation_steps": _parse_steps(root),
        "success_criteria": _elem_text(root.find("success_criteria")) or "",
    }
    return result


def _text(root: ET.Element, tag: str) -> Optional[str]:
    elem = root.find(tag)
    return _elem_text(elem)


def _elem_text(elem: Optional[ET.Element]) -> Optional[str]:
    if elem is None:
        return None
    # Concatenate all text in subtree
    return "".join(elem.itertext()).strip() or None


def _parse_tech_stack(root: ET.Element) -> Dict[str, Any]:
    ts = root.find("technology_stack")
    if ts is None:
        return {}
    result = {}
    for child in ts:
        result[child.tag] = {sub.tag: sub.text or "" for sub in child}
    return result


def _parse_features(root: ET.Element) -> Dict[str, List[str]]:
    """Returns {category_name: [feature_text, ...]}"""
    features: Dict[str, List[str]] = {}
    cf = root.find("core_features")
    if cf is None:
        return features
    for category in cf:
        items = []
        for line in (category.text or "").splitlines():
            line = line.strip().lstrip("- ").strip()
            if line:
                items.append(line)
        if items:
            features[category.tag] = items
    return features


def _parse_steps(root: ET.Element) -> List[Dict[str, Any]]:
    steps = []
    impl = root.find("implementation_steps")
    if impl is None:
        return steps
    for step_elem in impl.findall("step"):
        tasks = []
        tasks_elem = step_elem.find("tasks")
        if tasks_elem is not None:
            for line in (tasks_elem.text or "").splitlines():
                line = line.strip().lstrip("- ").strip()
                if line:
                    tasks.append(line)
        steps.append({
            "number": step_elem.get("number", ""),
            "title": _text(step_elem, "title") or "",
            "tasks": tasks,
        })
    return steps


def _extract_via_regex(spec_text: str) -> Dict[str, Any]:
    """Fallback: extract basic info with regex when XML parsing fails."""
    def between(tag: str) -> str:
        m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", spec_text, re.DOTALL)
        return m.group(1).strip() if m else ""

    return {
        "name": between("project_name") or "Unknown Project",
        "overview": between("overview"),
        "tech_stack": {},
        "features": {},
        "db_schema": between("database_schema"),
        "api_endpoints": between("api_endpoints_summary"),
        "implementation_steps": [],
        "success_criteria": between("success_criteria"),
    }


# ------------------------------------------------------------------
# Feature generation (with Claude)
# ------------------------------------------------------------------

_FEATURE_GEN_SYSTEM = """\
You are a software architect. Given a project specification, generate a list \
of concrete, testable features with explicit dependency relationships.

Return ONLY valid JSON with this schema:
{
  "features": [
    {
      "id": "<short_snake_case_id>",
      "name": "<Human-readable name>",
      "category": "<category from spec>",
      "steps": ["<verification step 1>", ...],
      "depends_on": ["<id of dependency>", ...],
      "priority": <integer 0-10, higher = more important>
    },
    ...
  ]
}

Rules:
- ids must be unique, lowercase, underscored (e.g. "user_login").
- depends_on lists ids of features that MUST complete before this one starts.
- steps are concrete acceptance criteria (e.g. "POST /api/auth/login returns 200").
- Do NOT include markdown fences or any text outside the JSON object.
"""


def generate_features_from_spec(
    spec: Dict[str, Any],
    api_key: str,
    model: str = "claude-sonnet-4-6",
) -> List[Feature]:
    """
    Use Claude to generate a Feature list from the parsed spec dict.
    Falls back to _derive_features_locally if the API call fails.
    """
    client = anthropic.Anthropic(api_key=api_key)
    user_message = _build_feature_gen_prompt(spec)

    try:
        response = client.messages.create(
            model=model,
            max_tokens=4096,
            system=_FEATURE_GEN_SYSTEM,
            messages=[{"role": "user", "content": user_message}],
        )
        raw = response.content[0].text.strip()
        # Strip accidental markdown fences
        if raw.startswith("```"):
            raw = "\n".join(
                line for line in raw.splitlines()
                if not line.strip().startswith("```")
            )
        data = json.loads(raw)
        return _features_from_data(data.get("features", []))
    except Exception as exc:
        logger.warning("Claude feature generation failed (%s); falling back to local derivation", exc)
        return _derive_features_locally(spec)


def _build_feature_gen_prompt(spec: Dict[str, Any]) -> str:
    parts = [
        f"Project: {spec.get('name', 'Unknown')}",
        f"Overview: {spec.get('overview', '')}",
        "",
        "Feature categories and items:",
    ]
    for category, items in spec.get("features", {}).items():
        parts.append(f"\n[{category}]")
        for item in items:
            parts.append(f"  - {item}")

    if spec.get("implementation_steps"):
        parts.append("\nImplementation steps:")
        for step in spec["implementation_steps"]:
            parts.append(f"  Step {step['number']}: {step['title']}")
            for task in step.get("tasks", []):
                parts.append(f"    - {task}")

    return "\n".join(parts)


def _features_from_data(raw_features: List[Dict]) -> List[Feature]:
    features = []
    for item in raw_features:
        try:
            f = Feature(
                id=item.get("id") or f"feat_{uuid.uuid4().hex[:8]}",
                name=item.get("name", "Unnamed Feature"),
                category=item.get("category", "general"),
                steps=item.get("steps", []),
                depends_on=item.get("depends_on", []),
                priority=item.get("priority", 0),
                status=FeatureStatus.pending,
            )
            features.append(f)
        except Exception as exc:
            logger.warning("Skipping malformed feature entry: %s — %s", item, exc)
    return features


def _derive_features_locally(spec: Dict[str, Any]) -> List[Feature]:
    """
    Simple fallback: one Feature per item listed under each category.
    No dependencies are inferred.
    """
    features: List[Feature] = []
    priority = 10

    for category, items in spec.get("features", {}).items():
        for item_text in items:
            fid = re.sub(r"[^a-z0-9]+", "_", item_text.lower())[:40].strip("_")
            if not fid:
                fid = f"feat_{uuid.uuid4().hex[:8]}"
            features.append(
                Feature(
                    id=fid,
                    name=item_text,
                    category=category,
                    steps=[f"Verify: {item_text}"],
                    depends_on=[],
                    priority=priority,
                    status=FeatureStatus.pending,
                )
            )
        priority = max(0, priority - 1)

    return features
