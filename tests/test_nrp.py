import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import nrp

SOFT = {"key": "nvidia.com/gpu", "value": "Exists", "effect": "PreferNoSchedule"}


def node(**changes):
    base = {"Name": "n1", "Taints": [SOFT], "IsUnschedulable": False, "GPUType": "NVIDIA-A10", "GPUAvailable": "3",
            "GPUCapacity": "8", "GPUMem": 24e9, "CPUAvailableFloat": 12, "CPUCapacity": 64,
            "MemoryAvailable": 200e9, "MemoryCapacity": 500e9}
    return {**base, **changes}


def taint(key, effect, value="x"):
    return {"key": key, "value": value, "effect": effect}


def test_soft_marker_does_not_hide_a_node():
    result = nrp.summarize([node(), node(Name="n2", Taints=None)])
    assert result["gpus_free"] == 6 and len(result["nodes"]) == 2


def test_blocking_taints_hide_a_node():
    for effect in ("NoSchedule", "NoExecute"):
        assert nrp.why_blocked(node(Taints=[SOFT, taint("nautilus.io/issue", effect)])) == "tainted"
    assert nrp.why_blocked(node(IsUnschedulable=True)) == "tainted"


def test_a_reservation_hides_a_node_whatever_its_effect():
    for effect in ("NoSchedule", "PreferNoSchedule"):
        assert nrp.why_blocked(node(Taints=[taint("nautilus.io/reservation", effect)])) == "reserved"


def test_a_node_without_cpu_or_memory_cannot_be_used():
    assert nrp.why_blocked(node(CPUAvailableFloat=0)) == "full"
    assert nrp.why_blocked(node(MemoryAvailable=1e9)) == "full"
    assert nrp.summarize([node(CPUAvailableFloat=0)])["not_usable"]["full"] == 3


def test_nodes_with_no_free_gpu_are_left_out():
    result = nrp.summarize([node(GPUAvailable="0"), node(GPUAvailable=""), node(GPUAvailable=None)])
    assert result["nodes"] == [] and result["gpus_free"] == 0


def test_pending_reboot_is_shown_but_does_not_hide():
    assert nrp.summarize([node(Taints=[taint(nrp.REBOOT, "PreferNoSchedule", None)])])["nodes"][0]["reboot"]


def test_resource_names():
    names = {"NVIDIA-GH200-480GB": "gh200", "NVIDIA-H200-NVL": "h200", "NVIDIA-A100-80GB-PCIe": "a100",
             "NVIDIA-A100-80GB-PCIe-MIG-1g.10gb": "mig-small", "NVIDIA-RTX-A6000": "rtxa6000", "Quadro-RTX-8000": "rtx8000",
             "NVIDIA-A40": "a40", "NVIDIA-A10": "gpu", "NVIDIA-RTX-A4000": "gpu", "NVIDIA-GeForce-RTX-4090": "gpu",
             "NVIDIA-RTX-PRO-6000-Blackwell-Max-Q-Workstation-Edition": "rtx6000bw", "": "gpu"}
    assert {k: nrp.resource_name(k) for k in names} == {k: f"nvidia.com/{v}" for k, v in names.items()}


def test_display_names():
    assert nrp.display_name("NVIDIA-GeForce-RTX-3090") == "RTX 3090"
    assert nrp.display_name("Tesla-V100-SXM2-32GB") == "Tesla V100 SXM2 32GB"
    assert nrp.display_name("") == "Unknown type"
