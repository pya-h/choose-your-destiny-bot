import pytest

from opendestinies.bot.callbacks import MAX_CALLBACK_BYTES, decode, encode


def test_round_trip() -> None:
    data = encode("menu", "new")
    assert data == "1.menu.new"
    callback = decode(data)
    assert callback is not None
    assert callback.action == "menu"
    assert callback.parts == ("new",)
    assert callback.part == "new"


def test_round_trip_with_multiple_parts() -> None:
    data = encode("story", "open", "abc123", "page2")
    callback = decode(data)
    assert callback is not None
    assert callback.parts == ("open", "abc123", "page2")


def test_encode_rejects_invalid_action_or_parts() -> None:
    with pytest.raises(ValueError, match="action"):
        encode("Menu", "new")
    with pytest.raises(ValueError, match="parts"):
        encode("menu", "new story")
    with pytest.raises(ValueError, match="parts"):
        encode("menu", "new\nstory")
    with pytest.raises(ValueError, match="parts"):
        encode("menu", "café")


def test_64_byte_limit() -> None:
    data = encode("menu", "x" * 50)
    assert len(data.encode("utf-8")) <= MAX_CALLBACK_BYTES
    with pytest.raises(ValueError, match="64-byte"):
        encode("menu", "x" * 100)


def test_decode_rejects_garbage_and_wrong_version() -> None:
    assert decode("") is None
    assert decode("nonsense") is None
    assert decode("2.menu.new") is None
    assert decode("1.Menu.new") is None
    assert decode("1.menu.new story") is None
    assert decode("1.menu.new\nx") is None
    assert decode("1.menu." + "x" * 100) is None
    assert decode("1.menu.new") == decode("1.menu.new")
