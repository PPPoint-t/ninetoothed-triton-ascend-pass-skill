import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import pytest_bridge


@pytest.fixture
def configured_bridge(tmp_path, monkeypatch):
    root = tmp_path / "target"
    package = ModuleType("ninetoothed")
    package.__file__ = str(root / "src/ninetoothed/__init__.py")
    compiler_package = ModuleType("ninetoothed.compiler")
    driver = ModuleType("ninetoothed.compiler.driver")
    runtime = ModuleType("ninetoothed.compiler.runtime")

    class Compiler:
        def compile(self, request):
            return request

        def materialize(self, *args):
            return "不应调用"

    class Handle:
        launched = False

        def __call__(self, *args, **kwargs):
            self.launched = True

    driver.Compiler, runtime.Handle = Compiler, Handle
    runtime.materialize = lambda *args: "不应调用"
    package.compiler = compiler_package
    compiler_package.driver, compiler_package.runtime = driver, runtime
    for name, module in {
        "ninetoothed": package,
        "ninetoothed.compiler": compiler_package,
        "ninetoothed.compiler.driver": driver,
        "ninetoothed.compiler.runtime": runtime,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setenv("NT_PASS_TARGET", str(root))
    monkeypatch.setenv("NT_PASS_BACKEND", "triton-ascend")
    monkeypatch.setenv("NT_PASS_EVIDENCE", str(tmp_path / "evidence"))
    monkeypatch.setenv("NT_PASS_NODE", "tests/test_clamp.py::test_clamp[npu]")
    torch = ModuleType("torch")

    class Tensor:
        def __init__(self, device="npu"):
            self.device = SimpleNamespace(type=device)

    torch.Tensor = Tensor
    torch.npu = SimpleNamespace(is_initialized=lambda: False, synchronize=lambda: None)
    monkeypatch.setitem(sys.modules, "torch", torch)
    config = SimpleNamespace()
    yield config, Compiler, Handle, runtime
    pytest_bridge.pytest_unconfigure(config)


def test_wrong_actual_backend_cannot_launch(configured_bridge, monkeypatch):
    config, compiler, handle_class, _ = configured_bridge
    monkeypatch.setenv("NT_PASS_LAYER", "设备")
    pytest_bridge.pytest_configure(config)
    wrong = SimpleNamespace(
        artifact=SimpleNamespace(backend=SimpleNamespace(value="triton"))
    )
    handle = handle_class()
    handle._compilation = wrong
    with pytest.raises(AssertionError, match="实际产物后端错误"):
        handle()
    assert not handle.launched
    with pytest.raises(AssertionError, match="实际产物后端错误"):
        compiler().compile(wrong)


def test_source_only_cannot_materialize(configured_bridge, monkeypatch):
    config, compiler, _, runtime = configured_bridge
    monkeypatch.setenv("NT_PASS_LAYER", "源码")
    pytest_bridge.pytest_configure(config)
    with pytest.raises(AssertionError, match="禁止材料化"):
        compiler().materialize(None)
    with pytest.raises(AssertionError, match="禁止材料化"):
        runtime.materialize(None)


def test_plugin_rejects_expanded_node_set(monkeypatch):
    monkeypatch.setenv("NT_PASS_NODE", "tests/test_add.py::test[npu]")
    with pytest.raises(pytest.UsageError, match="额外案例"):
        pytest_bridge.pytest_collection_modifyitems(
            None,
            [
                SimpleNamespace(nodeid="tests/test_add.py::test[npu]"),
                SimpleNamespace(nodeid="tests/test_add.py::test[cuda]"),
            ],
        )


def compilation():
    return SimpleNamespace(
        artifact=SimpleNamespace(
            backend=SimpleNamespace(value="triton-ascend"),
            primary_source="def kernel(): pass\n",
        ),
        pass_trace=("ssa.canonicalize", "ssa.triton-ascend.optimize_schedule"),
        target=SimpleNamespace(platform=SimpleNamespace(name="ascend-test")),
        kernel=SimpleNamespace(ssa="ssa fixture"),
    )


def passed_call():
    return SimpleNamespace(
        when="call",
        passed=True,
        failed=False,
        skipped=False,
        nodeid="tests/test_clamp.py::test_clamp[npu]",
        user_properties=[],
    )


def test_clamp_and_contract_classification(monkeypatch):
    monkeypatch.setenv("NT_PASS_BACKEND", "triton-ascend")
    item = SimpleNamespace(nodeid="tests/test_clamp.py::test_clamp[npu]")
    assert pytest_bridge.classification(item) == ("triton-ascend", "逐元素索引")
    item.callspec = SimpleNamespace(
        params={"runtime_contract": SimpleNamespace(target="triton")}
    )
    assert pytest_bridge.classification(item)[0] == "triton"


def test_positive_source_observation(configured_bridge, monkeypatch):
    from mdio import fields

    config, compiler, _, _ = configured_bridge
    original = compiler.compile
    monkeypatch.setenv("NT_PASS_LAYER", "源码")
    pytest_bridge.pytest_configure(config)
    value = compilation()
    assert compiler().compile(value) is value
    config._workflow_reports = [passed_call()]
    pytest_bridge.pytest_runtest_teardown(
        SimpleNamespace(config=config, nodeid=passed_call().nodeid)
    )
    pytest_bridge.pytest_sessionfinish(SimpleNamespace(config=config), 0)
    import os

    output = Path(os.environ["NT_PASS_EVIDENCE"])
    assert (output / "产物-001.py").read_text() == value.artifact.primary_source
    assert (output / "最终SSA-001.txt").read_text() == "ssa fixture"
    assert fields(output / "观测.md")["测试结论"] == "通过"
    pytest_bridge.pytest_unconfigure(config)
    assert compiler.compile is original


@pytest.mark.parametrize(
    "mutation,reason",
    [("trace", "pass trace"), ("source", "没有源码"), ("ssa", "没有最终 SSA")],
)
def test_incomplete_artifact_rejected(configured_bridge, monkeypatch, mutation, reason):
    config, compiler, _, _ = configured_bridge
    monkeypatch.setenv("NT_PASS_LAYER", "源码")
    pytest_bridge.pytest_configure(config)
    value = compilation()
    if mutation == "trace":
        value.pass_trace = ()
    elif mutation == "source":
        value.artifact.primary_source = ""
    else:
        value.kernel.ssa = None
    with pytest.raises(AssertionError, match=reason):
        compiler().compile(value)


def test_no_artifact_and_no_launch_rejected(configured_bridge, monkeypatch):
    config, compiler, _, _ = configured_bridge
    monkeypatch.setenv("NT_PASS_LAYER", "设备")
    pytest_bridge.pytest_configure(config)
    config._workflow_reports = [passed_call()]
    item = SimpleNamespace(config=config, nodeid=passed_call().nodeid)
    with pytest.raises(AssertionError, match="任何实际编译产物"):
        pytest_bridge.pytest_runtest_teardown(item)
    compiler().compile(compilation())
    with pytest.raises(AssertionError, match="实际 handle 调用"):
        pytest_bridge.pytest_runtest_teardown(item)


def test_device_observation_and_wrong_input(configured_bridge, monkeypatch):
    import torch

    config, _, handle_class, _ = configured_bridge
    monkeypatch.setenv("NT_PASS_LAYER", "设备")
    pytest_bridge.pytest_configure(config)
    handle = handle_class()
    handle._compilation = compilation()
    with pytest.raises(AssertionError, match="非 NPU"):
        handle(torch.Tensor("cpu"))
    assert not handle.launched
    handle(torch.Tensor())
    assert handle.launched and config._workflow_calls == 1
    config._workflow_reports = [passed_call()]
    pytest_bridge.pytest_runtest_teardown(
        SimpleNamespace(config=config, nodeid=passed_call().nodeid)
    )


def test_source_handle_and_runtime_initialization_rejected(
    configured_bridge, monkeypatch
):
    import torch

    config, compiler, handle_class, _ = configured_bridge
    monkeypatch.setenv("NT_PASS_LAYER", "源码")
    pytest_bridge.pytest_configure(config)
    with pytest.raises(AssertionError, match="意外执行"):
        handle_class()()
    compiler().compile(compilation())
    config._workflow_reports = [passed_call()]
    torch.npu.is_initialized = lambda: True
    with pytest.raises(AssertionError, match="初始化了 NPU"):
        pytest_bridge.pytest_runtest_teardown(
            SimpleNamespace(config=config, nodeid=passed_call().nodeid)
        )


def test_import_origin_rejected(configured_bridge, monkeypatch):
    monkeypatch.setenv("NT_PASS_LAYER", "源码")
    monkeypatch.setattr(sys.modules["ninetoothed"], "__file__", "/wrong/source.py")
    with pytest.raises(pytest.UsageError, match="不是所选目标"):
        pytest_bridge.pytest_configure(configured_bridge[0])


@pytest.mark.parametrize(
    "exitcode,skipped,status",
    [(0, False, "通过"), (1, False, "失败"), (0, True, "跳过")],
)
def test_session_status_preserves_abnormal_exit(
    configured_bridge, monkeypatch, exitcode, skipped, status
):
    import os

    from mdio import fields

    config, compiler, _, _ = configured_bridge
    monkeypatch.setenv("NT_PASS_LAYER", "源码")
    pytest_bridge.pytest_configure(config)
    compiler().compile(compilation())
    report = passed_call()
    report.skipped = skipped
    config._workflow_reports = [report]
    pytest_bridge.pytest_sessionfinish(SimpleNamespace(config=config), exitcode)
    assert (
        fields(Path(os.environ["NT_PASS_EVIDENCE"]) / "观测.md")["测试结论"] == status
    )
