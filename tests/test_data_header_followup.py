import io
import struct
import zipfile

import numpy as np
import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_runs import inspect_data_file


def v3(text):
    return b'\x93NUMPY\x03\x00' + struct.pack('<I', len(text)) + text


@pytest.mark.parametrize('payload', [
    b'\x93NUMPY\x03\x00\x01', v3(b'!\n'), v3(b'{}\n'),
    v3(b"{'shape': [3], 'descr': '<i8', 'fortran_order': False}"),
    v3(b"{'shape': (-3,), 'descr': '<i8', 'fortran_order': False}"),
    v3(b"{'shape': (3,), 'descr': '<i8', 'fortran_order': 0}"),
    v3(b"{'shape': (3,), 'descr': None, 'fortran_order': False}"),
    v3(b'[]'), v3(b'\xff'), v3(b"{'shape': (3,), 'descr': '<i8'}"),
    b'\x93NUMPY\x03\x00' + struct.pack('<I', 20) + b'{}',
])
@pytest.mark.parametrize('archive', [False, True])
def test_corrupt_header_is_local_error(tmp_path, payload, archive):
    target = tmp_path / ('mixed.npz' if archive else 'broken.npy')
    if archive:
        safe = io.BytesIO()
        np.save(safe, np.arange(3))
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('broken.npy', payload)
            z.writestr('safe.npy', safe.getvalue())
    else:
        target.write_bytes(payload)
    result = inspect_data_file(target)
    assert result.error
    assert [entry.path for entry in result.entries] == (['/safe'] if archive else [])
    public = WorkbenchService(tmp_path).inspect_workspace_data_file(target.name)
    assert public['error']
    assert [entry['path'] for entry in public['entries']] == (['/safe'] if archive else [])


def test_valid_unicode_v3_control(tmp_path):
    target = tmp_path / 'valid.npy'
    array = np.zeros(3, dtype=[('温度', '<f8')])
    with target.open('wb') as stream:
        np.lib.format.write_array(stream, array, version=(3, 0))
    result = inspect_data_file(target)
    assert result.error is None
    assert result.entries[0].shape == [3]
