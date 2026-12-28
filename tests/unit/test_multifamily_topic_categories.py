"""Unit tests for multifamily category ids (default and building-defined)."""

from app.domain.multifamily_topics import (
    is_custom_multifamily_category,
    is_multifamily_topic_category,
    new_custom_category_id,
    topic_is_multifamily,
)


def test_new_custom_category_id_fits_approvals_column() -> None:
    category_id = new_custom_category_id()
    assert category_id.startswith("mf_")
    assert len(category_id) <= 36
    assert is_custom_multifamily_category(category_id)


def test_custom_and_default_ids_are_multifamily_categories() -> None:
    assert is_multifamily_topic_category("price")
    assert is_multifamily_topic_category("maintenance")
    assert is_multifamily_topic_category(new_custom_category_id())


def test_residential_keys_are_not_multifamily_categories() -> None:
    assert not is_multifamily_topic_category("security")
    assert not is_multifamily_topic_category("mf_short")
    assert not is_custom_multifamily_category("")


def test_residential_maintenance_topics_still_use_committee_voting() -> None:
    assert not topic_is_multifamily("residential", "maintenance")
    assert topic_is_multifamily("multifamily", "maintenance")
    assert not topic_is_multifamily("", "maintenance")
    assert topic_is_multifamily("", "price")
