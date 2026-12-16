"""Reading/handling of csv and xlsx files."""

import os
from datetime import datetime

import numpy as np
import pandas as pd

from metroloshiny.utils.common_utils import (
    get_delta_t_median,
    identify_date_format,
    identify_time_format,
)
from metroloshiny.utils.dataframe_utils import (
    convert_date_column,
    convert_power_column,
)


def get_power_measurement(path: str) -> tuple[str, pd.DataFrame]:
    """Parse supported power measurement files.

    Wrapper function that tries to parse different supported files.

    Currently supported:
        - "Simone's" csv (ThorLabs Optical Parameter Monitor file)
        - "Tom's" xlsx (Custom NIS / JOBS output file)

    Parameters
    ----------
    path : str
        Path to file

    Returns
    -------
    str
        file type output identifier
            - "simpleXLSX" for a simple (manual) xlsx file
            - "nis_job" for Tom's file
            - "thorlabs" for Simone's file
            - TODO others to be implemented
    pd.DataFrame
        - DataFrame with columns = ? Line [nm] ?|Power [%]|'Date'
        - For Tom's file there is an additional column "Objective" at the beginning

    Raises
    ------
    NotImplementedError
        If file(s) not in the expected format.
        Or also for other errors...
    """
    # Init some place holders
    df = None
    possible_exception = []
    if path.endswith(".xlsx"):
        # Try reading simple xlsx file
        try:
            df = read_simple_xlsx(path)
            return "simpleXLSX", df
        except Exception as err:
            possible_exception.append(f"Simple XLSX file: {err!s}")
        # Try reading NIS JOB xlsx from Tom
        try:
            df = read_nis_job_xlsx(path)
            return "nis_job", df
        except Exception as err:
            possible_exception.append(f"ThorLabs XLSX file: {err!s}")
        # TODO implement try reading other xlsx files

        # Reading the file is not implemented
        raise NotImplementedError(
            f"The .xlsx file could not be read: {possible_exception}"
        )

    elif path.endswith(".csv"):
        # Try reading Thorlabs csv from Simone
        try:
            df = read_thorlabs_csv(path)
            return "thorlabs", df
        except Exception as err:
            possible_exception = err
        # TODO implement try reading other csv files

        # Reading the file is not implemented
        raise NotImplementedError(
            f"The .csv file could not be read: {possible_exception}"
        )

    else:
        raise NotImplementedError(f"Your file type is not implemented: {path}")


def get_long_term_power_measurement_nis(path: str) -> dict:
    """Get the long term power measurements from a NIS xlsx.

    The xlsx file is very similar to the one for the power measurement
    at objective one (see function: `read_nis_job_xlsx()`).
    Measurement JOB automation adapted from the one Tom Lumen.

    Calculates the median ∆t between measurement time-points,
    rounds to integer, and resets the time-points accordingly.

    Parameters
    ----------
    path : str
        Path to file

    Returns
    -------
    dict
        - key = objective
        - values = tuple[list[pd.Dataframe], list[str], list[int], list[float]]:
        - List[pd.DataFrame] with columns: Time (s) and Power (wM)
        - list[str]: dates YYYYMMDD
        - list[int]: wavelengths in nm
        - float: Measurement interval in seconds

    Raises
    ------
    TypeError
        - If pah is not a str
    NotImplementedError
        - If not an .xlsx file
        - If the .xlsx file is not in the expected format
    RuntimeError
        - If an excel file has the same objective name on multiple sheets
    """
    # Sanity test
    if not isinstance(path, str):
        raise TypeError("Only string paths are supported.")
    # Only support csv files
    if not path.endswith(".xlsx"):
        raise NotImplementedError(
            "Reading NIS JOBs power measurement only implemented for excel files."
        )

    # Read file and determine the number of sheets
    file = pd.ExcelFile(path)
    sheets = file.sheet_names

    # Init output dictionary, with key = str(objective name),
    #   value = tuple(list(pd.DataFrame), list(dates), list(wavelengths), float(interval))
    out_dict = {}

    # Open the full sheet to identify extra info
    for sheet in sheets:
        df = pd.read_excel(file, sheet_name=sheet)
        # Find the power unit (if None -> no measurements for this sheet) ####
        # Find the cell (first col) that startswith "All values" to identify unit
        first_col = df.iloc[:, 0]
        info = first_col[
            first_col.astype(str).str.startswith("All values", na=False)
        ]
        info = info.iloc[0] if not info.empty else None
        if info is None:
            # Skip this sheet
            continue
        power_unit = str(info).split(",")[0].split(" ")[-1]

        # Get the Date              ##########################################
        # Date is the column headers (col H / 8th col)
        date = df.columns[7]
        # The date may be read already as date time object
        if str(date).startswith("da"):
            # Date is missing...
            date = "date-missing"
        # If date is already a datetime object - DONT trust it
        # FIXME it is not really reliable how excel writes date formats
        elif isinstance(date, datetime):
            # Reading dateformat may be wrong in most cases (day and month switched)
            # I saw that month and day may be switched
            date = "date-missing"
        else:
            # Convert the date string from dd-mm-yyyy to YYYYmmdd
            # Attention the string format may be different per PC (found dd/mm/YY) currently not checked
            try:
                date = datetime.strptime(date, "%d-%m-%Y").strftime("%Y%m%d")
            except ValueError:
                # Could not parse date (with expected format)
                date = "date-missing"

        # Identify the row that starts with "Time"
        row_idx = df.iloc[:, 0].astype(str).str.startswith("Time", na=False)
        row_idx = df.index[row_idx][0] if row_idx.any() else None
        if row_idx is None:
            # Probably the file is wrong!
            raise NotImplementedError(
                "File does not seem to be the expected NIS JOBs file."
            )

        # Identify the objective name
        objective = df.iloc[row_idx - 2, 0]

        # Create the power measurement table        ##########################
        # Get the headers
        headers = list(df.iloc[row_idx + 1])
        headers[0] = "Time (s)"  # First header is nan by default
        # Rename "xxx nm" to "xxx"
        headers = [int(x.split(" ")[0]) if "nm" in x else x for x in headers]

        # Remove unnecessary first rows
        df = df.iloc[row_idx + 1 :]
        # Rename headers, then drop the headers row
        df.columns = headers
        df = df.iloc[1:]
        df = df.reset_index(drop=True)

        # Drop columns that start with "Wavelength"
        cols = [x for x in df.columns if str(x).startswith("Wavelength")]
        df = df.drop(columns=cols)

        # Identify the measurement interval     ##############################
        interval = round(get_delta_t_median(df["Time (s)"]), 0)

        # Reset the time columns (starting at 0 and incrementing by the interval)
        df["Time (s)"] = np.arange(
            0, int(interval) * len(df), int(interval), dtype=float
        )

        # Split the dataframe into ones per wavelength
        sheet_dfs = []
        sheet_waves = [int(x) for x in df.columns[1:]]
        sheet_dates = [date] * len(sheet_waves)

        for wave in sheet_waves:
            cur_df = df[["Time (s)", wave]]
            cur_df.rename(
                columns={wave: f"Power ({power_unit})"}, inplace=True
            )
            cur_df = convert_power_column(cur_df)
            sheet_dfs.append(cur_df)

        # Save to the results dictionary
        if objective in out_dict.keys():
            # In theory this should not happen, unless the microscope has twice the same one
            raise RuntimeError(
                f"File contains multiple sheets for the same objective: {objective}"
            )
        out_dict[objective] = (sheet_dfs, sheet_dates, sheet_waves, interval)

    return out_dict


def get_long_term_power_measurement_thorlabs(
    path: str,
) -> tuple[pd.DataFrame, str, int, float]:
    """Get Thorlabs long term power measurements.

    Parameters
    ----------
    path : str
        Path to file

    Returns
    -------
    pd.DataFrame
        with columns:
        - Time (s), type float, measurement intervals
        - Power (mW), type float
    str
        Acquisition date (YYYYMMDD)
    int
        Wavelength in nm
    float
        Interval in s
    """
    delimiter, line, wave, start, interval, _, _ = read_thorlabs_metadata(path)
    # Convert csv to dataframe
    df = pd.read_csv(path, sep=delimiter, header=line)

    # Convert power measurements to mW
    df = convert_power_column(df)

    # Create a column for the time
    time_col = [0 + i * interval for i in range(len(df))]
    df.insert(0, "Time (s)", time_col)
    # Keep only the 2 relevant columns
    df = df[["Time (s)", "Power (mW)"]]

    # Parse the acquisition date
    acqui_date = start.strftime("%Y%m%d")

    return df, acqui_date, wave, interval


def read_multi_long_term_files(
    paths: list[str],
) -> dict[str, tuple[list[pd.DataFrame], list[str], list[int], float]]:
    """Read multiple long term power measurements.

    Implemented for:
    - NIS automated xlsx files
    - CSV files from thorlabs

    Checks if all (csv) files have the same interval.

    Parameters
    ----------
    paths : list[str]
        List of file paths

    Returns
    -------
    dict
        with key = objective name (or "No selection available" if unknown) and values = tuple of
        - list[pd.DataFrame] DataFrame per "file", with columns: Time (s) and Power (wM)
        - list[str] List of dates per "file"
        - list[int] List of wavelengths per "file" in nm
        - float Measurement interval in seconds

    Raises
    ------
    IOError
        If paths are a mix of csv and xlsx files.
    NotImplementedError
        If multiple xlsx files selected.
    TypeError
        If the paths parameter is not a list.
    ValueError
        If files do not have all the same interval value.
    """
    # Sanity check
    if not isinstance(paths, list):
        raise TypeError(
            f"The paths parameter must be a list of strings. Got <{type(paths)}>."
        )

    # Do not allow a mix of csv and xlsx files
    xlsx_file = False
    csv_file = False
    for f in paths:
        if f.endswith(".xlsx"):
            xlsx_file = True
        if f.endswith(".csv"):
            csv_file = True

    if xlsx_file and csv_file:
        raise IOError("Cannot read a mix of .xlsx and .csv files.")

    # Read the xlsx thorlabs file
    if xlsx_file:
        if len(paths) > 1:
            raise NotImplementedError("Multiple .xlsx files not supported.")
        return get_long_term_power_measurement_nis(paths[0])

    dfs = []
    dates = []
    waves = []
    interval = -1.0

    for f in paths:
        df, date, wave, i = get_long_term_power_measurement_thorlabs(f)
        dfs.append(df)
        dates.append(date)
        waves.append(wave)
        if interval == -1.0:
            interval = i
        elif interval != i:
            raise ValueError(
                f"Files do not have matching measuring intervals. Got {i} and {interval} seconds."
            )

    return {"Unknown objective": (dfs, dates, waves, interval)}


def read_thorlabs_metadata(path: str, skip_interval: bool = False) -> tuple:
    """Read measurement metadata from a Thorlabs csv file.

    Parameters
    ----------
    path : str
        Path to file
    skip_interval : bool
        Skips interval parsing and sets it to None. Default = False

    Returns
    -------
    str
        CSV file delimiter
    int
        Starting line of the data
    int
        Measurement wavelength in nm
    datetime
        Measurement start date and time
    Optional[float]
        Measurement interval in seconds
    str
        Date format. E.g. "%m/%d/%Y"
    str
        Time format. E.g. "%H:%M:%S"

    Raises
    ------
    IOError
        If path not a string
    FileNotFoundError
    NotImplementedError
        - For non-csv files
        - Or if it does not seem to be a Thorlabs file
    RunTimeError
        - If the wavelength could not be parsed
        - Or if interval could not be parsed (if not skipped)
    """
    # Sanity test
    if not isinstance(path, str):
        raise IOError("Only string paths are supported.")
    # Check file exists
    if not os.path.exists(path):
        raise FileNotFoundError(f"File does not exist: {path}")
    # Only support csv files
    if not path.endswith(".csv"):
        raise NotImplementedError(
            "Reading Thorlabs only implemented for CSV files."
        )
    # Try to identify specific elements in the expected csv file
    delimiter = first_line = start_date = start_time = interval = (
        wavelength
    ) = header = None

    with open(path, mode="r", encoding="utf-8") as file:
        for i, l in enumerate(file):
            # Remove trailing new line characters
            line = l.rstrip("\n")
            # Identify the file delimiter
            if line.startswith("Delimiter Used"):
                delimiter = line.split("'")[1]
            # Identify the measurement start
            if line.startswith("Start of Measurement"):
                start_date = line.split(" ")[-2]
                start_time = line.split(" ")[-1]
            # Identify the interval
            if line.startswith("Sample Interval"):
                interval = line
            # Find the first data line & remember header for date/time formats
            if line.startswith("Samples"):
                first_line = i - 2
                # Needs to be offset
                # Remember header to extract date/time formats
                header = line
            # Find the wavelength used
            if line.startswith("Wavelength"):
                wavelength = line.split(" ")[-2]
                try:
                    wavelength = int(wavelength)
                except ValueError as err:
                    raise RuntimeError(
                        "Could not identify the used Wavelength from: "
                        f"{line}, using <{' '.join(line.split(' ')[-2:])}>"
                    ) from err
    file.close()
    # Raise NotImplementedError if crucial elements could not be identified
    if None in [delimiter, first_line, wavelength]:
        raise NotImplementedError(
            "File does not seem to be the expected Thorlabs file."
        )

    # Parse the start date and time
    header = header.split(delimiter)
    date_format = identify_date_format(header[1])
    time_format = identify_time_format(header[2])
    start = datetime.strptime(
        str(start_date) + str(start_time), date_format + time_format
    )

    # Skip interval parsing
    if skip_interval:
        return (
            delimiter,
            first_line,
            wavelength,
            start,
            None,
            date_format,
            time_format,
        )

    # Parse the measurement interval
    interval = interval.split(delimiter)[-1]
    interval = interval.strip(" ")
    interval_unit = interval.split(" ")[1]
    try:
        interval_dt = float(interval.split(" ")[0])
    except ValueError as err:
        raise RuntimeError(
            f"Could not parse the interval from: {interval.split(' ')}"
        ) from err
    if interval_unit not in ["s", "m"]:
        raise RuntimeError(
            f"Unknown interval unit: <{interval}>. Only 's' & 'm' supported."
        )
    if interval_unit == "m":
        interval_dt = interval_dt * 60

    return (
        delimiter,
        first_line,
        wavelength,
        start,
        interval_dt,
        date_format,
        time_format,
    )


def read_thorlabs_csv(path: str) -> pd.DataFrame:
    """Try reading a thorlabs power measurement file.

    Creates a dataframe similar to the google spread sheet, with columns:
    ["? Line [nm]", "Power [%]", "'the date'"]

    Parameters
    ----------
    path : str
        Path to file.

    Returns
    -------
    pd.DataFrame

    Raises
    ------
    NotImplementedError
        If not csv or file not as expected.
    """
    # Get the relevant metadata from the csv file (may raise exceptions)
    delimiter, first_line, wavelength, _date, _, _, _ = read_thorlabs_metadata(
        path, skip_interval=True
    )

    # Convert csv to dataframe
    df = pd.read_csv(path, sep=delimiter, header=first_line)
    # Remove "unnamed" columns
    cols = [x for x in df.columns if x.startswith("Unnamed")]
    df = df.drop(columns=cols)
    # Remove the "Time.." column
    cols = [x for x in df.columns if x.startswith("Time")]
    df = df.drop(columns=cols)

    # Convert the date to YYYYmmdd
    df = convert_date_column(df)
    # Convert power measurements to mW
    df = convert_power_column(df)

    # Make the table ~similar~ to the google sheet
    # |   ? Line [nm] ?	|   Power [%]	|   'Date'
    # Get the date as string, then drop the col
    date = str(df.iloc[0, 1])
    df = df.drop(columns=df.columns[1])
    # 2 columns left: "Samples " (-> Power) and "Power" (-> date)
    # Rename columns
    df.columns = ["Power [%]", date]

    # Make the new Power column values "Sample: " + cell value
    df["Power [%]"] = "Sample: " + df["Power [%]"].astype(str)

    # Add the wavelength as first column
    df.insert(0, "? Line [nm]", wavelength)
    return df


def read_simple_xlsx(path: str) -> pd.DataFrame:
    """Try reading xlsx file manually generated (power measurements).

    Creates a dataframe similar to the google spread sheet, with columns:
    ["? Line [nm]", "Power [%]", "'the date'"]

    Parameters
    ----------
    path : str
        Path to file.

    Returns
    -------
    pd.DataFrame

    Raises
    ------
    NotImplementedError
        If not xlsx or file not as expected.
    """
    # Sanity test
    if not isinstance(path, str):
        raise IOError("Only string paths are supported.")
    # Only support csv files
    if not path.endswith(".xlsx"):
        raise NotImplementedError("Not an excel files.")

    # Read the file into pandas
    df = pd.read_excel(path)
    # Check the file
    if df.empty:
        raise NotImplementedError("Empty file.")
    if (
        len(df.columns) != 3
        or "Wavelength" != df.columns[0]
        or "Power" != df.columns[1]
    ):
        raise NotImplementedError("Columns not as expected.")
    if df.columns[2] not in ["nW", "µW", "mW", "W"]:
        raise NotImplementedError(
            f"Measurement unit <{df.columns[2]}> is unknown."
        )
    for col in df.columns:
        if df[col].dtype not in ["int64", "float64"]:
            raise NotImplementedError(f"Data (in column {col}) is not numeric")
    # Do not allow missing values
    if df.isna().any().any():
        raise NotImplementedError("Data contains missing values.")

    # Rename the columns to ensure measurements in mW
    new_cols = ["? Line [nm]", "prct", f"Power ({df.columns[2]})"]
    df.columns = new_cols
    df = convert_power_column(df)

    # Final renaming of the columns
    new_cols = ["? Line [nm]", "Power [%]", "date-missing"]
    df.columns = new_cols
    return df


def read_nis_job_xlsx(path: str) -> pd.DataFrame:
    """Try reading xlsx file generated by NIS' JOBS by Tom Lumen.

    Creates a dataframe similar to the google spread sheet, with columns:
    ["Objective","? Line [nm]", "Power [%]", "'the date'"]
    Thus, needs filtering by objective.

    It may also contain multiple date columns, if xlsx sheets have different dates.
    Or a date column: "date-missing" if the date could not be parsed / was missing.

    Parameters
    ----------
    path: str
        Path to file.

    Returns
    -------
    pd.DataFrame

    Raises
    ------
    NotImplementedError
        If not xlsx or file not as expected.
    """
    # Sanity test
    if not isinstance(path, str):
        raise IOError("Only string paths are supported.")
    # Only support csv files
    if not path.endswith(".xlsx"):
        raise NotImplementedError(
            "Reading NIS JOBs power measurement only implemented for excel files."
        )

    # Read file and determine the number of sheets
    file = pd.ExcelFile(path)
    sheets = file.sheet_names

    # Init place holder for "merged" dataframe
    df_final = pd.DataFrame()

    # Open the full sheet to identify extra info
    for sheet in sheets:
        df = pd.read_excel(file, sheet_name=sheet)
        # Find the power unit (if None -> no measurements for this sheet) ####
        # Find the cell (first col) that startswith "All values" to identify unit
        first_col = df.iloc[:, 0]
        info = first_col[
            first_col.astype(str).str.startswith("All values", na=False)
        ]
        info = info.iloc[0] if not info.empty else None
        if info is None:
            # Skip this sheet
            continue
        power_unit = str(info).split(",")[0].split(" ")[-1]

        # Get the Date              ##########################################
        # Date is the column headers (col H / 8th col)
        date = df.columns[7]
        # The date may be read already as date time object
        if str(date).startswith("da"):
            # Date is missing...
            date = "date-missing"
        # If date is already a datetime object - DONT trust it
        # FIXME it is not really reliable how excel writes date formats
        elif isinstance(date, datetime):
            # Reading dateformat may be wrong in most cases (day and month switched)
            # I saw that month and day may be switched
            date = "date-missing"
        else:
            # Convert the date string from dd-mm-yyyy to YYYYmmdd
            # Attention the string format may be different per PC (found dd/mm/YY) currently not checked
            try:
                date = datetime.strptime(date, "%d-%m-%Y").strftime("%Y%m%d")
            except ValueError:
                # Could not parse date (with expected format)
                date = "date-missing"

        # Identify the row that starts with "Power"
        row_idx = df.iloc[:, 0].astype(str).str.startswith("Power", na=False)
        row_idx = df.index[row_idx][0] if row_idx.any() else None
        if row_idx is None:
            # Probably the file is wrong!
            raise NotImplementedError(
                "File does not seem to be the expected NIS JOBs file."
            )

        # Identify the objective name
        objective = df.iloc[row_idx - 2, 0]

        # Create the power measurement table        ##########################
        # Get the headers
        headers = list(df.iloc[row_idx + 1])
        headers[0] = "Power [%]"
        # Rename "xxx nm" to "xxx"
        headers = [int(x.split(" ")[0]) if "nm" in x else x for x in headers]

        # Remove unnecessary first rows
        df = df.iloc[row_idx + 1 :]
        # Rename headers, then drop the headers row
        df.columns = headers
        df = df.iloc[1:]
        df = df.reset_index(drop=True)

        # Drop columns that start with "Wavelength"
        cols = [x for x in df.columns if str(x).startswith("Wavelength")]
        df = df.drop(columns=cols)

        # Transpose the df, to have 3 cols (Power, Line, Value/date)
        df = df.melt(
            id_vars="Power [%]",
            var_name="? Line [nm]",
            value_name="Value",  # FIXME should be the date! (also below...)
        )
        # Make sure that the Line values are integers
        df["? Line [nm]"] = df["? Line [nm]"].astype(int)

        # Make sure that the values are floats
        df["Value"] = df["Value"].astype(float)

        # Swap Power and Line columns
        df = df.reindex(columns=["? Line [nm]", "Power [%]", "Value"])

        # Make sure power measurements are in mW
        final_col_names = list(df.columns)
        # Temporary rename of the column headers -> last col = "Power (unit)"
        cols = ["Line", "prct", f"Power ({power_unit})"]
        df.columns = cols
        df = convert_power_column(df)
        # Rename the columns to the previous & change "Value" to the date
        final_col_names[-1] = date
        df.columns = final_col_names

        # Insert an objective column at the first position
        df.insert(0, "Objective", f"{sheet}: {objective}")

        # Merge the dataframes from the different sheets
        df_final = pd.concat([df_final, df])

    # If the final dataframe is empty, nothing could be read. Hence, xlsx file not in expected format
    if df_final.empty:
        raise NotImplementedError(
            "File does not seem to be the expected NIS JOB file."
        )

    return df_final
