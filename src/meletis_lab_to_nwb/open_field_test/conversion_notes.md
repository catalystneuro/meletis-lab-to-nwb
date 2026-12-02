# Notes concerning the open_field_test conversion

## Data Location
`/Volumes/T9/data/Meletis/oft/`

## File Structure
```
oft/
├── details.csv                              # Session metadata (161 rows)
├── videos/
│   ├── oft_2023-05-16T15_31_06.mp4          # 161 MP4 files (74 oft_ + 87 tmaze_ prefix)
│   └── ...
├── pose_estimation/
│   ├── oft_2023-05-16T15_31_06.csv          # 161 DLC CSV files (1:1 with videos)
│   └── ...
├── NEW_vame/
│   ├── config.yaml                                          # Shared VAME project config
│   ├── 42_km_label_oft_2023-05-16T15_31_06.npy             # VAME motif label files (161)
│   ├── latent_vector_oft_2023-05-16T15_31_06.npy           # VAME latent vector files (161)
│   ├── oft_2023-05-16T15_31_06_aligned.csv                 # Aligned analysis files (161)
│   └── ...
├── signal_df/
│   ├── oft_2023-11-28T14_52_48_signal_df.csv  # 31 processed dF/F signal files
│   └── ...
└── signal/
    ├── oft_2023-11-28T14_52_48_signal.csv     # 31 raw fiber photometry acquisition files
    └── ...
```

## Data Streams

### Video
- Format: H.264 MP4, 30 fps
- View: from below (transparent floor)
- Arena: 40x40 cm
- NeuroConv interface: `ExternalVideoInterface`

### Pose Estimation (DeepLabCut)
- Format: CSV with standard DLC multi-header
- 6 keypoints: snout, leftFrontPaw, rightFrontPaw, leftBackPaw, rightBackPaw, tailBase
- NeuroConv interface: `DeepLabCutInterface`

### VAME Motifs
- Format: .npy (1D int array of motif labels)
- Single model: 42-motif (`NEW_vame/`, prefix `42_km_label_`)
- Replaces previous two-model approach (`vame_157`/`vame_36` with `47_km_label_` prefix)
- Rate: 30 Hz
- Config shared across sessions: `NEW_vame/config.yaml`
- NeuroConv interface: `neuroconv.datainterfaces.VameInterface` via ndx-vame; project metadata key `VAME_42`
- Timing: VAME labels windows of `time_window` frames (30 in the config), so the label and
  latent files are 30 samples shorter than the pose data. Sample `i` is written at
  `(i + time_window // 2) / 30` s (the window centre at the 30 Hz video rate), which gives a
  `starting_time` of 0.5 s. The lab's `*_aligned.csv` files place label `i` at frame `i`.
- The run key and `MotifSeries.algorithm` come from `parameterization` in the config (`hmm`).
  The series keeps the name `MotifSeries`.
- The interface also writes ndx-ethogram objects derived from the labels:
  `VAME_42EthogramBoutsHmm` (run-length-encoded bouts) and `VAME_42EthogramHmm` (motif catalogue).
  The config stores the cluster count under the legacy key `n_cluster`, which the interface does
  not read, so the catalogue lists the motifs observed in the session and not all 42.

### VAME Latent Vectors
- Format: .npy (2D float array, frames × latent dims)
- Files: `NEW_vame/latent_vector_{video_name}.npy`
- Written alongside motif labels by the same `VameInterface`, with the same timestamps

### Fiber Photometry Signal
- Processed dF/F: `signal_df/{video_name}_signal_df.csv` — isosbestic-corrected dF/F, ~60 Hz
- Raw acquisition: `signal/{video_name}_signal.csv` — raw 470 nm + 405 nm fluorescence, ~60 Hz
- Z-scored (30 Hz): `NEW_vame/{video_name}_aligned.csv` `signal` column — session-level z-score
  aligned to video frames; exact preprocessing unconfirmed (r ≈ 0.86 with dF/F; provenance
  not fully traceable from available files); included for publication reproducibility
- Only 31 of 161 sessions (all in `oft_fp` experiment)
- Custom interface: `FiberPhotometryInterface` via ndx-fiber-photometry
- NWB storage:
  - `processing/ophys/FiberPhotometrySeriesDfOverF` — canonical dF/F at ~60 Hz (unit: a.u.)
  - `processing/ophys/FiberPhotometrySeriesZScored` — z-scored at 30 Hz (unit: z-score)
  - `acquisition/FiberPhotometrySeriesRawSignal` — raw 470 nm at ~60 Hz
  - `acquisition/FiberPhotometrySeriesIsosbesticControl` — raw 405 nm at ~60 Hz

### Aligned Analysis
- Format: CSV merging all data streams at 30 Hz
- Location: `NEW_vame/{video_name}_aligned.csv` (161 files, one per session)
- Replaces previous `aligned_157/` and `aligned_36/` directories
- Kinematics columns extracted: speed, acceleration, angular.speed, distance.moved,
  angular.distance, speed_snout, distance.moved_snout
- Custom interface: `AlignedDataInterface` → `BehavioralTimeSeries`

## Session/Subject Mapping (from details.csv)

- 161 sessions total
- 7 sub-experiments: oft_6OHDA, oft_anti_anxa1, oft_fp, oft_mitopark_10-11weeks,
  oft_mitopark_15-18weeks, oft_Tetx, oft_6ohda_tailStriatum
- Groups: asc_acid, 6OHDA, anxi-anxa1, anxa1-flp, dat-cre, dLight_dStr (→dCP), dLight_vStr (→cCP),
  Ctrl 10-11 wks, KO 10-11 wks, KO 15-18 wks, Ctrl 15-18 wks, ctrl, Tetx, asc.acid_ts, 6ohda_ts
- Lines: WT, Anxa1-flp/DAT-cre, anxa1-flp, dat-cre, DAT-cre/Tfam

## Stream Coverage

| Stream                   | Sessions |
|--------------------------|----------|
| Video                    | 161      |
| Pose estimation          | 161      |
| VAME motifs (42-motif)   | ~157     |
| VAME latent vectors      | ~157     |
| Fiber photometry (dF/F)     | 31       |
| Fiber photometry (z-scored) | 31       |
| Fiber photometry (raw)      | 31       |
| Aligned (NEW_vame)       | 161      |

## Session Naming
- 87 sessions use `tmaze_` prefix despite being OFT experiments (legacy naming)
- 74 sessions use `oft_` prefix
- Both follow the pattern: `{prefix}_{YYYY-MM-DD}T{HH_MM_SS}`
- Timezone: Europe/Stockholm (Karolinska Institutet)
- The session ID keeps the lab's recording name so files can be traced back to the source data;
  the session description states that the prefix does not indicate the task

## Decisions
- Videos stored as external references (not embedded in NWB)
- Only kinematics columns extracted from aligned CSV (pose/motifs/signal handled by dedicated interfaces)
- Dots in column names (e.g., `angular.speed`) converted to underscores for NWB
- Sex extracted from aligned CSV when available, otherwise "U"
- Mouse 583415 (session `tmaze_2022-10-17T15_36_04`) has no date of birth in `details.csv`. On the
  lab's instruction its file carries the age range stated in the paper (`age = "P2M/P6M"`, 2 to 6
  months) in place of a date of birth.
- The lab's kinematics columns use a fixed scale of 15.337 px per cm in every session. The floor of
  the arena spans about 495 px in the 800 x 800 px videos, which is about 32 cm at that scale, while
  the paper describes a 40 x 40 cm arena. The values are stored as the lab computed them.
- `group` and `experiment` are also stored in `lab_meta_data["session_metadata"]` (`group`, `cohort`)

## Ontology Annotation (HERD)

`external_resources.yaml` links values in the files to external terms. The converter writes them as HERD
references (`nwbfile.external_resources`) with `meletis_lab_to_nwb/external_resources.py`. Every id was
checked in its registry.

- Species `Mus musculus`: NCBITaxon:10090.
- Institution `Karolinska Institutet`: ROR:056d84691.
- Experimenters: Mantas, Ioannis (ORCID 0000-0001-6288-5439), Contestabile, Alessandro
  (ORCID 0000-0001-6528-1403), Skara, Vasiliki (ORCID 0000-0002-0017-6116). The ORCIDs are in the
  Crossref author lists of two Meletis lab papers (10.1126/sciadv.adx9450, 10.1101/2025.09.09.675138).
- Genotype: the `line` column disagrees between the lab's tables for 12 mice. The lab confirmed their
  genotypes in December 2026 and said that the open field table is normally the more accurate one.
  The values are in `LAB_CONFIRMED_GENOTYPES` in `meletis_lab_to_nwb/genotype.py`: `WT` (injected with
  dLight) for 776769, 776770, 796284, 796287, 802369, 802372, 821709, 821710, 829248, 842388 and 842395,
  and `Anxa1-Flp` for 687662.
- Strain: wild-type subjects (genotype `WT`) are written with strain `C57BL/6NCrl` and linked to
  RRID:IMSR_CRL:027, because the paper's Methods say the C57BL/6N mice came from Charles River. Transgenic
  subjects keep strain `C57BL/6N` without a term. DAT-Cre is probably RRID:IMSR_JAX:006660, but the paper
  does not name the source, so it waits for the lab to confirm. Anxa1-Flp (a new line made for the paper)
  and the Tfam loxP (MitoPark) line have no RRID.
- Fiber photometry `location`: `Dorsal caudoputamen`, `Central caudoputamen` and `Caudoputamen` are linked
  to MBA:672 (Caudoputamen). The Allen atlas has no dorsal or central subdivision of the caudoputamen, so
  the two fiber sites get the structure that contains them.
- Pose-estimation keypoints (UBERON): snout 0006333, leftFrontPaw and rightFrontPaw 0002398 (manus),
  leftBackPaw and rightBackPaw 0002387 (pes). `tailBase` has no UBERON term and is not linked.
- VAME motif labels are cluster numbers from unsupervised clustering, so they have no meanings or HED.
