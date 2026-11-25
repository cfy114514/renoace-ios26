import unittest
from tools.renoace_utilization import samples


class Utilization(unittest.TestCase):
    def test_process_coverage_and_missing_ranks(self):
        report = b"CPU323 listed=5 first=4 paired=2 err=0 cores=a/1.234,b/0.000,-/-1.000\r\n"
        ranks = samples(report)["process_rankings"]
        self.assertEqual(ranks, [dict(listed=5, first=4, paired=2, error=0,
                                      processes=[dict(name="a", cores=1.234), dict(name="b", cores=0.0)])])
        for damaged in (report[:-4], report.replace(b"paired=2", b"paired=4")):
            self.assertEqual(samples(damaged)["process_rankings"], [])

    def test_clock_containment_and_loss(self):
        cpu = b"CPU317 valid=1 host0=100 host1=120 ms=1000.0 cpus=8 idle=1 user=2 sys=1 nice=0 busy_pct=75.00\n"
        gpu = (b"GPU331: host0=95 host1=121 ns=6000000000 ticks=57600000 completed=8 "
               b"missed=1 untimed=2 lost=3 epoch0=4 epoch1=5\n")
        result = samples(cpu + gpu)
        self.assertEqual(result["cpu"][0]["containing_gpu_window"], 0)
        self.assertEqual(result["cpu"][0]["busy_pct"], 75)
        self.assertEqual(result["gpu"][0]["timed_service_pct"], 50)
        self.assertEqual(result["gpu"][0]["lost"], 3)
        for incomplete in (b"", gpu[:-2], gpu.replace(b"host1=121", b"host1=110"), gpu + gpu):
            self.assertIsNone(samples(cpu + incomplete)["cpu"][0]["containing_gpu_window"])
