import os
import tempfile
import textwrap
from collections.abc import Iterator
from pathlib import Path

import pytest

from oqtopus_util.config import load_config, mask_sensitive_info, setup_logging

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


@pytest.fixture
def temp_config_file() -> Iterator[Path]:
    """
    Fixture that creates a temporary YAML file for each test.

    Yields:
        Path to the temporary config file.

    """
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp) / "config.yaml"


def write_config(path: Path, content: str) -> None:
    """
    Helper to write YAML content to a temporary file.
    """
    path.write_text(textwrap.dedent(content), encoding="utf-8")


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------


def test_var_with_default_when_env_missing(temp_config_file: Path):
    """
    When ${VAR, default} is used and the environment variable is not set,
    YAML should type-cast the default value correctly.
    """
    write_config(
        temp_config_file,
        """
        timeout: ${TIMEOUT, 10}
        debug: ${DEBUG, false}
        """,
    )

    # Ensure env is not present
    os.environ.pop("TIMEOUT", None)
    os.environ.pop("DEBUG", None)

    cfg = load_config(str(temp_config_file))

    assert cfg["timeout"] == 10  # YAML int
    assert cfg["debug"] is False  # YAML bool


def test_var_with_default_when_env_present(temp_config_file: Path):
    """
    When ${VAR, default} is used and the environment variable exists,
    the env value should override the default and YAML should cast it.
    """
    write_config(
        temp_config_file,
        """
        timeout: ${TIMEOUT, 10}
        debug: ${DEBUG, false}
        """,
    )

    os.environ["TIMEOUT"] = "20"
    os.environ["DEBUG"] = "true"

    cfg = load_config(str(temp_config_file))

    assert cfg["timeout"] == 20  # cast by YAML
    assert cfg["debug"] is True  # cast by YAML


def test_var_without_default_env_missing(temp_config_file: Path):
    """
    When ${VAR} is used without a default and VAR is missing,
    the loader should substitute an empty string ("").
    """
    write_config(
        temp_config_file,
        """
        host: ${HOST}
        """,
    )

    os.environ.pop("HOST", None)

    cfg = load_config(str(temp_config_file))

    assert cfg["host"] is None


def test_var_without_default_env_present(temp_config_file: Path):
    """
    When ${VAR} is used without a default and VAR is present,
    YAML should receive the raw string and parse it as-is.
    """
    write_config(
        temp_config_file,
        """
        host: ${HOST}
        """,
    )

    os.environ["HOST"] = "example.com"

    cfg = load_config(str(temp_config_file))

    assert cfg["host"] == "example.com"


def test_default_type_casting_complex(temp_config_file: Path):
    """
    Ensure YAML can type-cast more complex default patterns as well.
    """
    write_config(
        temp_config_file,
        """
        ratio: ${RATIO, 0.75}
        flag: ${FLAG, true}
        items: ${ITEMS, [1, 2, 3]}
        """,
    )

    os.environ.pop("RATIO", None)
    os.environ.pop("FLAG", None)
    os.environ.pop("ITEMS", None)

    cfg = load_config(str(temp_config_file))

    assert cfg["ratio"] == pytest.approx(0.75)
    assert cfg["flag"] is True
    assert cfg["items"] == [1, 2, 3]  # YAML loads a Python list


def test_mixed_env_and_default(temp_config_file: Path):
    """
    Mixed case: some values come from env, others from default.
    """
    write_config(
        temp_config_file,
        """
        timeout: ${TIMEOUT, 10}
        host: ${HOST}
        debug: ${DEBUG, false}
        """,
    )

    os.environ["TIMEOUT"] = "50"
    os.environ.pop("HOST", None)
    os.environ["DEBUG"] = "false"

    cfg = load_config(str(temp_config_file))

    assert cfg["timeout"] == 50
    assert cfg["host"] is None
    assert cfg["debug"] is False


def test_config_with_env_variations(temp_config_file: Path):
    """
    Test various edge cases for environment variable interpolation:
    1. Empty string from environment variable.
    2. Default value as an empty string (quoted or literal).
    3. Undefined environment variable with no default (should be None).
    4. Default value with whitespace.
    """
    write_config(
        temp_config_file,
        """
        env_empty: ${VAR_EMPTY, "default"}
        default_empty: ${VAR_UNDEFINED_1, ""}
        default_none: ${VAR_UNDEFINED_2}
        default_whitespace: ${VAR_UNDEFINED_3,  }
        """,
    )

    # 1. Environment variable is explicitly set to an empty string
    os.environ["VAR_EMPTY"] = ""
    # Ensure other variables are not in the environment
    os.environ.pop("VAR_UNDEFINED_1", None)
    os.environ.pop("VAR_UNDEFINED_2", None)
    os.environ.pop("VAR_UNDEFINED_3", None)

    cfg = load_config(str(temp_config_file))

    # env_empty should be "" because the env var exists and is empty
    assert cfg["env_empty"] == ""

    # default_empty should be "" because the default part was specified as ""
    assert cfg["default_empty"] == ""

    # default_none should be None because no env var and no default provided
    assert cfg["default_none"] is None

    # default_whitespace: depending on your .strip() implementation,
    # this usually should be treated as an empty string ""
    assert cfg["default_whitespace"] is None


def test_unquoted_default_is_unchanged(temp_config_file: Path):
    """
    Unquoted defaults still behave as before (backward compatibility).
    """
    write_config(
        temp_config_file,
        """
        timeout: ${TIMEOUT, 30}
        debug: ${DEBUG, false}
        label: ${LABEL, hello}
        """,
    )
    os.environ.pop("TIMEOUT", None)
    os.environ.pop("DEBUG", None)
    os.environ.pop("LABEL", None)

    cfg = load_config(str(temp_config_file))

    assert cfg["timeout"] == 30  # YAML int
    assert cfg["debug"] is False  # YAML bool
    assert cfg["label"] == "hello"  # YAML string


def test_double_quoted_default_with_brace_inside(temp_config_file: Path):
    """
    Double-quoted default containing } is expanded correctly.
    """
    write_config(
        temp_config_file,
        """
        path: ${MY_PATH, "/base/{key}/sub"}
        """,
    )
    os.environ.pop("MY_PATH", None)

    cfg = load_config(str(temp_config_file))

    assert cfg["path"] == "/base/{key}/sub"


def test_single_quoted_default_with_brace_inside(temp_config_file: Path):
    """
    Single-quoted default containing } is expanded correctly.
    """
    write_config(
        temp_config_file,
        """
        path: ${MY_PATH, '/base/{key}/sub'}
        """,
    )
    os.environ.pop("MY_PATH", None)

    cfg = load_config(str(temp_config_file))

    assert cfg["path"] == "/base/{key}/sub"


def test_env_overrides_quoted_default(temp_config_file: Path):
    """
    When the environment variable is set, the quoted default is ignored.
    """
    write_config(
        temp_config_file,
        """
        path: ${MY_PATH, "/base/{key}/sub"}
        """,
    )
    os.environ["MY_PATH"] = "/real/path"

    cfg = load_config(str(temp_config_file))

    assert cfg["path"] == "/real/path"


def test_quoted_default_preserves_string_type(temp_config_file: Path):
    """
    Quoted defaults are passed to YAML with quotes intact, so YAML treats them
    as strings even when the content looks like an int or bool.
    """
    write_config(
        temp_config_file,
        """
        flag: ${FLAG, "true"}
        count: ${COUNT, '10'}
        """,
    )
    os.environ.pop("FLAG", None)
    os.environ.pop("COUNT", None)

    cfg = load_config(str(temp_config_file))

    assert cfg["flag"] == "true"  # str, not bool True
    assert cfg["count"] == "10"  # str, not int 10


def test_tilde_paths_are_expanded_to_absolute_paths(temp_config_file: Path):
    """Leading-tilde path values should be expanded to absolute paths."""
    write_config(
        temp_config_file,
        """
            home_dir: ~/
            cache_dir: ~/oqtopus/cache
            nested:
                - ~/.config/oqtopus
                - /tmp/fixed
            label: release~candidate
            """,
    )

    cfg = load_config(str(temp_config_file))

    home = Path.home()
    assert cfg["home_dir"] == str(home)
    assert cfg["cache_dir"] == str(home / "oqtopus" / "cache")
    assert cfg["nested"][0] == str(home / ".config" / "oqtopus")
    assert cfg["nested"][1] == "/tmp/fixed"  # ruff: ignore[hardcoded-temp-file]
    assert cfg["label"] == "release~candidate"


# ---------------------------------------------------------------------------
# mask_sensitive_info
# ---------------------------------------------------------------------------


def test_mask_sensitive_info_masks_keys_containing_sensitive_patterns():
    """Keys whose names contain 'key', 'password', 'secret', or 'token' are masked."""
    config = {
        "api_key": "k1",
        "openai_api_key": "k2",
        "password": "p1",
        "db_password": "p2",
        "secret": "s1",
        "client_secret": "s2",
        "token": "t1",
        "access_token": "t2",
    }
    result = mask_sensitive_info(config)
    assert all(v == "***MASKED***" for v in result.values())


def test_mask_sensitive_info_is_case_insensitive():
    """Key matching should be case-insensitive (e.g. API_KEY, Password)."""
    config = {
        "API_KEY": "k1",
        "Password": "p1",
        "SECRET_TOKEN": "s1",
    }
    result = mask_sensitive_info(config)
    assert all(v == "***MASKED***" for v in result.values())


def test_mask_sensitive_info_passes_through_non_sensitive():
    """Non-sensitive keys should be returned unchanged."""
    config = {"host": "localhost", "port": 5432, "debug": True}
    result = mask_sensitive_info(config)
    assert result == config


def test_mask_sensitive_info_recurses_into_nested_dict():
    """Nested dicts should be processed recursively."""
    config = {
        "database": {
            "host": "db.example.com",
            "db_password": "secret",
        },
        "openai_api_key": "toplevel",
    }
    result = mask_sensitive_info(config)
    assert result["database"]["host"] == "db.example.com"
    assert result["database"]["db_password"] == "***MASKED***"  # ruff: ignore[hardcoded-password-string]
    assert result["openai_api_key"] == "***MASKED***"


# ---------------------------------------------------------------------------
# setup_logging
# ---------------------------------------------------------------------------


def test_setup_logging_applies_valid_config():
    """A minimal valid logging config dict should be applied without error."""
    cfg = {"version": 1, "disable_existing_loggers": False}
    setup_logging(cfg)  # should not raise


def test_setup_logging_raises_type_error_for_non_dict():
    """Passing a non-dict should raise TypeError with a descriptive message."""
    with pytest.raises(
        TypeError, match="Logging configuration must be convertible to a dict"
    ):
        setup_logging("not-a-dict")
