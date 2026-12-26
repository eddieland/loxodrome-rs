"""Hold JO08's vertex count fixed and lengthen the acyclic components."""

from statistics import median
from time import perf_counter_ns

from plain import Plain

from bench import _engine


def main() -> None:
    """An acyclic chain has no findings. Any difference here is work in the walk."""
    print("chain_nodes,engine_ms,plain_ms", flush=True)
    for length in (2, 10, 50, 100, 200, 500, 1000):
        rows = {
            "stream": [
                {
                    "id": str(i),
                    "at": [[0, i]],
                    "node": i,
                    "outgoing": [str(i + 1)] if (i + 1) % length else [],
                    "incoming": [str(i - 1)] if i % length else [],
                }
                for i in range(1000)
            ]
        }
        data = Plain(rows)
        samples = []
        for _ in range(4):
            start = perf_counter_ns()
            result = data.run("jo08", "stream", None)
            samples.append(perf_counter_ns() - start)
            assert not result
        native, actual = _engine("jo08", rows)
        assert not actual
        print(f"{length},{median(native) / 1e6:.4f},{median(samples[1:]) / 1e6:.4f}", flush=True)


if __name__ == "__main__":
    main()
