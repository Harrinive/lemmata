from pathlib import Path

import h5py
import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("arg", ["data_path", "hdf5_path"])
def test_inspection_refuses_outside_and_indirect_data(tmp_path: Path, arg: str) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "other.h5"
    with h5py.File(outside, "w") as f:
        f["private/value"] = [1234]
    with h5py.File(root / "input.h5", "w") as f:
        f["copy"] = h5py.ExternalLink(str(outside), "/private")
        f["value"] = [17]
        layout = h5py.VirtualLayout((1,), dtype="i8")
        layout[:] = h5py.VirtualSource(str(outside), "/private/value", shape=(1,))
        f.create_virtual_dataset("virtual", layout)
    inspect = build_workbench_mcp_server(root)._tool_manager._tools["inspect_studies"].fn
    for path, key in [
        (str(outside), "/private/value"),
        ("input.h5", "/copy/value"),
        ("input.h5", "/virtual"),
    ]:
        response = inspect(**{arg: path}, dataset=key)
        assert response.get("error"), response
        assert "1234" not in str(response)
    assert not inspect(**{arg: "input.h5"}, dataset="/value").get("error")
