"""Unified-v1 setup and template contract tests."""

import json

import pytest
from unittest.mock import MagicMock, patch

from sourcerer.commands.setup.command import (
    ELASTICSEARCH_INDEX_TEMPLATES_DIR,
    ensure_refs_index,
    load_index_templates,
    run,
)
from sourcerer.indices import REFS_INDEX

_TEMPLATES = ELASTICSEARCH_INDEX_TEMPLATES_DIR


def _load(name: str) -> dict:
    return json.loads((_TEMPLATES / f"{name}.json").read_text())


class TestLoadIndexTemplates:
    def test_loads_only_unified_v1_templates(self):
        es = MagicMock()
        loaded = load_index_templates(es)
        assert loaded == ["sourcerer-v1-files", "sourcerer-v1-lines", "sourcerer-v1-refs"]
        es.indices.delete.assert_not_called()
        es.indices.delete_index_template.assert_not_called()


class TestUnifiedRefsTemplate:
    def test_lookup_mode_and_one_shard(self):
        index = _load("sourcerer-v1-refs")["template"]["settings"]["index"]
        assert index["mode"] == "lookup"
        assert index["number_of_shards"] == 1

    def test_exact_index_pattern(self):
        assert _load("sourcerer-v1-refs")["index_patterns"] == [REFS_INDEX]

    def test_has_union_fields(self):
        props = _load("sourcerer-v1-refs")["template"]["mappings"]["properties"]
        git = props["git"]["properties"]
        assert set(("ref_key", "org", "repo", "ref", "ref_type", "commit",
                    "target_commit", "commit_date")) <= set(git)
        assert set(("status", "update_mode", "files_count", "lines_count", "indexed_at",
                    "update_started_at", "failed_at", "error")) <= set(props)


class TestUnifiedContentTemplates:
    def test_patterns_match_only_real_per_repo_indices(self):
        assert _load("sourcerer-v1-files")["index_patterns"] == ["sourcerer-v1-files~*"]
        assert _load("sourcerer-v1-lines")["index_patterns"] == ["sourcerer-v1-lines~*"]

    def test_union_mode_and_git_fields(self):
        for name in ("sourcerer-v1-files", "sourcerer-v1-lines"):
            props = _load(name)["template"]["mappings"]["properties"]
            assert props["update_mode"]["type"] == "keyword"
            git = props["git"]["properties"]
            assert set(("org", "repo", "commit", "ref_key", "ref", "ref_type")) <= set(git)

    def test_identity_fields_are_exact_keywords(self):
        for name in ("sourcerer-v1-files", "sourcerer-v1-lines", "sourcerer-v1-refs"):
            git = _load(name)["template"]["mappings"]["properties"]["git"]["properties"]
            for field in ("org", "repo", "commit", "ref_key", "ref", "ref_type"):
                if field in git:
                    assert git[field]["type"] == "keyword"
                    assert "normalizer" not in git[field]


class TestEnsureRefsIndex:
    def test_creates_only_real_refs_lookup_index(self):
        es = MagicMock()
        es.indices.exists.return_value = False
        assert ensure_refs_index(es) is True
        es.indices.create.assert_called_once_with(index=REFS_INDEX)

    def test_is_idempotent_for_lookup_index(self):
        es = MagicMock()
        es.indices.exists.return_value = True
        es.indices.get_settings.return_value = {
            REFS_INDEX: {"settings": {"index": {"mode": "lookup"}}}
        }
        assert ensure_refs_index(es) is False
        es.indices.create.assert_not_called()

    def test_rejects_existing_non_lookup_index(self):
        es = MagicMock()
        es.indices.exists.return_value = True
        es.indices.get_settings.return_value = {
            REFS_INDEX: {"settings": {"index": {"mode": "standard"}}}
        }
        with pytest.raises(ValueError, match="rebuild Sourcerer indices"):
            ensure_refs_index(es)

    def test_run_reports_non_lookup_rebuild_guidance(self, capsys):
        es = MagicMock()
        es.indices.exists.return_value = True
        es.indices.get_settings.return_value = {
            REFS_INDEX: {"settings": {"index": {"mode": "standard"}}}
        }
        with (
            patch("sourcerer.commands.setup.command.make_client", return_value=es),
            patch("sourcerer.commands.setup.command.load_index_templates", return_value=[]),
            pytest.raises(SystemExit) as exit_info,
        ):
            run("http://local-dev", "key", None, None, None)
        assert exit_info.value.code == 1
        assert "rebuild Sourcerer indices" in capsys.readouterr().err
