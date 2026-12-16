"""Test functions for reading csv and similar files."""

from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

import metroloshiny.utils.read_csv as rc


def test_read_thorlabs_csv():
    """Test reading Simone's thorlabs power measurement file."""
    # Get the example file relative from this file
    example_dir = Path(__file__).parent.parent / "example_files"
    path = (
        example_dir
        / "power_at_objective_examples"
        / "example_thorlabs_powermeter_linearity-DAPI.csv"
    )

    # Make sure that the file exists
    assert path.exists(), f"Could not find the test file: {path}"

    # Read the file
    df = rc.read_thorlabs_csv(path=str(path))
    # Simple checks
    assert len(df.columns) == 3  # cols
    assert len(df) == 5  # rows
    assert "20260506" in df.columns

    # Check wrong file-type input
    path = example_dir / "metroloshiny_data_example.xlsx"
    with pytest.raises(
        NotImplementedError,
        match="Reading Thorlabs only implemented for CSV files\\.",
    ):
        rc.read_thorlabs_csv(str(path))

    # Check wrong csv file input:
    path = example_dir / "private_data_example.csv"
    with pytest.raises(
        NotImplementedError,
        match="File does not seem to be the expected Thorlabs file\\.",
    ):
        rc.read_thorlabs_csv(str(path))

    # Check non-string paths
    with pytest.raises(IOError, match="Only string paths are supported\\."):
        rc.read_thorlabs_csv(path)

    # Test an older Thorlabs version csv (comma separated instead of ";")
    test_dir = Path(__file__).parents[1] / "tests" / "test_files"
    path = str(test_dir / "thorlabs_PowerAtObjective_commaSep.csv")
    rc.read_thorlabs_csv(path)


def test_read_nis_job_xlsx():
    """Test reading Tom's NIS JOB excel file."""
    # Get the example file relative from this file
    example_dir = Path(__file__).parent.parent / "example_files"
    # Path to single objective measurement      ##############################
    path = (
        example_dir
        / "power_at_objective_examples"
        / "SoRa_SCF_TLPM_PowerCalibrationOutputFile_20260715.xlsx"
    )

    # Read the file
    df = rc.read_nis_job_xlsx(path=str(path))

    # Check the number of rows
    n_power_steps = len(list(range(5, 101, 5)))
    n_lines = 6
    assert len(df) == n_power_steps * n_lines, "Expected n rows is wrong."
    # There should be 4 columns
    assert len(df.columns) == 4
    assert "Objective" in df.columns
    # Only one objective
    objectives = np.unique(np.asarray(df["Objective"]))
    assert len(list(objectives)) == 1

    # Path to multi objective test file         ##############################
    path = (
        example_dir
        / "power_at_objective_examples"
        / "SCF_TLPM_PowerCalibrationOutputFile_test_file.xlsx"
    )
    df = rc.read_nis_job_xlsx(path=str(path))

    # There should be 4 sheets (objectives)
    objectives = np.unique(np.asarray(df["Objective"]))
    assert len(list(objectives)) == 4

    # Check the number of rows (for 4 objectives)
    assert len(df) == n_power_steps * n_lines * 4

    # Columns should be usual + 2 ('date-missing' + 1 additional date)
    assert len(df.columns) == 6
    assert "date-missing" in df.columns


def test_read_simple_xlsx():
    """Test reading a simple power measurement xlsx file."""
    # Get the example file relative from this file
    example_dir = Path(__file__).parent.parent / "example_files"
    path = (
        example_dir
        / "power_at_objective_examples"
        / "example_simple_power_measurement.xlsx"
    )

    df = rc.read_simple_xlsx(path=str(path))
    assert len(df) == 8

    # Test file with wrong measurement unit
    test_dir = Path(__file__).parent.parent / "tests" / "test_files"
    path = test_dir / "simple_power_measurement_1.xlsx"
    with pytest.raises(NotImplementedError, match=r"Measurement unit *"):
        rc.read_simple_xlsx(path=str(path))

    # Test file with missing value
    path = test_dir / "simple_power_measurement_2.xlsx"
    with pytest.raises(
        NotImplementedError, match=r"Data contains missing val*"
    ):
        rc.read_simple_xlsx(path=str(path))


def test_read_thorlabs_metadata():
    """Test read_thorlabs_metadata() function."""
    dir = (
        Path(__file__).parents[1]
        / "example_files/power_long_short_term_thorlabs_examples/"
    )
    path = dir / "example_Short_Stability_355nm_d20261007.csv"

    # Check non-str input
    with pytest.raises(IOError, match=r"Only string paths are supported."):
        rc.read_thorlabs_metadata(path)
    # Check non-csv file
    with pytest.raises(
        NotImplementedError,
        match=r"Reading Thorlabs only implemented for CSV files.",
    ):
        rc.read_thorlabs_metadata(
            str(dir.parent / "metroloshiny_data_example.xlsx")
        )
    # Check non-existing file
    with pytest.raises(FileNotFoundError, match=r"File does not exist*"):
        rc.read_thorlabs_metadata(str(dir / "someFile.txt"))

    delimiter, line, wavelength, start, interval, d_format, t_format = (
        rc.read_thorlabs_metadata(str(path))
    )
    assert delimiter == ";"
    assert line == 12, f"Startline was {line} instead of 12."
    assert wavelength == 355
    assert start == datetime(2026, 10, 7, 6, 40, 48)
    assert interval == 2.0, f"Interval was {interval} instead of '2.0'"
    assert d_format == "%m/%d/%Y"
    assert t_format == "%H:%M:%S"

    # Different valid file
    path = dir / "example_Long_Stability_560nm_d20261022.csv"
    delimiter, line, wavelength, start, interval, d_format, t_format = (
        rc.read_thorlabs_metadata(str(path))
    )
    assert delimiter == ";"
    assert line == 12, f"Startline was {line} instead of 12."
    assert wavelength == 560
    assert start == datetime(2026, 10, 22, 6, 18, 34)
    assert interval == 30.0, f"Interval was {interval} instead of '2.0'"
    assert d_format == "%m/%d/%Y"
    assert t_format == "%H:%M:%S"

    # Test an older Thorlabs version csv (comma separated instead of ";")
    test_dir = Path(__file__).parents[1] / "tests" / "test_files"
    path = str(test_dir / "thorlabs_PowerAtObjective_commaSep.csv")
    delimiter, line, wavelength, start, interval, d_format, t_format = (
        rc.read_thorlabs_metadata(path)
    )
    assert delimiter == ","
    assert line == 12
    assert wavelength == 350
    assert start == datetime(2026, 11, 25, 7, 22, 38)
    assert interval == 10.0
    assert d_format == "%m/%d/%Y"
    assert t_format == "%H:%M:%S"

    # TODO add more test to check parsing errors (-> requires faked csv files)
    #       - parsing wavelength
    #       - parsing interval
    #       - missing delimiter, wavelength and/or missing data (/header -rows)
    # TODO try reading from wrong csv file (as on line 45 here in other test)


def test_get_long_term_power_measurement_thorlabs():
    """Test the get_long_term_power_measurement_thorlabs() function."""
    dir = (
        Path(__file__).parents[1]
        / "example_files/power_long_short_term_thorlabs_examples/"
    )
    path = dir / "example_Short_Stability_355nm_d20261007.csv"

    df, date, wave, inter = rc.get_long_term_power_measurement_thorlabs(
        str(path)
    )
    assert "Time (s)" in df.columns
    assert "Power (mW)" in df.columns
    assert len(df) == 299
    assert date == "20261007"
    assert wave == 355
    assert inter == 2.0

    # Different valid file
    path = dir / "example_Long_Stability_560nm_d20261022.csv"
    df, date, wave, inter = rc.get_long_term_power_measurement_thorlabs(
        str(path)
    )
    assert "Time (s)" in df.columns
    assert "Power (mW)" in df.columns
    assert len(df) == 241
    assert date == "20261022"
    assert wave == 560
    assert inter == 30


def test_read_multi_long_term_files():
    """Test the read_multi_long_term_files() function."""
    dir = (
        Path(__file__).parents[1]
        / "example_files/power_long_short_term_thorlabs_examples/"
    )

    paths = [
        str(dir / "example_Short_Stability_355nm_d20261007.csv"),
        str(dir / "example_Short_Stability_470nm_d20261007.csv"),
    ]
    data = rc.read_multi_long_term_files(paths)
    dfs, dates, waves, interval = data[next(iter(data))]
    assert len(dfs) == 2
    assert "20261007" in dates
    assert len(dates) == 2
    assert len(waves) == 2
    assert 355 in waves
    assert 470 in waves
    assert interval == 2.0

    # Test for error if intervals dont match
    paths.append(str(dir / "example_Long_Stability_560nm_d20261022.csv"))
    with pytest.raises(
        ValueError,
        match=r"Files do not have matching measuring intervals. Got *",
    ):
        rc.read_multi_long_term_files(paths)

    # Check for IOError for mix of csv and xlsx files
    paths.append(str(dir / "NIS_automation_ShortStabilityOutput_example.xlsx"))
    with pytest.raises(IOError, match=r"Cannot read a mix"):
        rc.read_multi_long_term_files(paths)

    # Check NotImplementedError for multiple xlsx files
    dir = Path(__file__).parents[1] / "tests/test_files"
    paths = [
        str(dir / "NIS_auto_short_term_duplicate_objective.xlsx"),
        str(dir / "NIS_auto_short_term_multiObjective.xlsx"),
    ]
    with pytest.raises(NotImplementedError, match=r"Multiple .xlsx files not"):
        rc.read_multi_long_term_files(paths)

    # Check a non list paths parameter
    with pytest.raises(TypeError, match=r"The paths parameter must be a list"):
        data = rc.read_multi_long_term_files(
            str(dir / "NIS_auto_short_term_multiObjective.xlsx")
        )
    # Test xlsx implementation (NIS automation)
    data = rc.read_multi_long_term_files(
        [str(dir / "NIS_auto_short_term_multiObjective.xlsx")]
    )
    assert len(data) == 3
    # The rest is tested int he specific get_long_term_power_measurement_nis() function


def test_get_long_term_power_measurement_nis():
    """Test the get_long_term_power_measurement_nis() function."""
    dir = (
        Path(__file__).parents[1]
        / "example_files/power_long_short_term_thorlabs_examples/"
    )

    path = str(dir / "NIS_automation_ShortStabilityOutput_example.xlsx")

    data = rc.get_long_term_power_measurement_nis(str(path))
    assert len(data.keys()) == 1
    objective = "PLAN APO λD 10x OFN25 DIC N1"
    assert objective in data.keys()
    num_waves = len(data[objective][2])
    assert num_waves == 5, f"Expected 5 wavelengths but got {num_waves}."
    date = data[objective][1][0]
    assert date == "date-missing"

    with pytest.raises(TypeError, match=r"Only string paths"):
        rc.get_long_term_power_measurement_nis(Path(path))

    with pytest.raises(NotImplementedError, match=r"Reading NIS JOBs power"):
        rc.get_long_term_power_measurement_nis("./not_an_Excel_file.csv")

    # Check for RuntimeError, when same objective on multiple sheets
    dir = Path(__file__).parents[1] / "tests/test_files"
    path = dir / "NIS_auto_short_term_duplicate_objective.xlsx"
    with pytest.raises(
        RuntimeError,
        match=r"File contains multiple sheets for the same objective",
    ):
        rc.get_long_term_power_measurement_nis(str(path))

    # Test xlsx file with multiple objectives
    path = dir / "NIS_auto_short_term_multiObjective.xlsx"
    data = rc.get_long_term_power_measurement_nis(str(path))
    assert len(data) == 3
    assert "PLAN APO λD 10x OFN25 DIC N1" in data.keys()
    assert "PLAN APO λD 20x OFN25 DIC N1" in data.keys()
    assert "PLAN APO λD 30x OFN25 DIC N1" in data.keys()
    assert num_waves == 5
    assert data[objective][1][0] == "date-missing"


if __name__ == "__main__":
    pass
