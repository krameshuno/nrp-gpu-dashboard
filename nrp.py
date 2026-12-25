"""Which NRP (Nautilus) GPUs can be used right now, and with how much CPU and memory.

The node list is the public one behind https://nrp.ai/viz/resources/ (no sign-in needed).

A GPU counts as available when
    it is free,
    its node has no blocking taint (NoSchedule or NoExecute),
    its node is not reserved for a group,
    its node accepts new work (it is not cordoned or offline), and
    the node still has CPU and memory free, because a pod cannot start without them.

Almost every NRP GPU node also carries a PreferNoSchedule marker (nvidia.com/gpu). It only asks
Kubernetes to place CPU-only work elsewhere and never blocks a GPU pod, so it is ignored, as it
is on NRP's own resources page.
"""

from __future__ import annotations

import re
import time

import requests

RPC_URL = "https://portal.nrp.ai/rpc"
BLOCKING = {"NoSchedule", "NoExecute"}
RESERVATION = "nautilus.io/reservation"
REBOOT = "nautilus.io/kured-node-reboot"
MIN_CPU = 1                 # cores
MIN_MEMORY = 2 * 1024 ** 3  # bytes

# GPUs that NRP advertises under their own resource name. Everything else is nvidia.com/gpu.
# https://nrp.ai/documentation/userdocs/running/gpu-pods/#requesting-special-gpus
# (text found in the GPU type, resource name); the first match wins.
SPECIAL = [
    ("MIG-1g.10gb", "nvidia.com/mig-small"),
    ("A100", "nvidia.com/a100"),
    ("H100", "nvidia.com/h100"),
    ("H200", "nvidia.com/h200"),
    ("GH200", "nvidia.com/gh200"),
    ("RTX-PRO-6000", "nvidia.com/rtx6000bw"),
    ("RTX-A6000", "nvidia.com/rtxa6000"),
    ("RTX-8000", "nvidia.com/rtx8000"),
    ("A40", "nvidia.com/a40"),
]
# Every namespace starts with a quota of zero for these.
QUOTA = {"nvidia.com/a100", "nvidia.com/h100", "nvidia.com/h200", "nvidia.com/gh200"}


def fetch_nodes(tries: int = 3) -> list[dict]:
    body = {"jsonrpc": "2.0", "id": 1, "method": "guest.ListNodeInfo", "params": {}}
    for attempt in range(tries):
        try:
            response = requests.post(RPC_URL, json=body, timeout=15)
            response.raise_for_status()
            nodes = response.json()["result"]["Nodes"]
            if not nodes:
                raise ValueError("NRP sent an empty node list")
            return nodes
        except (requests.RequestException, ValueError, KeyError, TypeError):
            if attempt == tries - 1:
                raise
            time.sleep(3)
    raise AssertionError("unreachable")


def number(value) -> float:
    """NRP sends some counts as text and leaves others empty."""
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


def why_blocked(node: dict) -> str | None:
    """The reason new work cannot go to this node, or None when it can."""
    taints = node.get("Taints") or []
    if any(t.get("key") == RESERVATION for t in taints):
        return "reserved"
    if node.get("IsUnschedulable") or any(t.get("effect") in BLOCKING for t in taints):
        return "tainted"
    if number(node.get("CPUAvailableFloat", node.get("CPUAvailable"))) < MIN_CPU or number(node.get("MemoryAvailable")) < MIN_MEMORY:
        return "full"
    return None


def display_name(gpu_type: str) -> str:
    name = gpu_type.removeprefix("NVIDIA-").removeprefix("GeForce-").replace("-", " ")
    return name.removesuffix(" Generation").replace("Workstation Edition", "").strip() or "Unknown type"


def resource_name(gpu_type: str) -> str:
    for text, resource in SPECIAL:
        # Whole words only: "A40" is not "A4000", and "H200" is not "GH200".
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(text)}(?![A-Za-z0-9])", gpu_type):
            return resource
    return "nvidia.com/gpu"


def summarize(nodes: list[dict]) -> dict:
    """The document the page shows."""
    usable, skipped = [], {"reserved": 0, "tainted": 0, "full": 0}
    for node in nodes:
        free = int(number(node.get("GPUAvailable")))
        if not free:
            continue
        reason = why_blocked(node)
        if reason:
            skipped[reason] += free
            continue
        gpu_type = node.get("GPUType") or ""
        resource = resource_name(gpu_type)
        usable.append({
            "node": node["Name"],
            "gpu": display_name(gpu_type),
            "product": gpu_type,
            "resource": resource,
            "quota": resource in QUOTA,
            "gpu_free": free,
            "gpu_total": int(number(node.get("GPUCapacity"))),
            "gpu_mem": number(node.get("GPUMem")),
            "cpu_free": round(number(node.get("CPUAvailableFloat", node.get("CPUAvailable"))), 1),
            "cpu_total": number(node.get("CPUCapacity")),
            "mem_free": number(node.get("MemoryAvailable")),
            "mem_total": number(node.get("MemoryCapacity")),
            "cuda": node.get("CUDA") or "",
            "region": node.get("Region") or "",
            "reboot": any(t.get("key") == REBOOT for t in node.get("Taints") or []),
        })
    usable.sort(key=lambda n: (-n["gpu_free"], -n["cpu_free"], n["node"]))
    return {"gpus_free": sum(n["gpu_free"] for n in usable), "nodes": usable, "not_usable": skipped}
