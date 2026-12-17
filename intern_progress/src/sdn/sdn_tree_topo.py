"""
Custom Mininet Topology & EXP-01 Automated Traffic Runner (presentation.pdf Slide 17):
  Ryu/os-ken Controller
          |
     OVS-Core (s1)
       /       \
  OVS-Edge1(s2) OVS-Edge2(s3)
   /       \          |
h1-h6     h7       h8-h12
(Legit) (Server) (Attacker Bots)

Invoke via:
  sudo mn --custom sdn_tree_topo.py --topo sdn3 --switch ovsk,protocols=OpenFlow13 \
          --controller remote,ip=127.0.0.1,port=6653 --link tc,bw=100 --mac --test exp01
"""

import json
import os
import time
from mininet.topo import Topo


class SDNThreeSwitchTopo(Topo):
    def build(self):
        s1 = self.addSwitch("s1", dpid="0000000000000001")
        s2 = self.addSwitch("s2", dpid="0000000000000002")
        s3 = self.addSwitch("s3", dpid="0000000000000003")

        self.addLink(s1, s2)
        self.addLink(s1, s3)

        for i in range(1, 7):
            h = self.addHost(f"h{i}", ip=f"10.0.0.{i}/24")
            self.addLink(h, s2)

        h7 = self.addHost("h7", ip="10.0.0.7/24")
        self.addLink(h7, s2)

        for i in range(8, 13):
            h = self.addHost(f"h{i}", ip=f"10.0.0.{i}/24")
            self.addLink(h, s3)


def run_exp01_episode(net):
    """Run synchronized 60s episode: 0-20s Benign -> 20-45s Controlled SYN Flood -> 45-60s Recovery."""
    cfg_file = "/tmp/exp01_run_cfg.json"
    with open(cfg_file, "r") as f:
        rcfg = json.load(f)

    iperf_out = rcfg["iperf_out"]
    events_out = rcfg["events_out"]
    flood_us = int(rcfg.get("flood_interval_us", 10000))

    h1 = net.get("h1")
    h7 = net.get("h7")
    h8 = net.get("h8")

    # Wait briefly for all 3 OVS switches to finish OpenFlow handshake, then warm up ARP/L2
    time.sleep(2.0)
    h1.cmd("ping -c 2 -W 1 10.0.0.7 >/dev/null 2>&1")
    h8.cmd("ping -c 2 -W 1 10.0.0.7 >/dev/null 2>&1")
    time.sleep(1.0)

    # Start iperf3 server on h7
    srv = h7.popen(["iperf3", "-s", "-1"], stdout=open(os.devnull, "w"), stderr=open(os.devnull, "w"))
    time.sleep(0.8)

    # Start exact episode clock (t = 0s)
    t0 = time.time()
    iperf_fp = open(iperf_out, "w")
    cli = h1.popen(
        ["iperf3", "-c", "10.0.0.7", "-t", "58", "-i", "1", "-J"],
        stdout=iperf_fp,
        stderr=open(os.devnull, "w"),
    )

    # Phase 1: Benign traffic (0 -> 20s)
    time.sleep(20.0)

    # Phase 2: Controlled spoofed SYN flood from h8 (20 -> 45s)
    t_flood_start = time.time()
    atk = h8.popen(
        ["hping3", "-S", "-p", "80", "-i", f"u{flood_us}", "--rand-source", "10.0.0.7"],
        stdout=open(os.devnull, "w"),
        stderr=open(os.devnull, "w"),
    )
    time.sleep(25.0)
    atk.terminate()
    h8.cmd("pkill -9 hping3 2>/dev/null || true")
    t_flood_end = time.time()

    # Phase 3: Recovery (45 -> 60s; observe 15s idle_timeout TCAM cleanup)
    time.sleep(15.0)
    t_end = time.time()

    try:
        cli.wait(timeout=8)
    except Exception:
        cli.kill()
    iperf_fp.close()

    try:
        srv.terminate()
        srv.wait(timeout=3)
    except Exception:
        srv.kill()

    with open(events_out, "w") as f:
        json.dump(
            {
                "poll_interval_sec": rcfg["poll_interval_sec"],
                "flood_interval_us": flood_us,
                "episode_start_unix": t0,
                "flood_start_unix": t_flood_start,
                "flood_end_unix": t_flood_end,
                "episode_end_unix": t_end,
                "flood_start_rel": round(t_flood_start - t0, 3),
                "flood_end_rel": round(t_flood_end - t0, 3),
                "episode_duration_sec": round(t_end - t0, 3),
            },
            f,
            indent=2,
        )
    print(
        f"*** EXP-01 episode complete (poll={rcfg['poll_interval_sec']}s, "
        f"duration={t_end - t0:.1f}s, flood={t_flood_start - t0:.1f}-{t_flood_end - t0:.1f}s)"
    )


topos = {"sdn3": lambda: SDNThreeSwitchTopo()}
tests = {"exp01": run_exp01_episode}
