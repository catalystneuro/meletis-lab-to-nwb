# Notes concerning the opto+dLight conversion

## Data Location
`.../Meletis/opto+dLight/`

## Experiment summary

Water-restricted Anxa1-Flp mice (n=4) freely nosepoked to trigger bilateral SNc laser stimulation
(640 nm, ChRmine, 40 Hz, 1 s bursts). Striatal dopamine was recorded simultaneously with dLight1.3b fiber photometry
at two sites (dCP, cCP). Five laser intensities tested per animal (0.1, 0.2, 0.5, 1, 2 mW).
Corresponds to Extended Data Fig. 7F–J.

## File Structure
```
opto+dLight/
├── details.csv                              # Session metadata (20 rows)
├── TTL/
│   ├── oft_2024-03-01T10_16_32.csv          # 20 TTL files (no header: timestamp, sample, bool)
│   └── ...
└── signal/
    ├── oft_2024-03-01T10_16_32_signal.csv    # 20 raw acquisition files (time, ref, sig)
    ├── oft_2024-03-01T10_16_32_signal_df.csv # 20 processed dF/F files
    └── ...
```

## Data Streams

### Optogenetic Stimulation (TTL)
- Format: CSV, no header, 3 columns: (1) ISO wall-clock timestamp, (2) frame (0-indexed), (3) boolean TTL state
- **Column 1 is NOT used for timing** — confirmed by Meletis lab: individual wall-clock timestamps are not accurate per sample
- **Time basis**: session start parsed from filename (`oft_YYYY-MM-DDTHH_MM_SS`); per-sample time = `frame_index / frame_rate`;
- Sampling rate: OptogeneticsTTLInterface conversion option `video_frame_rate` set to 30.0 Hz (confirmed by Meletis lab)
- Duration: ~1100-1260s per session
- Each True value is a brief 1-sample pulse (~7 ms); consecutive True samples separated by < 1s are grouped into one burst
- The first burst of True values = fiber photometry system activation (excluded)
- Subsequent bursts = nosepoke-triggered laser stimulation episodes (~1-6s per burst depending on nosepoke clustering)
- Protocol: 40 Hz laser, 1s stimulation + 3s inter-stimulation interval
- NeuroConv interface: Custom `OptogeneticsTTLInterface` → `OptogeneticSeries` + `TimeIntervals`
- Clock alignment: TTL t=0 is session start (from filename); FP `Time(s)` starts at ~8.1 s (system warm-up). Both clocks originate from Bonsai session start, so the ~8.1 s FP offset and the first TTL True (~8.1 s) remain aligned.

### Fiber Photometry (dLight)
- **Raw acquisition** (`*_signal.csv`): 3 columns — `time`, `ref` (405 nm isosbestic), `sig` (470 nm signal), arbitrary fluorescence units. Stored as `FiberPhotometrySeriesRawSignal` and `FiberPhotometrySeriesIsosbesticControl` in `nwbfile.acquisition`.
- **Processed dF/F** (`*_signal_df.csv`): 2 columns — `Time(s)` and motion-corrected dF/F (sig - ref). Stored as `FiberPhotometrySeriesDfOverF` in `processing/ophys/`.
- Sampling rate: ~60 Hz
- Timestamps start at ~8s (fiber photometry system warm-up)
- Indicator: dLight1.3b (dopamine sensor)
- NeuroConv interface: Custom `FiberPhotometryInterface` via ndx-fiber-photometry
- `FiberPhotometryTable` has 2 rows: row 0 = 470 nm signal channel, row 1 = 405 nm isosbestic reference

## Session/Subject Mapping (from details.csv)

- 20 sessions total, 4 mice (776769, 776770, 802369, 802372)
- The `line` column of `details.csv` is `anxa1-flp` for all four mice. The lab confirmed in December 2026
  that these mice are wild-type mice injected with dLight, as in the open field table, so the subject
  genotype is written as `WT` (`LAB_CONFIRMED_GENOTYPES` in `meletis_lab_to_nwb/genotype.py`). The
  ChRmine virus is still selected from the `line` column, so the files describe the Flp-dependent
  construct (Addgene #137160) that the paper reports for the Anxa1-flp mice.
- Two recording sites (details.csv `group` codes → article nomenclature):
  - `dStr` → `dCP` (dorsal caudoputamen): mice 776769, 776770 (10 sessions)
  - `vStr` → `cCP` (central caudoputamen): mice 802369, 802372 (10 sessions)
- 5 intensities per mouse pair: 0.1, 0.2, 0.5, 1, 2 mW
- Session timestamp encoded in filename: `oft_YYYY-MM-DDTHH_MM_SS`
- `group` (`dStr` or `vStr`) is also stored in `lab_meta_data["session_metadata"]`
- Timezone: Europe/Stockholm (Karolinska Institutet)

## Decisions
- First TTL burst excluded (fiber photometry system activation, not real stimulation)
- OptogeneticSeries stores power in watts (NWB standard unit) with rate from TTL sampling
- Stimulation episodes stored as TimeIntervals (start/stop per nosepoke-triggered burst)
- Laser power stored as the session's intensity when TTL is True, 0 when False
- dLight1.3b used as indicator label (dopamine sensor)
- Sex set to "U" (not tracked per subject in the dataset)

## Open Questions / Data to Request

- **Confirm first TTL burst interpretation**: The current code excludes the first burst of TTL
  True values (~8.124s → ~14.275s, ~6s duration) on the assumption that it corresponds to
  fiber photometry system activation rather than real optogenetic stimulation. This was inferred
  from data inspection only (timing coincides with FP warm-up at ~8.117s; `start.fp` column in
  details.csv equals the first TTL True sample index; burst is ~6s vs ~1s for real stim episodes)
  — it is **not stated in the manuscript**. Ask the lab to confirm whether this interpretation is
  correct. If wrong, the first real stimulation episode is being silently discarded for every session.

- **Raw nosepoke events from Bonsai**: The current dataset only contains the laser TTL trace
  (on/off state at ~143 Hz). Successful nosepokes can be inferred from `stimulation_episodes`
  start times, but raw port-entry events (including pokes during the 3s ISI lockout that
  did NOT trigger stimulation) are not available. Ask the lab whether Bonsai saved a separate
  nosepoke event log (e.g., `*_nosepoke.csv`, `*_port.csv`, or another Bonsai output stream)
  and include it as a `BehavioralEvents` or `TimeIntervals` table in the NWB file if available.

## Known Issues
- `start.fp` column in details.csv matches the sample index of the first TTL True value
- `has_TTL` column is blank for cCP (vStr) sessions in details.csv but TTL files exist for all 20 sessions
- Typo in details.csv column name: `intenisty` (should be `intensity`)

## Ontology Annotation (HERD)

`external_resources.yaml` links values in the files to external terms. The converter writes them as HERD
references (`nwbfile.external_resources`) with `meletis_lab_to_nwb/external_resources.py`. Every id was
checked in its registry.

- Species `Mus musculus`: NCBITaxon:10090.
- Institution `Karolinska Institutet`: ROR:056d84691.
- Experimenters: Mantas, Ioannis (ORCID 0000-0001-6288-5439), Contestabile, Alessandro
  (ORCID 0000-0001-6528-1403), Skara, Vasiliki (ORCID 0000-0002-0017-6116). The ORCIDs are in the
  Crossref author lists of two Meletis lab papers (10.1126/sciadv.adx9450, 10.1101/2025.09.09.675138).
- Strain: wild-type subjects (genotype `WT`) are written with strain `C57BL/6NCrl` and linked to
  RRID:IMSR_CRL:027, because the paper's Methods say the C57BL/6N mice came from Charles River. Transgenic
  subjects keep strain `C57BL/6N` without a term. DAT-Cre is probably RRID:IMSR_JAX:006660, but the paper
  does not name the source, so it waits for the lab to confirm. Anxa1-Flp (a new line made for the paper)
  and the Tfam loxP (MitoPark) line have no RRID.
- Fiber photometry `location`: `Dorsal caudoputamen`, `Central caudoputamen` and `Caudoputamen` are linked
  to MBA:672 (Caudoputamen). The Allen atlas has no dorsal or central subdivision of the caudoputamen, so
  the two fiber sites get the structure that contains them.
- Virus injection `location` `Substantia nigra, compact part`: MBA:374 (SNc). The YAML default
  `Striatum` is linked to MBA:477.

## Value Meanings and HED

`value_meanings.yaml` gives the meaning and a HED string for each value of the `stimulation_on` column of
`optogenetic_epochs` (written with `meletis_lab_to_nwb/value_meanings.py` as a MeaningsTable with an ndx-hed
`HED` column). `true` is `Condition-variable/Laser-on, Experimental-stimulus` and `false` is
`Condition-variable/Laser-off`. The conversion writes only `true` rows. The HED was drafted from the
meanings and validated against HED 8.4.0 with hedtools. It was not reviewed by a HED expert.

The Python class of ndx-optogenetics 0.4.0 (`OptogeneticEpochsTable`) does not accept `meanings_tables`.
A reader that imports `ndx_optogenetics` reads the table without its MeaningsTable. The table is in the
file, and PyNWB without that import (classes generated from the cached schema), MatNWB and h5py see it.
This is a known limitation until ndx-optogenetics passes `meanings_tables` through. ndx-hed 0.3.0 also
cannot assemble the rows of a table with a `DynamicTableRegion` column (`optogenetic_sites`), so this HED
is validated string by string and column by column, without row assembly.
