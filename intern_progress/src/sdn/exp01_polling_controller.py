"""
EXP-01: Static Polling Overhead Baseline Controller (os-ken 3.1.1 / OpenFlow 1.3)
- Performs L2/L3 OpenFlow 1.3 forwarding with IPv4 5-tuple flow rules (so floods create
  authentic TCAM & Packet-In pressure matching Slide 4–6).
- Sends proactive OFPFlowStatsRequest polls to all switches every POLL_INTERVAL seconds
  (configured via env var EXP01_POLL_SEC in {5, 2, 1}).
- Logs 1-second telemetry ticks (controller CPU %, system CPU %, Packet-In/s,
  FlowStats replies/s, flows parsed/s, TCAM entries per switch, Shannon entropy H_src/H_port)
  directly to CSV via psutil + OpenFlow counters.
"""

import csv
import math
import os
import time
from collections import Counter

import psutil
from os_ken.base import app_manager
from os_ken.controller import ofp_event
from os_ken.controller.handler import (
    CONFIG_DISPATCHER,
    DEAD_DISPATCHER,
    MAIN_DISPATCHER,
    set_ev_cls,
)
from os_ken.lib import hub
from os_ken.lib.packet import arp, ethernet, ether_types, ipv4, packet, tcp, udp
from os_ken.ofproto import ofproto_v1_3


def shannon_entropy_norm(items):
    n = len(items)
    if n <= 1:
        return 0.0
    counts = Counter(items)
    k = len(counts)
    if k <= 1:
        return 0.0
    ent = -sum((c / n) * math.log2(c / n) for c in counts.values())
    return min(1.0, ent / math.log2(k))


class Exp01PollingController(app_manager.OSKenApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.poll_interval = float(os.environ.get("EXP01_POLL_SEC", "5"))
        self.tcam_ref = int(os.environ.get("EXP01_TCAM_REF", "1000"))
        self.csv_path = os.environ.get(
            "EXP01_CSV_PATH",
            os.path.expanduser(f"~/sdn_work/results/exp01/telemetry_poll_{int(self.poll_interval)}s.csv"),
        )
        os.makedirs(os.path.dirname(self.csv_path), exist_ok=True)

        self.mac_to_port = {}
        self.datapaths = {}
        self.start_time = None

        # Per-1s rolling counters
        self.pktin_tick = 0
        self.flowmod_tick = 0
        self.stats_req_tick = 0
        self.stats_reply_tick = 0
        self.flows_parsed_tick = 0

        # Latest switch flow-table snapshots from OFPFlowStatsReply
        self.switch_tcam = {1: 0, 2: 0, 3: 0}
        self.switch_pkt_sum = {1: 0, 2: 0, 3: 0}
        self.prev_total_pkts = 0
        self.latest_flow_pkt_rate = 0.0
        self.latest_h_src = 0.0
        self.latest_h_port = 0.0
        self.latest_poll_rx_time = -1.0

        # Process monitor (controller process CPU %)
        self.proc = psutil.Process(os.getpid())
        self.proc.cpu_percent(interval=None)
        psutil.cpu_percent(interval=None)

        # Open CSV log file
        self.csv_file = open(self.csv_path, "w", newline="")
        self.writer = csv.writer(self.csv_file)
        self.writer.writerow(
            [
                "unix_ts",
                "elapsed_sec",
                "poll_interval_sec",
                "ctrl_cpu_pct",
                "sys_cpu_pct",
                "pktin_per_sec",
                "flowmod_per_sec",
                "stats_req_per_sec",
                "stats_reply_per_sec",
                "flows_parsed_per_sec",
                "tcam_s1",
                "tcam_s2",
                "tcam_s3",
                "tcam_total",
                "tcam_max_switch",
                "tcam_util_pct",
                "polled_pkt_rate",
                "h_src",
                "h_port",
                "last_poll_rx_sec",
            ]
        )
        self.csv_file.flush()

        self.poll_thread = hub.spawn(self._poll_loop)
        self.log_thread = hub.spawn(self._log_loop)
        self.logger.info(
            "EXP-01 Controller ready | poll_interval=%.1fs | csv=%s",
            self.poll_interval,
            self.csv_path,
        )

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def _state_change_handler(self, ev):
        dp = ev.datapath
        if ev.state == MAIN_DISPATCHER:
            self.datapaths[dp.id] = dp
            if self.start_time is None:
                self.start_time = time.time()
            self.logger.info("Switch s%s registered (total=%d)", dp.id, len(self.datapaths))
        elif ev.state == DEAD_DISPATCHER:
            self.datapaths.pop(dp.id, None)

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        dp = ev.msg.datapath
        ofproto = dp.ofproto
        parser = dp.ofproto_parser
        # Priority 0 table-miss rule -> send to controller
        match = parser.OFPMatch()
        actions = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
        self._add_flow(dp, priority=0, match=match, actions=actions, idle_timeout=0)

    def _add_flow(self, dp, priority, match, actions, idle_timeout=15, hard_timeout=0):
        ofproto = dp.ofproto
        parser = dp.ofproto_parser
        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        mod = parser.OFPFlowMod(
            datapath=dp,
            priority=priority,
            match=match,
            instructions=inst,
            idle_timeout=idle_timeout,
            hard_timeout=hard_timeout,
        )
        dp.send_msg(mod)
        self.flowmod_tick += 1

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        self.pktin_tick += 1
        msg = ev.msg
        dp = msg.datapath
        ofproto = dp.ofproto
        parser = dp.ofproto_parser
        in_port = msg.match["in_port"]

        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocols(ethernet.ethernet)[0]
        if eth.ethertype == ether_types.ETH_TYPE_LLDP:
            return

        dst = eth.dst
        src = eth.src
        dpid = dp.id
        self.mac_to_port.setdefault(dpid, {})
        self.mac_to_port[dpid][src] = in_port

        out_port = self.mac_to_port[dpid].get(dst, ofproto.OFPP_FLOOD)
        actions = [parser.OFPActionOutput(out_port)]

        if out_port != ofproto.OFPP_FLOOD:
            ip_pkt = pkt.get_protocol(ipv4.ipv4)
            if ip_pkt is not None:
                tcp_pkt = pkt.get_protocol(tcp.tcp)
                udp_pkt = pkt.get_protocol(udp.udp)
                if tcp_pkt is not None:
                    match = parser.OFPMatch(
                        in_port=in_port,
                        eth_type=0x0800,
                        ipv4_src=ip_pkt.src,
                        ipv4_dst=ip_pkt.dst,
                        ip_proto=6,
                        tcp_src=tcp_pkt.src_port,
                        tcp_dst=tcp_pkt.dst_port,
                    )
                elif udp_pkt is not None:
                    match = parser.OFPMatch(
                        in_port=in_port,
                        eth_type=0x0800,
                        ipv4_src=ip_pkt.src,
                        ipv4_dst=ip_pkt.dst,
                        ip_proto=17,
                        udp_src=udp_pkt.src_port,
                        udp_dst=udp_pkt.dst_port,
                    )
                else:
                    match = parser.OFPMatch(
                        in_port=in_port,
                        eth_type=0x0800,
                        ipv4_src=ip_pkt.src,
                        ipv4_dst=ip_pkt.dst,
                    )
                self._add_flow(dp, priority=200, match=match, actions=actions, idle_timeout=15)
            elif eth.ethertype == ether_types.ETH_TYPE_ARP:
                # Strictly match ARP (0x0806) so IPv4 5-tuples are never shadowed by an L2 rule
                match = parser.OFPMatch(
                    in_port=in_port, eth_type=ether_types.ETH_TYPE_ARP, eth_dst=dst, eth_src=src
                )
                self._add_flow(dp, priority=150, match=match, actions=actions, idle_timeout=30)

        data = msg.data if msg.buffer_id == ofproto.OFP_NO_BUFFER else None
        out = parser.OFPPacketOut(
            datapath=dp,
            buffer_id=msg.buffer_id,
            in_port=in_port,
            actions=actions,
            data=data,
        )
        dp.send_msg(out)

    def _poll_loop(self):
        while True:
            hub.sleep(self.poll_interval)
            if not self.datapaths:
                continue
            for dp in list(self.datapaths.values()):
                req = dp.ofproto_parser.OFPFlowStatsRequest(dp)
                dp.send_msg(req)
                self.stats_req_tick += 1

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def _flow_stats_reply_handler(self, ev):
        dpid = ev.msg.datapath.id
        body = ev.msg.body
        self.stats_reply_tick += 1
        self.flows_parsed_tick += len(body)

        active_flows = [f for f in body if f.priority > 0]
        self.switch_tcam[dpid] = len(active_flows)
        self.switch_pkt_sum[dpid] = sum(f.packet_count for f in active_flows)

        # Compute OpenFlow-native Shannon entropies from polled FlowStats (on core s1 or all)
        src_ips = []
        dst_ports = []
        for f in active_flows:
            m = f.match
            if "ipv4_src" in m:
                src_ips.append(m["ipv4_src"])
            if "tcp_dst" in m:
                dst_ports.append(m["tcp_dst"])
            elif "udp_dst" in m:
                dst_ports.append(m["udp_dst"])

        if dpid == 1 or len(src_ips) > 0:
            if src_ips:
                self.latest_h_src = shannon_entropy_norm(src_ips)
            if dst_ports:
                self.latest_h_port = shannon_entropy_norm(dst_ports)

        if self.start_time is not None:
            now_el = time.time() - self.start_time
            total_pkts = sum(self.switch_pkt_sum.values())
            dt = max(self.poll_interval, 0.5)
            delta_pkts = max(0, total_pkts - self.prev_total_pkts)
            self.latest_flow_pkt_rate = delta_pkts / dt
            self.prev_total_pkts = total_pkts
            self.latest_poll_rx_time = now_el

    def _log_loop(self):
        tick = 0
        while True:
            hub.sleep(1.0)
            if self.start_time is None:
                continue
            tick += 1
            now_ts = time.time()
            elapsed = now_ts - self.start_time
            ctrl_cpu = self.proc.cpu_percent(interval=None)
            sys_cpu = psutil.cpu_percent(interval=None)

            t1 = self.switch_tcam.get(1, 0)
            t2 = self.switch_tcam.get(2, 0)
            t3 = self.switch_tcam.get(3, 0)
            t_tot = t1 + t2 + t3
            t_max = max(t1, t2, t3)
            tcam_util = 100.0 * t_max / max(self.tcam_ref, 1)

            self.writer.writerow(
                [
                    round(now_ts, 3),
                    round(elapsed, 2),
                    int(self.poll_interval),
                    round(ctrl_cpu, 2),
                    round(sys_cpu, 2),
                    self.pktin_tick,
                    self.flowmod_tick,
                    self.stats_req_tick,
                    self.stats_reply_tick,
                    self.flows_parsed_tick,
                    t1,
                    t2,
                    t3,
                    t_tot,
                    t_max,
                    round(tcam_util, 2),
                    round(self.latest_flow_pkt_rate, 2),
                    round(self.latest_h_src, 4),
                    round(self.latest_h_port, 4),
                    round(self.latest_poll_rx_time, 2),
                ]
            )
            self.csv_file.flush()

            # Reset per-second rolling counters
            self.pktin_tick = 0
            self.flowmod_tick = 0
            self.stats_req_tick = 0
            self.stats_reply_tick = 0
            self.flows_parsed_tick = 0
