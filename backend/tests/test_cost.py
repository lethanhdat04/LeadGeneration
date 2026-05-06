"""Cost estimator unit tests."""

from src.utils.cost import estimate_cost_usd


def test_known_model_sonnet() -> None:
    # 1M input tokens at $3, 1M output at $15 -> $18.
    assert estimate_cost_usd("claude-sonnet-4-5", 1_000_000, 1_000_000) == 18.0


def test_unknown_model_falls_back_to_sonnet() -> None:
    assert estimate_cost_usd("made-up-model", 1_000, 0) == pytest_close(0.003)


def test_zero_tokens() -> None:
    assert estimate_cost_usd("claude-sonnet-4-5", 0, 0) == 0


# small inline helper because we don't want to pull in pytest.approx everywhere
def pytest_close(target: float, tol: float = 1e-9) -> float:
    class _Close:
        def __eq__(self, other: object) -> bool:
            return isinstance(other, (int, float)) and abs(other - target) <= tol

        def __repr__(self) -> str:  # pragma: no cover
            return f"close-to({target})"

    return _Close()  # type: ignore[return-value]
