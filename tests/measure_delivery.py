"""Measure end-to-end local broadcast delivery using the test socket pairs."""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_chat import Peer


def measure(size):
    peers = []
    try:
        for n in range(size):
            peer = Peer()
            peers.append(peer)
            peer.login(f"user{n}")
            for member in peers:
                member.until("SYS ONLINE")
        samples = []
        for i in range(55):
            start = time.perf_counter_ns()
            peers[0].send(f"ALL message{i}\n")
            for member in peers:
                if member.until("MSG GROUP") != f"MSG GROUP user0 message{i}":
                    raise RuntimeError("Unexpected delivery")
            samples.append((time.perf_counter_ns()-start)/1e6)
        times = sorted(samples[5:])
        print(size,round(statistics.median(times),3),round(times[47],3))
    finally:
        for member in peers:
            member.close()


if __name__ == "__main__":
    for count in (2,8,16,32):
        measure(count)
