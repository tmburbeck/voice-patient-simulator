import os

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "llm: test calls a real LLM and needs OPENAI_API_KEY")


def pytest_collection_modifyitems(config, items):
    if os.environ.get("OPENAI_API_KEY"):
        return
    skip = pytest.mark.skip(reason="needs OPENAI_API_KEY")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip)
