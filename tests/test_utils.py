import pytest
from fw_file_rs.dcm import create_dcm_as_bytes, parse_header

P_ID = "000000000000000000000001"
PRJ = {"_id": P_ID, "label": "Project", "parents": {"group": "group"}}
DEID_PROFILE = """
dicom:
  fields:
    - name: PatientID
      replace-with: REPLACED
"""
DCM_DICT = {
    "PatientID": "PatientID",
    "StudyDescription": "StudyDescription",
    "SeriesDescription": "SeriesDescription",
    "PixelData": b"\x00" * 10,
}


@pytest.fixture
def api(api):
    api.add_response(f"/api/projects/{P_ID}", PRJ)
    return api


def test_utils_deid_with_project_deid_profile(cli, tmp_path, api):
    api.add_response(f"/api/projects/{P_ID}/settings/deid_profile", DEID_PROFILE)
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    dcm_path = src_dir / "test.dcm"
    dcm_path.write_bytes(create_dcm_as_bytes(DCM_DICT))
    cmd = f"utils deid {dcm_path} -p{P_ID}"
    result = cli.run(cmd, cwd=src_dir)
    assert result.exit_code == 0
    dst_path = src_dir / "test_deid.dcm"
    assert dst_path.exists()
    dcm_header = parse_header(dst_path.read_bytes())
    assert dcm_header["PatientID"] == "REPLACED"
    assert dcm_header["StudyDescription"] == "StudyDescription"
    assert dcm_header["SeriesDescription"] == "SeriesDescription"


def test_utils_deid_with_local_deid_profile(cli, tmp_path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    profile_path = src_dir / "profile.yml"
    profile_path.write_text(DEID_PROFILE)
    dcm_path = src_dir / "test.dcm"
    dcm_path.write_bytes(create_dcm_as_bytes(DCM_DICT))
    cmd = f"utils deid {dcm_path} --deid-profile {profile_path}"
    result = cli.run(cmd, cwd=src_dir)
    assert result.exit_code == 0
    dst_path = src_dir / "test_deid.dcm"
    assert dst_path.exists()
    dcm_header = parse_header(dst_path.read_bytes())
    assert dcm_header["PatientID"] == "REPLACED"
    assert dcm_header["StudyDescription"] == "StudyDescription"
    assert dcm_header["SeriesDescription"] == "SeriesDescription"


def test_utils_deid_with_output(cli, tmp_path, api):
    api.add_response(f"/api/projects/{P_ID}/settings/deid_profile", DEID_PROFILE)
    src_dir = tmp_path / "src"
    dst_dir = tmp_path / "dst"
    src_dir.mkdir()
    dcm_path = src_dir / "test.dcm"
    dcm_path.write_bytes(create_dcm_as_bytes(DCM_DICT))
    dst_path = dst_dir / "output.dcm"
    cmd = f"utils deid {dcm_path} -p{P_ID} --output {dst_path}"
    result = cli.run(cmd)
    assert result.exit_code == 0
    assert dst_path.exists()
    dcm_header = parse_header(dst_path.read_bytes())
    assert dcm_header["PatientID"] == "REPLACED"


def test_utils_deid_with_output_creates_parent_dirs(cli, tmp_path, api):
    api.add_response(f"/api/projects/{P_ID}/settings/deid_profile", DEID_PROFILE)
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    dcm_path = src_dir / "test.dcm"
    dcm_path.write_bytes(create_dcm_as_bytes(DCM_DICT))
    dst_path = tmp_path / "nested" / "dir" / "output.dcm"
    cmd = f"utils deid {dcm_path} -p{P_ID} --output {dst_path}"
    result = cli.run(cmd)
    assert result.exit_code == 0
    assert dst_path.exists()
    dcm_header = parse_header(dst_path.read_bytes())
    assert dcm_header["PatientID"] == "REPLACED"


def test_utils_deid_with_stdout(cli, tmp_path, api):
    api.add_response(f"/api/projects/{P_ID}/settings/deid_profile", DEID_PROFILE)
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    dcm_path = src_dir / "test.dcm"
    dcm_path.write_bytes(create_dcm_as_bytes(DCM_DICT))
    cmd = f"utils deid {dcm_path} -p{P_ID} --output -"
    result = cli.run(cmd)
    assert result.exit_code == 0
    dcm_header = parse_header(result.stdout_bytes)
    assert dcm_header["PatientID"] == "REPLACED"
    assert dcm_header["StudyDescription"] == "StudyDescription"


def test_utils_deid_file_not_exists(cli, tmp_path, api):
    cmd = f"utils deid /nonexistent/file.dcm -p{P_ID}"
    result = cli.run(cmd)
    assert result.exit_code == 1
    assert "file does not exist" in result.stderr


def test_utils_deid_no_project_profile(cli, tmp_path, api):
    api.add_response(f"/api/projects/{P_ID}/settings/deid_profile", status=404)
    dcm_path = tmp_path / "test.dcm"
    dcm_path.write_bytes(create_dcm_as_bytes(DCM_DICT))
    cmd = f"utils deid {dcm_path} -p{P_ID}"
    result = cli.run(cmd)
    assert result.exit_code == 1
    assert "does not have a de-identification profile" in result.stderr


def test_utils_deid_no_project_and_deid_profile_specified(cli, tmp_path):
    dcm_path = tmp_path / "test.dcm"
    dcm_path.write_bytes(create_dcm_as_bytes(DCM_DICT))
    cmd = f"utils deid {dcm_path}"
    result = cli.run(cmd)
    assert result.exit_code == 1
    assert "Project or deid profile is required" in result.stderr
