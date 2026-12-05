from importlib.metadata import version


def test_project_distribution_is_installed() -> None:
    assert version("supplier-delay-agent") == "0.1.0"
