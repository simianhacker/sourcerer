"""Structural tests for the unified-v1 Agent Builder assets."""

import pathlib

import pytest
import yaml

_ELASTIC = pathlib.Path(__file__).resolve().parents[1] / "src" / "sourcerer" / "elastic"
_TOOLS_DIR = _ELASTIC / "agent_builder_tools"
_SKILLS_DIR = _ELASTIC / "agent_builder_skills"
_AGENTS_DIR = _ELASTIC / "agent_builder_agents"

CONTENT_TOOLS = [
    "sourcerer.code.search",
    "sourcerer.code.grep",
    "sourcerer.files.cat",
    "sourcerer.files.head",
    "sourcerer.files.tail",
    "sourcerer.files.ls",
]


def _load(directory: pathlib.Path, name: str) -> dict:
    return yaml.safe_load((directory / f"{name}.yml").read_text())


def _tool(name: str) -> dict:
    return _load(_TOOLS_DIR, name)


def _query(name: str) -> str:
    return _tool(name)["configuration"]["query"]


class TestEveryYamlParses:
    def test_all_assets_are_valid_yaml_with_ids(self):
        for directory in (_TOOLS_DIR, _SKILLS_DIR, _AGENTS_DIR):
            for path in sorted(directory.glob("*.yml")):
                doc = yaml.safe_load(path.read_text())
                assert isinstance(doc, dict), path
                assert doc.get("id"), f"{path} missing id"


class TestUnifiedContentTools:
    @pytest.mark.parametrize("name", CONTENT_TOOLS)
    def test_has_exact_ref_key_param(self, name):
        params = _tool(name)["configuration"]["params"]
        assert params["git_ref_key"]["optional"] is True
        assert params["git_ref_key"]["defaultValue"] == ""

    @pytest.mark.parametrize("name", CONTENT_TOOLS)
    def test_uses_one_real_v1_pattern_and_no_incremental_or_anchor(self, name):
        query = _query(name)
        expected = "sourcerer-v1-files~*" if name.endswith(".ls") else "sourcerer-v1-lines~*"
        assert f"FROM {expected}" in query
        assert "sourcerer-incremental" not in query
        assert "FROM sourcerer-v1-files*" not in query
        assert "FROM sourcerer-v1-lines*" not in query

    @pytest.mark.parametrize("name", CONTENT_TOOLS)
    def test_mode_scoping_is_mutually_exclusive(self, name):
        query = _query(name)
        assert '?git_ref_key == ""' in query
        assert 'update_mode == "snapshot"' in query
        assert "git.commit LIKE ?git_commit" in query
        assert '?git_ref_key != ""' in query
        assert 'update_mode == "incremental"' in query
        assert "git.ref_key == ?git_ref_key" in query

    @pytest.mark.parametrize("name", CONTENT_TOOLS)
    def test_incremental_commit_comes_from_unified_refs(self, name):
        query = _query(name)
        join = query.index("LOOKUP JOIN sourcerer-v1-refs ON git.ref_key")
        coalesce = query.index("git.commit = COALESCE", join)
        guard = query.index("| WHERE git.commit IS NOT NULL", coalesce)
        assert join < coalesce < guard


class TestRefsList:
    def test_queries_only_unified_refs(self):
        query = _query("sourcerer.refs.list")
        assert "FROM sourcerer-v1-refs" in query
        assert "sourcerer-incremental" not in query

    def test_surfaces_mode_and_incremental_state(self):
        query = _query("sourcerer.refs.list")
        for field in ("update_mode", "status", "git.ref_key", "git.target_commit", "git.commit"):
            assert field in query
        assert '?git_commit == "*" OR git.commit LIKE ?git_commit' in query


class TestSkillsDocumentIncremental:
    def test_ref_resolution_mentions_ref_key_and_indexing_window(self):
        text = (_SKILLS_DIR / "sourcerer-ref-resolution.yml").read_text()
        assert "git_ref_key" in text
        assert "incremental" in text
        assert "status: indexing" in text
        assert "mixed" in text.lower()

    def test_citations_mentions_completed_commit(self):
        text = (_SKILLS_DIR / "sourcerer-code-citations.yml").read_text()
        assert "incremental" in text
        assert "completed commit" in text.lower()
