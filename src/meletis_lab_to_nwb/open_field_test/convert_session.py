"""Primary script to run to convert a single session of open field test data."""

import csv
import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from neuroconv.datainterfaces.behavior.video.video_utils import get_video_timestamps
from neuroconv.tools.nwb_helpers import make_nwbfile_from_metadata
from neuroconv.utils import dict_deep_update, load_dict_from_file

from meletis_lab_to_nwb.genotype import get_genotype, get_strain
from meletis_lab_to_nwb.open_field_test import OpenFieldTestNWBConverter
from meletis_lab_to_nwb.session_metadata import add_session_metadata

# Per-group overrides for fiber photometry metadata in the oft_fp sub-experiment.
# Keys match the `group` column of details.csv; values populate
# `FiberPhotometry.location`, `FiberPhotometry.indicator_label`, and the human-readable
# `Indicator.description`. Group names mirror the water-consumption convention.
GROUP_FP_CONFIG = {
    # dLight_dStr → dCP, dLight_vStr → cCP confirmed by the lab.
    # fp_dat / fp_anxa1 / dat-cre / anxa1-flp: fiber in dCP to record axonal jGCaMP8m
    # signals from SN→dCP projections (same confirmation as water_consumption).
    "dLight_dStr": dict(
        location="Dorsal caudoputamen",
        fiber_insertion_key="dCP",
        indicator_label="dLight1.3b",
        optical_fiber_name="optical_fiber_cpu",
    ),
    "dLight_vStr": dict(
        location="Central caudoputamen",
        fiber_insertion_key="cCP",
        indicator_label="dLight1.3b",
        optical_fiber_name="optical_fiber_cpu",
    ),
    "fp_dat": dict(
        location="Dorsal caudoputamen",
        fiber_insertion_key="dCP",
        indicator_label="jGCaMP8m",
        optical_fiber_name="optical_fiber_cpu",
    ),
    "fp_anxa1": dict(
        location="Dorsal caudoputamen",
        fiber_insertion_key="dCP",
        indicator_label="jGCaMP8m",
        optical_fiber_name="optical_fiber_cpu",
    ),
    # OFT-specific group label for pan-DA DAT-Cre mice (same hardware/indicator as fp_dat).
    "dat-cre": dict(
        location="Dorsal caudoputamen",
        fiber_insertion_key="dCP",
        indicator_label="jGCaMP8m",
        optical_fiber_name="optical_fiber_cpu",
    ),
    # OFT-specific group label for Anxa1-Flp mice (same hardware/indicator as fp_anxa1).
    "anxa1-flp": dict(
        location="Dorsal caudoputamen",
        fiber_insertion_key="dCP",
        indicator_label="jGCaMP8m",
        optical_fiber_name="optical_fiber_cpu",
    ),
}


def _parse_session_date(video_name: str) -> datetime.datetime:
    """Parse session datetime from video filename, handling both oft_ and tmaze_ prefixes."""
    if video_name.startswith("oft_"):
        date_str = video_name[4:]
    elif video_name.startswith("tmaze_"):
        date_str = video_name[6:]
    else:
        raise ValueError(f"Unexpected video name prefix: {video_name}")
    return datetime.datetime.strptime(date_str, "%Y-%m-%dT%H_%M_%S").replace(tzinfo=ZoneInfo("Europe/Stockholm"))


def _get_sex(aligned_file_path: Path | None) -> str:
    """Extract subject sex from the first row of the aligned CSV, falling back to 'U'."""
    if aligned_file_path is None:
        return "U"
    try:
        with open(aligned_file_path) as f:
            reader = csv.DictReader(f)
            row = next(reader, None)
            if row and "sex" in row:
                sex = row["sex"]
                if isinstance(sex, str) and sex.lower() in ("m", "f"):
                    return sex.upper()
    except Exception:
        pass
    return "U"


def session_to_nwb(
    *,
    video_file_path: str | Path,
    pose_estimation_file_path: str | Path,
    output_dir_path: str | Path,
    details_row: dict,
    vame_motif_file_path: str | Path | None = None,
    vame_latent_vector_file_path: str | Path | None = None,
    vame_config_file_path: str | Path,
    signal_file_path: str | Path | None = None,
    raw_signal_file_path: str | Path | None = None,
    aligned_file_path: str | Path | None = None,
    stub_test: bool = False,
    verbose: bool = True,
):
    """Convert a single open field test session to NWB.

    Parameters
    ----------
    video_file_path : str or Path
        Path to the session video file (.mp4).
    pose_estimation_file_path : str or Path
        Path to the DeepLabCut pose estimation output (.csv).
    output_dir_path : str or Path
        Path to the directory where the NWB files will be saved.
    details_row : dict
        A dictionary containing session details from the details.csv file, with
        keys like "mouse.ID", "DoB", "group", "line", and optionally "sex".
    vame_motif_file_path : str or Path or None, optional
        Path to VAME motif .npy file, if available.
    vame_latent_vector_file_path : str or Path or None, optional
        Path to VAME latent vector .npy file, if available.
    signal_file_path : str or Path or None, optional
        Path to fiber photometry processed dF/F signal CSV, if available.
    raw_signal_file_path : str or Path or None, optional
        Path to the raw fiber photometry acquisition CSV (*_signal.csv), if available.
    aligned_file_path : str or Path or None, optional
        Path to aligned analysis CSV, if available.
    stub_test : bool, optional
        If True, only convert a small amount of data for testing, by default False.
    verbose : bool, optional
        If True, print verbose output, by default True.
    """
    subject_id = details_row["mouse.ID"].replace("_", "-")

    output_dir_path = Path(output_dir_path) / f"sub-{subject_id}"
    if stub_test:
        output_dir_path = output_dir_path / "nwb_stub"
    output_dir_path.mkdir(parents=True, exist_ok=True)

    video_file_path = Path(video_file_path)
    pose_estimation_file_path = Path(pose_estimation_file_path)

    video_name = video_file_path.stem
    session_id = video_name.replace("_", "-")
    nwbfile_path = output_dir_path / f"sub-{subject_id}_ses-{session_id}.nwb"

    group = details_row["group"]
    experiment = details_row.get("experiment", "")
    line = get_genotype(subject_id=subject_id, line=details_row["line"])
    session_date = _parse_session_date(video_name)
    sex = _get_sex(Path(aligned_file_path) if aligned_file_path is not None else None)

    video_metadata_key = "video"
    pose_estimation_metadata_key = "PoseEstimationDeepLabCut"
    vame_metadata_key = "VAME_42"
    source_data = dict(
        Video=dict(file_paths=[video_file_path], metadata_key=video_metadata_key),
        PoseEstimation=dict(file_path=str(pose_estimation_file_path), metadata_key=pose_estimation_metadata_key),
    )
    conversion_options = dict(
        Video=dict(),
        PoseEstimation=dict(),
    )

    # The run key is the segmentation algorithm, taken from 'parameterization' in the VAME config.
    vame_algorithm = load_dict_from_file(vame_config_file_path)["parameterization"]
    # VAME labels each window of 'time_window' frames, so the label and latent files are
    # 'time_window' frames shorter than the pose data. Given the video frame rate, the
    # interface places sample i at the centre of its window, (i + time_window // 2) / 30 s.
    vame_source_data = dict(
        file_path=vame_config_file_path,
        metadata_key=vame_metadata_key,
        sampling_frequency_hz=30.0,
    )
    if vame_motif_file_path is not None:
        vame_source_data["motif_labels_file_paths"] = {vame_algorithm: vame_motif_file_path}
    if vame_latent_vector_file_path is not None:
        vame_source_data["latent_vectors_file_path"] = vame_latent_vector_file_path
    source_data["VAME"] = vame_source_data
    conversion_options["VAME"] = dict(stub_test=stub_test)

    if signal_file_path is not None:
        fiber_photometry_metadata_path = Path(__file__).parent / "fiber_photometry_metadata.yaml"
        fp_source = dict(file_path=str(signal_file_path), metadata_yaml_path=fiber_photometry_metadata_path)
        if raw_signal_file_path is not None:
            fp_source["raw_file_path"] = str(raw_signal_file_path)
        if aligned_file_path is not None:
            fp_source["aligned_file_path"] = str(aligned_file_path)
        source_data["FiberPhotometry"] = fp_source
        conversion_options["FiberPhotometry"] = dict()

    if aligned_file_path is not None:
        source_data["Behavior"] = dict(file_path=str(aligned_file_path))
        conversion_options["Behavior"] = dict()

    converter = OpenFieldTestNWBConverter(source_data=source_data, verbose=verbose)

    # Set timestamps for DLC from the video file — without a config file, the interface
    # falls back to using the CSV row index [0, 1, 2, ...] which gives rate=1.0.
    timestamps = np.array(get_video_timestamps(video_file_path, display_progress=True))
    converter.data_interface_objects["PoseEstimation"].set_aligned_timestamps(timestamps)

    metadata = converter.get_metadata()
    metadata["NWBFile"]["session_start_time"] = session_date
    metadata["NWBFile"]["session_id"] = session_id

    editable_metadata_path = Path(__file__).parent / "metadata.yaml"
    editable_metadata = load_dict_from_file(editable_metadata_path)
    metadata = dict_deep_update(metadata, editable_metadata)

    # Enrich session description with per-session experimental context from details.csv.
    # `group` is the treatment group (ctrl, 6OHDA, Tetx, dLight_dStr, …);
    # `experiment` is the sub-experiment identifier (oft_6OHDA, oft_fp, oft_Tetx, …).
    base_description = metadata["NWBFile"]["session_description"]
    metadata["NWBFile"]["session_description"] = f"From group '{group}' experiment '{experiment}'. {base_description}"

    t_zone = ZoneInfo("Europe/Stockholm")
    metadata["Subject"].update(
        subject_id=subject_id,
        sex=sex,
        genotype=line,
    )
    if details_row["DoB"] in ("NA", ""):
        # The lab has no date of birth for this mouse; use the age range stated in the paper (2-6 months).
        metadata["Subject"]["age"] = "P2M/P6M"
    else:
        date_of_birth = datetime.datetime.strptime(details_row["DoB"], "%d-%b-%y").replace(tzinfo=t_zone)
        metadata["Subject"]["date_of_birth"] = date_of_birth
    metadata["Subject"]["strain"] = get_strain(metadata["Subject"]["genotype"], metadata["Subject"].get("strain"))

    # --- Per-group fiber photometry overrides (only for oft_fp sessions with FP data) ---
    if signal_file_path is not None:
        fp_config = GROUP_FP_CONFIG.get(group)
        if fp_config is not None:
            metadata["FiberPhotometry"]["location"] = fp_config["location"]
            metadata["FiberPhotometry"]["indicator_label"] = fp_config["indicator_label"]
            metadata["FiberPhotometry"]["OpticalFiber"]["name"] = fp_config["optical_fiber_name"]
            # Inject the correct Indicator entry from the per-group Indicators mapping in
            # fiber_photometry_metadata.yaml (name, manufacturer, description are all set there).
            indicators = metadata["FiberPhotometry"].get("Indicators", {})
            if group in indicators:
                metadata["FiberPhotometry"]["Indicator"] = indicators[group]
        else:
            metadata["FiberPhotometry"]["location"] = "unknown"

        fiber_insertions = metadata["FiberPhotometry"].get("FiberInsertions", {})
        insertion_key = fp_config.get("fiber_insertion_key", group) if fp_config else group
        if insertion_key in fiber_insertions:
            metadata["FiberPhotometry"]["FiberInsertion"] = fiber_insertions[insertion_key]

    # Update camera device from behavior_metadata.yaml
    behavior_metadata_path = Path(__file__).parent / "behavior_metadata.yaml"
    behavior_metadata = load_dict_from_file(behavior_metadata_path)
    video_device = behavior_metadata["VideoDevice"]
    camera_metadata_key = metadata["Behavior"]["ExternalVideos"][video_metadata_key]["device_metadata_key"]
    metadata["Devices"][camera_metadata_key] = dict(name=video_device["name"], description=video_device["description"])
    # Link the pose estimation to the same camera device as the video.
    pose_estimation_metadata = metadata["Pose"]["PoseEstimations"][pose_estimation_metadata_key]
    pose_estimation_metadata["device_metadata_key"] = camera_metadata_key
    pose_estimation_metadata["description"] = "2D keypoint coordinates estimated using DeepLabCut."

    # Link the VAME project to the pose estimation and video it was computed from.
    vame_project_metadata = metadata["Behavior"]["Vame"]["VameProjects"][vame_metadata_key]
    vame_project_metadata["pose_estimation_metadata_key"] = pose_estimation_metadata_key
    vame_project_metadata["video_metadata_key"] = video_metadata_key
    if vame_motif_file_path is not None:
        motif_series_metadata_key = f"{vame_metadata_key}_motif_{vame_algorithm}"
        metadata["Behavior"]["Vame"]["MotifSeries"][motif_series_metadata_key]["name"] = "MotifSeries"

    # Store the session's condition labels as structured metadata, not only in the description.
    nwbfile = make_nwbfile_from_metadata(metadata=metadata)
    add_session_metadata(nwbfile=nwbfile, group=group, cohort=experiment)

    converter.run_conversion(
        nwbfile=nwbfile,
        metadata=metadata,
        nwbfile_path=nwbfile_path,
        conversion_options=conversion_options,
        overwrite=True,
    )

    if verbose:
        print(f"Converted {nwbfile_path} successfully.")


if __name__ == "__main__":
    data_dir_path = Path("/Volumes/T9/data/Meletis/oft")
    output_dir_path = Path("/Users/weian/catalystneuro/meletis-lab-to-nwb/nwb_output/open_field_test")
    stub_test = False

    details_file_path = data_dir_path / "details.csv"
    with open(details_file_path) as f:
        reader = csv.DictReader(f)
        # Find a session with fiber photometry signal for a meaningful test run.
        for row in reader:
            if row.get("has_signal_df", "").upper() == "TRUE":
                break

    video_name = row["video"]
    vame_project_path = data_dir_path / "NEW_vame"
    vame_motif_path = vame_project_path / f"42_km_label_{video_name}.npy"
    vame_latent_vector_path = vame_project_path / f"latent_vector_{video_name}.npy"
    vame_config_path = vame_project_path / "config.yaml"
    signal_path = data_dir_path / "signal_df" / f"{video_name}_signal_df.csv"
    raw_signal_path = data_dir_path / "signal" / f"{video_name}_signal.csv"
    aligned_path = vame_project_path / f"{video_name}_aligned.csv"

    session_to_nwb(
        video_file_path=data_dir_path / "videos" / f"{video_name}.mp4",
        pose_estimation_file_path=data_dir_path / "pose_estimation" / f"{video_name}.csv",
        output_dir_path=output_dir_path,
        details_row=row,
        vame_motif_file_path=vame_motif_path,
        vame_latent_vector_file_path=vame_latent_vector_path,
        vame_config_file_path=vame_config_path,
        signal_file_path=signal_path if signal_path.exists() else None,
        raw_signal_file_path=raw_signal_path if raw_signal_path.exists() else None,
        aligned_file_path=aligned_path if aligned_path.exists() else None,
        stub_test=stub_test,
    )
