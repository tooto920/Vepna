import asyncio

from scripts import cleanup_security_tokens


def test_cleanup_uses_psycopg_compatible_event_loop_on_windows(monkeypatch) -> None:
    expected_policy = object()
    applied: list[object] = []
    monkeypatch.setattr(cleanup_security_tokens.sys, "platform", "win32")
    monkeypatch.setattr(
        cleanup_security_tokens.asyncio,
        "WindowsSelectorEventLoopPolicy",
        lambda: expected_policy,
    )
    monkeypatch.setattr(asyncio, "set_event_loop_policy", applied.append)

    cleanup_security_tokens.configure_event_loop()

    assert applied == [expected_policy]
